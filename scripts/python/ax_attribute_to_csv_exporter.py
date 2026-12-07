"""AX attribute to csv exporter.

Writes geometry attributes of an AX_attribute_to_csv_exporter SOP to CSV over a
frame range. All logic lives here; the HDA only holds the parameter interface.

Entry points used by the HDA:
    export_csv(node)        Export CSV button
    open_folder(node)       Open Folder button
    attrib_menu(node)       menu script for 'attribs'
    group_menu(node)        menu script for 'group'
"""

import csv
import fnmatch
import json
import math
import os
import subprocess
import sys
import time

import hou


ELEMENT_COLUMN = {"point": "ptnum", "prim": "primnum", "vertex": "vtxnum"}
DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t"}
COMPONENT_NAMES = "xyzw"
COMPONENT_ALIASES = {"x": 0, "y": 1, "z": 2, "w": 3, "r": 0, "g": 1, "b": 2, "a": 3}


# --------------------------------------------------------------------------
# Parm helpers
# --------------------------------------------------------------------------

def _parm(node, name, default=None):
    """Evaluate parm `name`, or return `default` if the node has no such parm
    (older instances created before the parm existed)."""
    parm = node.parm(name)
    if parm is None:
        return default
    if parm.parmTemplate().type() == hou.parmTemplateType.Menu:
        return parm.evalAsString()  # menu token, not the item index
    return parm.eval()


def _parm_tuple(node, name, default=None):
    parm_tuple = node.parmTuple(name)
    if parm_tuple is None:
        return default
    return parm_tuple.eval()


def _source_geometry(node):
    """Geometry used for menus: the input if wired, else the node's output."""
    inputs = node.inputs()
    if inputs and inputs[0] is not None:
        try:
            return inputs[0].geometry()
        except hou.Error:
            return None
    try:
        return node.geometry()
    except hou.Error:
        return None


# --------------------------------------------------------------------------
# Menus
# --------------------------------------------------------------------------

def _find_attrib(geo, attrib_class, name):
    if attrib_class == "point":
        return geo.findPointAttrib(name)
    if attrib_class == "prim":
        return geo.findPrimAttrib(name)
    if attrib_class == "vertex":
        return geo.findVertexAttrib(name)
    return geo.findGlobalAttrib(name)


def _class_attribs(geo, attrib_class):
    if attrib_class == "point":
        return geo.pointAttribs()
    if attrib_class == "prim":
        return geo.primAttribs()
    if attrib_class == "vertex":
        return geo.vertexAttribs()
    return geo.globalAttribs()


def attrib_menu(node):
    """Attribute names of the selected class on the input geometry."""
    geo = _source_geometry(node)
    if geo is None:
        return []
    attrib_class = _parm(node, "attrib_class", "point")
    items = []
    for attrib in _class_attribs(geo, attrib_class):
        label = "{}  ({}{})".format(
            attrib.name(), attrib.dataType().name(),
            "[{}]".format(attrib.size()) if attrib.size() > 1 else "")
        items.extend([attrib.name(), label])
    return items


def group_menu(node):
    """Group names matching the selected attribute class."""
    geo = _source_geometry(node)
    if geo is None:
        return []
    attrib_class = _parm(node, "attrib_class", "point")
    if attrib_class == "point":
        groups = geo.pointGroups()
    elif attrib_class == "prim":
        groups = geo.primGroups()
    elif attrib_class == "vertex":
        groups = geo.vertexGroups()
    else:
        return []
    items = []
    for group in groups:
        items.extend([group.name(), group.name()])
    return items


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

class _Settings(object):
    """Every parm the export needs, read once with defaults for old instances."""

    def __init__(self, node):
        self.attrib_class = _parm(node, "attrib_class", "point")
        self.attrib_pattern = _parm(node, "attribs", "") or ""
        self.group = (_parm(node, "group", "") or "").strip()
        self.id_attrib = (_parm(node, "id_attrib", "") or "").strip()

        self.range_mode = _parm(node, "range_mode", "playbar")
        self.frange = _parm_tuple(node, "f", None)
        self.per_frame_files = bool(_parm(node, "per_frame_files", 0))

        self.layout = _parm(node, "layout", "wide")
        self.frame_column = bool(_parm(node, "frame_column", 1))
        self.time_column = bool(_parm(node, "time_column", 0))
        self.header = bool(_parm(node, "header", 1))

        self.delimiter = DELIMITERS.get(_parm(node, "delimiter", "comma"), ",")
        self.round_values = bool(_parm(node, "round_values", 0))
        self.precision = int(_parm(node, "precision", 6))
        self.excel_bom = bool(_parm(node, "excel_bom", 0))
        self.scale = float(_parm(node, "scale", 1.0))
        self.up_axis = _parm(node, "up_axis", "y")

        self.warn_overwrite = bool(_parm(node, "warn_overwrite", 1))
        self.sidecar = bool(_parm(node, "sidecar", 0))

        if self.attrib_class == "detail":
            # One value per frame: no per-element rows, so long == wide.
            self.layout = "wide"
            self.group = ""
            self.id_attrib = ""


def _frames(settings):
    if settings.range_mode == "current":
        return [hou.frame()]
    if settings.range_mode == "custom" and settings.frange:
        start, end, step = settings.frange
    else:
        start, end = hou.playbar.frameRange()
        step = 1.0
    if step <= 0:
        raise hou.NodeError("Frame range increment must be greater than 0.")
    if end < start:
        raise hou.NodeError("Frame range end ({}) is before start ({}).".format(end, start))
    count = int(math.floor((end - start) / step + 1e-6)) + 1
    return [start + i * step for i in range(count)]


# --------------------------------------------------------------------------
# Column specs
# --------------------------------------------------------------------------

class _Column(object):
    """One attribute to export, with the component indices to write."""

    def __init__(self, attrib, components):
        self.name = attrib.name()
        self.size = attrib.size()
        self.data_type = attrib.dataType()
        self.is_array = attrib.isArrayType()
        type_info = str(attrib.options().get("type", "")).lower()
        numeric = self.data_type in (hou.attribData.Float, hou.attribData.Int)
        self.is_position = numeric and (self.name == "P" or type_info in ("point", "hpoint"))
        self.is_direction = numeric and type_info in ("vector", "normal")
        self.components = components  # None = whole value

    def scalar(self):
        """True when the value goes into a single cell."""
        return (self.is_array or self.size == 1
                or self.data_type in (hou.attribData.String, hou.attribData.Dict))

    def suffixes(self):
        if self.scalar():
            return [""]
        indices = self.components if self.components is not None else range(self.size)
        if self.size <= 4:
            return [COMPONENT_NAMES[i] for i in indices]
        return [str(i) for i in indices]


def _parse_tokens(pattern):
    """Split 'P Cd.r ^N v*' into (include, exclude) lists of (name, component)."""
    include, exclude = [], []
    for token in pattern.replace(",", " ").split():
        target = include
        if token.startswith("^"):
            target, token = exclude, token[1:]
        component = None
        if "." in token:
            token, comp = token.split(".", 1)
            component = comp
        if token:
            target.append((token, component))
    return include, exclude


def _resolve_columns(geo, settings, warnings):
    include, exclude = _parse_tokens(settings.attrib_pattern)
    if not include:
        raise hou.NodeError("Enter at least one attribute name or pattern in 'Attributes'.")
    attribs = list(_class_attribs(geo, settings.attrib_class))
    excluded = set()
    for pattern, _ in exclude:
        excluded.update(a.name() for a in attribs if fnmatch.fnmatchcase(a.name(), pattern))

    columns, seen = [], set()
    for pattern, comp in include:
        matched = [a for a in attribs
                   if fnmatch.fnmatchcase(a.name(), pattern) and a.name() not in excluded]
        if not matched:
            warnings.append("No {} attribute matches '{}'.".format(settings.attrib_class, pattern))
            continue
        for attrib in matched:
            components = None
            if comp is not None:
                idx = COMPONENT_ALIASES.get(comp.lower())
                if idx is None and comp.isdigit():
                    idx = int(comp)
                if idx is None or idx >= attrib.size() or attrib.isArrayType():
                    warnings.append("Component '{}.{}' does not exist; exporting all of '{}'."
                                    .format(attrib.name(), comp, attrib.name()))
                else:
                    components = [idx]
            key = (attrib.name(), tuple(components) if components else None)
            if key in seen:
                continue
            seen.add(key)
            columns.append(_Column(attrib, components))
    if not columns:
        raise hou.NodeError("None of the names in 'Attributes' match a {} attribute."
                            .format(settings.attrib_class))
    return columns


# --------------------------------------------------------------------------
# Values
# --------------------------------------------------------------------------

def _elements(geo, settings):
    """Elements of the chosen class, filtered by the group pattern."""
    cls = settings.attrib_class
    if cls == "detail":
        return [None]
    if cls == "point":
        return list(geo.globPoints(settings.group)) if settings.group else list(geo.points())
    if cls == "prim":
        return list(geo.globPrims(settings.group)) if settings.group else list(geo.prims())
    if settings.group:
        return list(geo.globVertices(settings.group))
    return [v for prim in geo.prims() for v in prim.vertices()]


def _element_number(element, cls):
    if cls == "point":
        return element.number()
    if cls == "prim":
        return element.number()
    return element.linearNumber()


def _element_label(element, settings):
    if settings.id_attrib:
        value = element.attribValue(settings.id_attrib)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return value
    return _element_number(element, settings.attrib_class)


def _raw_value(geo, element, column):
    if element is None:
        return geo.attribValue(column.name)
    return element.attribValue(column.name)


def _format_number(value, settings):
    if isinstance(value, float) and settings.round_values:
        return round(value, settings.precision)
    return value


def _transform(values, column, settings):
    """Scale position xyz and convert Y-up to Z-up for position/vector/normal."""
    if column.is_position and settings.scale != 1.0:
        values = [v * settings.scale if i < 3 else v for i, v in enumerate(values)]
    if settings.up_axis == "z" and column.size >= 3 and (column.is_position
                                                         or column.is_direction):
        values = [values[0], -values[2], values[1]] + list(values[3:])
    return values


def _cells(geo, element, column, settings):
    """List of CSV cells for one attribute of one element."""
    value = _raw_value(geo, element, column)
    if column.data_type == hou.attribData.Dict:
        return [json.dumps(value, sort_keys=True)]
    if column.is_array:
        if isinstance(value, (tuple, list)):
            return [" ".join(str(_format_number(v, settings)) for v in value)]
        return [value]
    if column.data_type == hou.attribData.String:
        return [value]
    if column.size == 1:
        return [_format_number(value, settings)]
    values = _transform(list(value), column, settings)
    indices = column.components if column.components is not None else range(column.size)
    return [_format_number(values[i], settings) for i in indices]


def _frame_cells(frame, settings):
    cells = []
    if settings.frame_column:
        cells.append(int(frame) if float(frame).is_integer() else round(frame, 6))
    if settings.time_column:
        cells.append(round(hou.frameToTime(frame), 6))
    return cells


def _frame_header(settings):
    header = []
    if settings.frame_column:
        header.append("frame")
    if settings.time_column:
        header.append("time")
    return header


# --------------------------------------------------------------------------
# Layout writers
# --------------------------------------------------------------------------

def _wide_header(columns, labels, settings):
    header = _frame_header(settings)
    for column in columns:
        for label in labels:
            for suffix in column.suffixes():
                parts = [column.name]
                if label is not None:
                    parts.append(str(label))
                if suffix:
                    parts.append(suffix)
                header.append("_".join(parts))
    return header


def _wide_row(geo, elements, columns, frame, settings):
    row = _frame_cells(frame, settings)
    for column in columns:
        for element in elements:
            row.extend(_cells(geo, element, column, settings))
    return row


def _long_header(columns, settings):
    header = _frame_header(settings)
    header.append(settings.id_attrib or ELEMENT_COLUMN[settings.attrib_class])
    for column in columns:
        for suffix in column.suffixes():
            header.append("{}_{}".format(column.name, suffix) if suffix else column.name)
    return header


def _long_rows(geo, elements, columns, frame, settings):
    prefix = _frame_cells(frame, settings)
    for element in elements:
        row = list(prefix)
        row.append(_element_label(element, settings))
        for column in columns:
            row.extend(_cells(geo, element, column, settings))
        yield row


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------

class _CsvFile(object):
    def __init__(self, path, settings):
        directory = os.path.dirname(path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        encoding = "utf-8-sig" if settings.excel_bom else "utf-8"
        self.path = path
        self.handle = open(path, "w", newline="", encoding=encoding)
        self.writer = csv.writer(self.handle, delimiter=settings.delimiter)

    def write(self, row):
        self.writer.writerow(row)

    def close(self):
        self.handle.close()


def _output_path(node, frame):
    parm = node.parm("output_path")
    path = parm.evalAtFrame(frame) if parm is not None else ""
    if not path:
        raise hou.NodeError("Set an 'Output CSV' path.")
    return os.path.normpath(hou.expandString(path))


def _confirm_overwrite(paths):
    existing = [p for p in paths if os.path.exists(p)]
    if not existing:
        return True
    if len(existing) == 1:
        text = "This file already exists:\n{}\n\nOverwrite it?".format(existing[0])
    else:
        text = "{} files already exist, e.g.\n{}\n\nOverwrite them?".format(
            len(existing), existing[0])
    choice = hou.ui.displayMessage(text, buttons=("Overwrite", "Cancel"),
                                   severity=hou.severityType.Warning,
                                   default_choice=1, close_choice=1)
    return choice == 0


def _write_sidecar(path, node, settings, frames, columns, header, files):
    sidecar_path = os.path.splitext(path)[0] + ".json"
    data = {
        "hip": hou.hipFile.path(),
        "node": node.path(),
        "exported": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fps": hou.fps(),
        "frame_start": frames[0],
        "frame_end": frames[-1],
        "frame_count": len(frames),
        "attrib_class": settings.attrib_class,
        "layout": settings.layout,
        "group": settings.group,
        "id_attrib": settings.id_attrib,
        "delimiter": settings.delimiter,
        "attributes": [{"name": c.name, "size": c.size,
                        "type": c.data_type.name(), "array": c.is_array,
                        "components": c.components} for c in columns],
        "columns": header,
        "files": files,
    }
    with open(sidecar_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return sidecar_path


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

def export_csv(node, frames=None, interactive=None):
    """Export attributes of `node` to CSV.

    frames:      optional list of frames, overriding the node's range settings
                 (for scripting).
    interactive: show dialogs; defaults to hou.isUIAvailable().
    Returns the list of written file paths.
    """
    if interactive is None:
        interactive = hou.isUIAvailable()
    settings = _Settings(node)
    if frames is None:
        frames = _frames(settings)
    if not frames:
        raise hou.NodeError("The frame range is empty.")

    paths = [_output_path(node, f) for f in frames] if settings.per_frame_files \
        else [_output_path(node, frames[0])]
    if settings.per_frame_files and len(set(paths)) < len(paths):
        raise hou.NodeError("'One File per Frame' is on, but 'Output CSV' has no frame "
                            "variable such as $F4, so every frame writes the same file.")
    if interactive and settings.warn_overwrite and not _confirm_overwrite(paths):
        return []

    warnings = []
    columns = header = labels = None
    first_count = None
    written = []
    out = None
    cancelled = False

    try:
        with hou.InterruptableOperation("Exporting CSV", open_interrupt_dialog=True) as op:
            for index, frame in enumerate(frames):
                op.updateProgress(float(index) / len(frames))
                geo = node.geometryAtFrame(frame)
                if columns is None:
                    columns = _resolve_columns(geo, settings, warnings)
                    if settings.id_attrib and _find_attrib(
                            geo, settings.attrib_class, settings.id_attrib) is None:
                        raise hou.NodeError("ID attribute '{}' not found on {}s."
                                            .format(settings.id_attrib, settings.attrib_class))

                elements = _elements(geo, settings)
                for column in columns:
                    if _find_attrib(geo, settings.attrib_class, column.name) is None:
                        raise hou.NodeError("Attribute '{}' is missing at frame {}."
                                            .format(column.name, frame))

                new_file = out is None or settings.per_frame_files
                if new_file:
                    if out is not None:
                        out.close()
                    out = _CsvFile(paths[index] if settings.per_frame_files else paths[0],
                                   settings)
                    written.append(out.path)

                if settings.layout == "long":
                    if header is None:
                        header = _long_header(columns, settings)
                    if new_file and settings.header:
                        out.write(header)
                    for row in _long_rows(geo, elements, columns, frame, settings):
                        out.write(row)
                else:
                    if settings.attrib_class == "detail":
                        frame_labels = [None]
                    else:
                        frame_labels = [_element_label(e, settings) for e in elements]
                    if first_count is None:
                        first_count = len(elements)
                        labels = frame_labels
                        header = _wide_header(columns, labels, settings)
                    elif len(elements) != first_count and not settings.per_frame_files:
                        raise hou.NodeError(
                            "Element count changed from {} to {} at frame {}. The Wide "
                            "layout needs a constant count: use the Long layout or "
                            "'One File per Frame'.".format(first_count, len(elements), frame))
                    elif frame_labels != labels and settings.per_frame_files:
                        labels = frame_labels
                        header = _wide_header(columns, labels, settings)
                    elif frame_labels != labels and settings.id_attrib:
                        msg = "Element IDs change order over the range; columns follow the first frame's labels."
                        if msg not in warnings:
                            warnings.append(msg)
                    if new_file and settings.header:
                        out.write(header)
                    out.write(_wide_row(geo, elements, columns, frame, settings))
    except hou.OperationInterrupted:
        cancelled = True
    finally:
        if out is not None:
            out.close()

    if cancelled:
        if interactive:
            hou.ui.displayMessage("Export cancelled. {} file(s) were written up to the "
                                  "cancelled frame.".format(len(written)))
        return written

    sidecar_path = None
    if settings.sidecar and written:
        sidecar_path = _write_sidecar(written[0], node, settings, frames, columns, header,
                                      written)

    summary = "Exported {} frame(s) to {}".format(
        len(frames), written[0] if len(written) == 1 else "{} files".format(len(written)))
    if sidecar_path:
        summary += "\nSidecar: {}".format(sidecar_path)
    if warnings:
        summary += "\n\nWarnings:\n" + "\n".join("- " + w for w in warnings)
    if interactive:
        hou.ui.displayMessage(summary, severity=hou.severityType.Warning if warnings
                              else hou.severityType.Message)
    else:
        print(summary)
    return written


def open_folder(node):
    """Open the folder of the output path in the system file browser."""
    path = _output_path(node, hou.frame())
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise hou.NodeError("Folder does not exist yet: {}".format(folder))
    if sys.platform.startswith("win"):
        os.startfile(folder)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])
