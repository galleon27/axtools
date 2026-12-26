"""
AX Reference Manager - Shelf Tool Script
==========================================
Paste this entire script into a Houdini Shelf Tool (RMB on shelf → New Tool → Script tab).

Scans the scene for all import/reference nodes (File SOP, Alembic SOP, MtlxImage, etc.)
and presents a UI to view and relink their file paths, natively inheriting Houdini 22's Theme.
"""

import glob
import html
import os
import queue
import re
import threading
import time

import hou
from PySide6 import QtWidgets, QtCore, QtGui

_ICON_CACHE = {}


def get_icon(name):
    """hou.qt.Icon() hits the icon system every call; cache the result."""
    icon = _ICON_CACHE.get(name)
    if icon is None:
        icon = _ICON_CACHE[name] = hou.qt.Icon(name)
    return icon

# ---------------------------------------------------------------------------
# Node type → parameter name(s) that hold a file path
# ---------------------------------------------------------------------------
NODE_PARAM_MAP = {
    # Geometry / SOP
    "file":             ["file"],
    "alembic":          ["fileName"],
    "filecache":        ["file"],
    "rop_alembic":      ["filename"],
    "rop_geometry":     ["sopoutput"],
    "bgeo":             ["file"],

    # USD / LOP
    "reference":        ["filepath1"],
    "sublayer":         ["filepath1"],
    "usdimport":        ["filepath1"],

    # MaterialX / MTLX (inside Material networks)
    "mtlximage":        ["file"],
    "mtlxtiledimage":   ["file"],
    "octane::NT_TEX_FLOATIMAGE":["A_FILENAME"],
    "octane::NT_TEX_IMAGE":["A_FILENAME"],

    # COPs / texture nodes
    "file::2.0":        ["filename"],
    "cop2_file":        ["filename"],
    "copnet":           ["coppath"],

    # Redshift
    "redshift::TextureSampler":  ["tex0"],
    "redshift::NormalMap":       ["tex0"],
    "redshift::Sprite":          ["tex0"],

    # Arnold
    "arnold::image":    ["filename"],

    # Karma / VEX
    "karma":            ["picture"],
    "usdrender_rop":    ["picture"],
}

# ---------------------------------------------------------------------------
# Blocklists — node types and parm names that are never asset paths
# ---------------------------------------------------------------------------
BLOCKED_NODE_TYPES = {
    "localscheduler", "hqueue_scheduler", "deadline_scheduler",
    "tractor_scheduler", "pdg_scheduler",
    "topnet", "taskgraph",
    "fetch", "merge", "split", "switch", "output",
    "wedge", "partitionbyattribute", "partitionbyframe",
    "attributecreate", "attributedelete", "attributepromote",
    "waitforall", "genericgenerator", "pythonscript",
    "ropfetch", "ropgeometry", "invokepdg",
    "lopnet", "dopnet", "chopnet", "cop2net",
    "subnetconnector",
}

BLOCKED_PARM_NAMES = {
    "checkpointfile", "checkpointfiles", "checkpointpath",
    "blockpath", "blockpaths", "templatepath", "templatepaths",
    "pdgpath", "workitempath", "jobparms", "pdgattributes",
    "sopcache", "cachepath", "cachefile",
    "logfile", "logpath", "reportfile",
    "commandpath", "hqueueserver", "remotepath", "localpath",
    "tempdirectory", "tempdirectory2", "scratchpath",
    "pythonpath", "houdinipath", "hfs", "hip", "hipfile", "hipname",
    "soho_program", "soho_pipecmd",
    "vm_picture", "vm_dcmfilename", "vm_dsmfilename",
    "vm_cryptolayeroutput",
    "basedir", "descriptivelabel", "rendergallerysource",
    "savetodirectory", "savetodirectory_directory",
    "iconpath", "helppath", "assetpath",
    "colorpath", "presetpath", "gallerypath",
    "shoppath", "vexsource", "shopclassname",
}

FALLBACK_PARM_RE = re.compile(
    r"^(file|filename|filepath|"
    r"tex\d*|texture\w*|"
    r"map\w*|normalmap|roughmap|heightmap|"
    r"image\w*|"
    r"abcfile|alembicfile|"
    r"vdbfile|vdb_file|"
    r"geodata|geofile|"
    r"usdfile|usdpath|"
    r"fur\w*file|"
    r"hdafile|otlfile)$",
    re.IGNORECASE,
)

BLOCKED_VALUE_PATTERNS = re.compile(
    r"^(\$HFS|\$HH|\$HOUDINI_PATH|\$HOME/houdini|opdef:|oplib:|temp:)",
    re.IGNORECASE,
)

# Parms that write files but don't carry Houdini's "write" file chooser tag.
OUTPUT_PARMS = {
    ("rop_alembic", "filename"),
    ("usdrender_rop", "outputimage"),
    ("usdrender_rop", "picture"),
    ("rop_geometry", "sopoutput"),
    ("karma", "picture"),
}

OUTPUT_PARM_NAMES = {"outputfilepath", "framelistfile", "savepath"}

# Per-frame and per-tile tokens. They must survive every edit: expanding them
# would turn a sequence or a UDIM set into a single file.
PATH_TOKEN_RE = re.compile(
    r"\$\{(?:FF|F\d*|T)\}"
    r"|\$(?:FF|F\d*|T)(?![A-Za-z0-9_])"
    r"|(?i:<udim>|<uvtile>|%\(udim\)d)"
)
_OS_RE = re.compile(r"\$\{OS\}|\$OS(?![A-Za-z0-9_])")


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def expand_keep_tokens(raw, node=None):
    """Expand variables in raw, but leave $F, <UDIM> and similar tokens as they are."""
    held = []

    def _hold(text):
        held.append(text)
        return f"<AXTOK{len(held) - 1}>"

    text = raw.replace("\\", "/")
    text = PATH_TOKEN_RE.sub(lambda m: _hold(m.group()), text)
    if node is not None:
        # expandString() has no node context, so $OS is resolved here.
        text = _OS_RE.sub(lambda m: _hold(node.name()), text)
    text = hou.text.expandString(text).replace("\\", "/")
    return re.sub(r"<AXTOK(\d+)>", lambda m: held[int(m.group(1))], text)


def filename_regex(template):
    """Regex for the file names that a path's last component can stand for."""
    name = os.path.basename(template.replace("\\", "/"))
    out, prev = [], 0
    for m in PATH_TOKEN_RE.finditer(name):
        out.append(re.escape(name[prev:m.start()]))
        token = m.group().lower()
        if token == "<uvtile>":
            out.append(r"u\d+_v\d+")
        elif token in ("$t", "${t}", "$ff", "${ff}"):
            out.append(r"-?\d+(?:\.\d+)?")
        else:
            out.append(r"-?\d+")
        prev = m.end()
    out.append(re.escape(name[prev:]))
    return re.compile("".join(out) + r"\Z", re.IGNORECASE)


def path_exists(template):
    """True if the file exists, or any frame/tile of a path with tokens does."""
    if not template:
        return False
    if not PATH_TOKEN_RE.search(template):
        if os.path.exists(template):
            return True
        if os.path.isabs(template):
            return False
        # Files that ship with Houdini, such as default.bgeo and Mandril.pic.
        for folder in ("", "geo/", "pic/"):
            try:
                if hou.findFile(folder + template):
                    return True
            except hou.OperationFailed:
                pass
        return False

    out, prev = [], 0
    for m in PATH_TOKEN_RE.finditer(template):
        out.append(glob.escape(template[prev:m.start()]))
        out.append("*")
        prev = m.end()
    out.append(glob.escape(template[prev:]))
    rx = filename_regex(template)
    return any(rx.match(os.path.basename(p)) for p in glob.iglob("".join(out)))


_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _check_folder(folder, templates):
    """{template: exists} for absolute paths in one folder. Doesn't use hou."""
    if PATH_TOKEN_RE.search(folder):
        return {t: path_exists(t) for t in templates}
    has_tokens = any(PATH_TOKEN_RE.search(t) for t in templates)
    if not has_tokens and len(templates) <= 8:
        return {t: os.path.exists(t) for t in templates}

    # One listing answers for every path in the folder.
    try:
        files = os.listdir(folder + "/")
    except OSError:
        return {t: not PATH_TOKEN_RE.search(t) and os.path.exists(t) for t in templates}
    names = {os.path.normcase(f) for f in files}
    by_shape = {}  # "a.#.exr": [every numbered a.*.exr]
    if has_tokens:
        for f in files:
            by_shape.setdefault(_NUMBER_RE.sub("#", f.lower()), []).append(f)

    result = {}
    for t in templates:
        name = os.path.basename(t)
        if PATH_TOKEN_RE.search(name):
            sample = PATH_TOKEN_RE.sub(
                lambda m: "u0_v0" if m.group().lower() == "<uvtile>" else "0", name)
            rx = filename_regex(name)
            shape = _NUMBER_RE.sub("#", sample.lower())
            result[t] = any(rx.match(f) for f in by_shape.get(shape, ()))
        else:
            result[t] = os.path.normcase(name) in names if name else True
    return result


class FileCheck:
    """Checks which absolute paths exist, on background threads.

    Slow or offline drives then never block Houdini. Call take() regularly
    from the main thread until done is True.
    """
    THREADS = 8

    def __init__(self, templates):
        folders = {}
        for t in set(templates):
            folders.setdefault(os.path.dirname(t), []).append(t)
        self._jobs = queue.SimpleQueue()
        self._results = queue.SimpleQueue()
        self._cancelled = False
        self._drives = {}
        self.remaining = sum(len(ts) for ts in folders.values())
        for job in folders.items():
            self._jobs.put(job)
        # Daemon threads: one stuck on a dead server can't keep Houdini open.
        for _ in range(min(self.THREADS, len(folders))):
            threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        while not self._cancelled:
            try:
                folder, templates = self._jobs.get_nowait()
            except queue.Empty:
                return
            try:
                # An offline drive or share is only waited for once per thread.
                drive = os.path.splitdrive(folder)[0]
                if drive not in self._drives:
                    self._drives[drive] = os.path.exists(drive + "/")
                online = self._drives[drive]
                result = _check_folder(folder, templates) if online else dict.fromkeys(templates, False)
            except (OSError, ValueError):
                result = dict.fromkeys(templates, False)
            self._results.put(result)

    @property
    def done(self):
        return self.remaining == 0

    def take(self):
        """Results that arrived since the last call, as {path: exists}."""
        found = {}
        while True:
            try:
                found.update(self._results.get_nowait())
            except queue.Empty:
                break
        self.remaining -= len(found)
        return found

    def cancel(self):
        self._cancelled = True


def retokenize(template, picked):
    """If picked is one frame/tile of template's file name, put the token back."""
    if PATH_TOKEN_RE.search(os.path.basename(template)):
        folder, name = os.path.split(picked.replace("\\", "/"))
        if filename_regex(template).match(name):
            return f"{folder.rstrip('/')}/{os.path.basename(template)}"
    return picked


def repath(template, old_folder, new_folder):
    """Move template from old_folder to new_folder; None if it isn't inside."""
    path = template.replace("\\", "/")
    old = old_folder.replace("\\", "/").rstrip("/")
    new = new_folder.replace("\\", "/").rstrip("/")
    if not old or not new or not path.lower().startswith(old.lower() + "/"):
        return None
    return new + path[len(old):]


def make_relative(template, variables):
    """Swap the longest matching prefix for its $VARIABLE; None if none match."""
    for name, value in variables:
        result = repath(template, value, f"${name}")
        if result is not None:
            return result
    return None


def common_folder(paths):
    """Deepest folder shared by all paths, or the first path's folder."""
    folders = [os.path.dirname(p) for p in paths if os.path.dirname(p)]
    if not folders:
        return ""
    try:
        return os.path.commonpath(folders).replace("\\", "/")
    except ValueError:  # different drives
        return folders[0]


def wildcard_to_regex(pattern, case_sensitive=False):
    """Everything is literal except * and ?."""
    rx = re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".")
    return re.compile(rx, 0 if case_sensitive else re.IGNORECASE)


def replace_literal(pattern, replacement, text):
    # A function keeps backslashes in Windows paths literal. Empty matches
    # (from a trailing *) are left alone so the text isn't inserted twice.
    return pattern.sub(lambda m: replacement if m.group() else "", text)


def houdini_variables():
    """Path variables as (name, value), longest value first."""
    known = {}
    for name in ("HIP", "JOB", "HFS", "HOME", "TEMP", "HSITE"):
        value = hou.text.expandString(f"${name}").replace("\\", "/").rstrip("/")
        if value and value != f"${name}":
            known[name] = value
    try:
        output, _ = hou.hscript("set")
    except hou.Error:
        output = ""
    for line in output.splitlines():
        name, sep, value = line.partition("=")
        name = name.strip()
        value = value.strip().strip("'\"").replace("\\", "/").rstrip("/")
        if sep and name and name not in known and "/" in value and os.path.isdir(value):
            known[name] = value
    return sorted(known.items(), key=lambda kv: -len(kv[1]))


# ---------------------------------------------------------------------------
# Scene scan
# ---------------------------------------------------------------------------
def _as_node(value):
    path = value[3:] if value.lower().startswith("op:") else value
    return hou.node(re.split(r"[\[{]", path)[0]) if path else None


def _looks_like_path(value):
    if not value or BLOCKED_VALUE_PATTERNS.match(value):
        return False
    if value.lower().startswith("op:") or _as_node(value) is not None:
        return True
    if len(value) < 4:
        return False
    return "/" in value or "\\" in value or bool(re.search(r"\.[a-zA-Z0-9]{2,6}$", value))


def _source_parm(parm):
    """The parm that set() really edits when parm is a channel reference."""
    for _ in range(20):
        ref = parm.getReferencedParm()
        if ref.path() == parm.path():
            break
        parm = ref
    return parm


def _known_parms(node, type_name):
    names = []
    for key, parm_names in NODE_PARAM_MAP.items():
        if type_name.startswith(key):
            names.extend(n for n in parm_names if n not in names)
    for name in names:
        parm = node.parm(name)
        if parm is None:
            continue
        yield parm
        if name.endswith("1"):  # multiparm: filepath1, filepath2, ...
            i = 2
            while node.parm(f"{name[:-1]}{i}") is not None:
                yield node.parm(f"{name[:-1]}{i}")
                i += 1


def _file_parms(node, type_name, cache):
    """Parms that Houdini itself treats as file paths, such as USD light textures.

    hou.fileReferences() would list these too, but it is one blocking call that
    can take minutes in a production scene.
    """
    for parm in node.parms():
        name = parm.name()
        key = (type_name, name)
        is_file = cache.get(key)
        if is_file is None:
            tmpl = parm.parmTemplate()
            is_file = cache[key] = (
                name not in BLOCKED_PARM_NAMES
                and tmpl.type() == hou.parmTemplateType.String
                and (tmpl.stringType() == hou.stringParmType.FileReference
                     or bool(FALLBACK_PARM_RE.match(name))))
        # Untouched defaults (default.pic, temp folders) aren't the user's links.
        if is_file and not parm.isAtDefault():
            yield parm


def scan_nodes(root=None):
    """Yield an entry per file path, and None in between.

    The None values let the caller pause the scan. Entries with "exists" set to
    None still need a disk check.
    """
    seen = set()
    is_file_parm = {}

    def _entry(parm):
        if parm.path() in seen:
            return None
        try:
            value = parm.eval()
            if not isinstance(value, str) or not _looks_like_path(value):
                return None
            entry = _make_entry(parm.node(), parm)
            if BLOCKED_VALUE_PATTERNS.match(entry["raw"]):
                return None
        except hou.Error:
            return None
        seen.add(parm.path())
        return entry

    stack = [root or hou.node("/")]
    while stack:
        node = stack.pop()
        found = []
        try:
            type_name = node.type().name()
            if type_name.split("::")[0] not in BLOCKED_NODE_TYPES:
                for parms in (_known_parms(node, type_name),
                              _file_parms(node, type_name, is_file_parm)):
                    found.extend(e for e in map(_entry, parms) if e)
            if not (isinstance(node, hou.OpNode) and node.isLockedHDA()):
                stack.extend(reversed(node.children()))
        except hou.ObjectWasDeleted:  # the scene changed while paused
            pass
        yield from found
        yield None


def collect_nodes(root=None):
    """Scan and check every file in one blocking call. The panel doesn't use this."""
    entries = [e for e in scan_nodes(root) if e]
    for e in entries:
        if e["exists"] is None:
            e["exists"] = path_exists(e["expanded"])
    return entries


def _make_entry(node, parm):
    edit_parm = _source_parm(parm)
    read_only = ""
    if edit_parm.keyframes():
        raw = edit_parm.rawValue()
        expanded = parm.eval()
        read_only = "Path is driven by an expression"
    else:
        raw = edit_parm.unexpandedString()
        if "`" in raw:
            expanded = parm.eval()
            read_only = "Path contains a backtick expression"
        else:
            expanded = expand_keep_tokens(raw, edit_parm.node())
            if edit_parm.isLocked():
                read_only = "Parameter is locked"

    target = _as_node(expanded)
    is_node_ref = target is not None or expanded.lower().startswith("op:")
    if is_node_ref:
        exists = target is not None
    elif os.path.isabs(expanded):
        exists = None  # checked later, away from the main thread
    else:
        exists = path_exists(expanded)

    node_type = node.type().name()
    is_output = not is_node_ref and (
        parm.parmTemplate().tags().get("filechooser_mode") == "write"
        or parm.name() in OUTPUT_PARM_NAMES
        or (node.type().nameComponents()[2], parm.name()) in OUTPUT_PARMS
    )

    return {
        "key":          parm.path(),
        "node":         node,
        "node_path":    node.path(),
        "node_type":    node_type,
        "parm_name":    parm.name(),
        "edit_parm":    edit_parm,
        "edit_key":     edit_parm.path(),
        "raw":          raw,
        "expanded":     expanded,
        "exists":       exists,
        "is_output":    is_output,
        "is_node_ref":  is_node_ref,
        "read_only":    read_only,
        # Built once here rather than on every filter keystroke. One field per
        # line, so a wildcard can't match across two fields.
        "_search_blob": "\n".join([node.path(), node_type, parm.name(), raw, expanded]),
    }


def is_missing(entry):
    return entry["exists"] is False and not entry["is_output"]


# ---------------------------------------------------------------------------
# Editing and searching (no UI)
# ---------------------------------------------------------------------------
def blocked_reason(entry):
    """Why this path can't be edited, or an empty string."""
    return "Points to a node, not a file" if entry["is_node_ref"] else entry["read_only"]


def apply_path_changes(changes, undo_label):
    """Write (entry, new_path) pairs in one undo step.

    Returns (number of paths written, [(entry, reason), ...]).
    """
    count, failures, done = 0, [], set()
    with hou.undos.group(f"AX Reference Manager: {undo_label}"):
        for e, new_path in changes:
            if blocked_reason(e):
                failures.append((e, blocked_reason(e)))
                continue
            if new_path == e["raw"] or e["edit_key"] in done:
                continue
            try:
                e["edit_parm"].set(new_path)
            except hou.ObjectWasDeleted:
                failures.append((e, "Node was deleted"))
            except (hou.PermissionError, PermissionError):
                failures.append((e, "Parameter is locked or read-only"))
            except (hou.Error, TypeError) as ex:
                failures.append((e, str(ex)))
            else:
                done.add(e["edit_key"])
                count += 1
    return count, failures


def _fuzzy_key(name):
    root, ext = os.path.splitext(name.lower())
    return re.sub(r"[-_ ]+", "_", root) + ext


def search_directory(root, entries, progress=None):
    """Find each entry's file name under root.

    Returns [(entry, candidate paths), ...], or None if progress(folder_count)
    returned False. Paths with tokens give one candidate per folder.
    """
    names, token_rx = {}, {}
    for e in entries:
        name = os.path.basename(e["expanded"])
        names[e["key"]] = name
        if name and PATH_TOKEN_RE.search(name):
            token_rx[name] = filename_regex(name)
    plain = [n for n in names.values() if n and n not in token_rx]
    exact = {n.lower(): [] for n in plain}
    fuzzy = {_fuzzy_key(n): [] for n in plain}
    tokens = {n: [] for n in token_rx}

    for i, (folder, _, files) in enumerate(os.walk(root)):
        if progress and i % 50 == 0 and progress(i) is False:
            return None
        folder = folder.replace("\\", "/").rstrip("/")
        for fname in files:
            if fname.lower() in exact:
                exact[fname.lower()].append(f"{folder}/{fname}")
            if _fuzzy_key(fname) in fuzzy:
                fuzzy[_fuzzy_key(fname)].append(f"{folder}/{fname}")
        for name, rx in token_rx.items():
            if any(rx.match(f) for f in files):
                tokens[name].append(f"{folder}/{name}")

    results = []
    for e in entries:
        name = names[e["key"]]
        found = tokens.get(name) or exact.get(name.lower()) or fuzzy.get(_fuzzy_key(name)) or []
        results.append((e, found))
    return results


# ---------------------------------------------------------------------------
# UI Constants
# ---------------------------------------------------------------------------
OK_GREEN = "#5a9e5a"
MISS_RED = "#d06060"

COL_STATUS, COL_NODE, COL_PARM, COL_PATH, COL_ACTIONS = range(5)
COL_HEADERS = ["", "Node", "Parm", "Path", "Actions"]

MODE_ALL, MODE_MISSING, MODE_FOUND, MODE_OUTPUTS = range(4)


def _plural(n, word="path"):
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------------------
# Delegates and UI Classes
# ---------------------------------------------------------------------------
class PathDelegate(QtWidgets.QStyledItemDelegate):
    def _get_window(self):
        widget = self.parent()
        while widget is not None:
            if hasattr(widget, "_find_pattern"):
                return widget
            widget = widget.parent() if hasattr(widget, "parent") else None
        return None

    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else QtWidgets.QApplication.style()

        text        = index.data(QtCore.Qt.ItemDataRole.DisplayRole) or ""
        exists      = index.data(QtCore.Qt.ItemDataRole.UserRole)
        win         = self._get_window()
        pattern     = win._find_pattern if win else None
        replace_str = win._replace_str  if win else None

        # Dynamically grab the text color from the active Houdini H22 Theme palette
        default_text_color = option.palette.color(QtGui.QPalette.ColorRole.Text)
        
        if exists is True:
            base_color = default_text_color
        elif exists is False:
            base_color = QtGui.QColor(MISS_RED)
        else:  # output file
            base_color = option.palette.color(QtGui.QPalette.ColorRole.PlaceholderText)
        if option.state & QtWidgets.QStyle.StateFlag.State_Selected:
            base_color = option.palette.color(QtGui.QPalette.ColorRole.HighlightedText)

        spans = []
        if pattern and text:
            try:
                for m in pattern.finditer(text):
                    if m.start() < m.end():
                        spans.append((m.start(), m.end()))
            except Exception:
                pass

        painter.save()

        opt = QtWidgets.QStyleOptionViewItem(option)
        opt.text = ""
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, option.widget)

        rect = style.subElementRect(
            QtWidgets.QStyle.SubElement.SE_ItemViewItemText, option, option.widget
        )
        rect = rect.adjusted(3, 0, -3, 0)

        fm        = QtGui.QFontMetrics(option.font)
        y         = rect.y() + (rect.height() + fm.ascent() - fm.descent()) // 2 - 1
        x         = rect.x()

        doing_replace = pattern and replace_str and spans

        if not spans:
            painter.setFont(option.font)
            painter.setPen(base_color)
            painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft,
                             fm.elidedText(text, QtCore.Qt.TextElideMode.ElideMiddle, rect.width()))
        elif not doing_replace:
            # Dynamically grab the highlight color from the theme
            highlight_bg = option.palette.color(QtGui.QPalette.ColorRole.Highlight)
            highlight_bg.setAlpha(180)
            highlight_fg = option.palette.color(QtGui.QPalette.ColorRole.HighlightedText)
            painter.setFont(option.font)
            i = 0
            while i < len(text):
                in_span = any(s <= i < e for s, e in spans)
                j = i + 1
                while j < len(text) and (any(s <= j < e for s, e in spans) == in_span):
                    j += 1
                segment = text[i:j]
                seg_w   = fm.horizontalAdvance(segment)
                if x + seg_w > rect.right():
                    painter.setPen(base_color)
                    painter.drawText(x, y, fm.elidedText(segment, QtCore.Qt.TextElideMode.ElideRight, rect.right() - x))
                    break
                if in_span:
                    painter.fillRect(QtCore.QRect(x, rect.y() + 1, seg_w, rect.height() - 2), highlight_bg)
                    painter.setPen(highlight_fg)
                else:
                    painter.setPen(base_color)
                painter.drawText(x, y, segment)
                x += seg_w
                i  = j
        else:
            ADD_COLOR = QtGui.QColor("#60b060") 
            painter.setFont(option.font)

            segments = []
            prev = 0
            for s, e in spans:
                if prev < s:
                    segments.append((text[prev:s], base_color))
                segments.append((replace_str if replace_str else "", ADD_COLOR))
                prev = e
            if prev < len(text):
                segments.append((text[prev:], base_color))

            for seg_text, color in segments:
                seg_w = fm.horizontalAdvance(seg_text)
                if x + seg_w > rect.right():
                    remaining = rect.right() - x
                    if remaining > fm.horizontalAdvance("…"):
                        painter.setPen(color)
                        painter.drawText(x, y, fm.elidedText(seg_text, QtCore.Qt.TextElideMode.ElideRight, remaining))
                    break
                painter.setPen(color)
                painter.drawText(x, y, seg_text)
                x += seg_w

        painter.restore()


class ActionsDelegate(QtWidgets.QStyledItemDelegate):
    """
    Paints the 'Browse' / open-folder buttons for the Actions column instead of
    creating real widgets per row, which made every filter keystroke slow.
    """
    BROWSE_WIDTH = 62
    REVEAL_WIDTH = 28
    SPACING = 4
    MARGIN = 4

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        self._pressed = None  # (row, "browse"|"reveal")

    def _rects(self, option):
        rect = option.rect.adjusted(self.MARGIN, 3, -self.MARGIN, -3)
        browse_rect = QtCore.QRect(rect.x(), rect.y(), self.BROWSE_WIDTH, rect.height())
        reveal_rect = QtCore.QRect(browse_rect.right() + self.SPACING, rect.y(),
                                   self.REVEAL_WIDTH, rect.height())
        return {"browse": browse_rect, "reveal": reveal_rect}

    def _enabled(self, row, key):
        e = self._window.entry_at(row)
        if e is None or e["is_node_ref"]:
            return False
        return key == "reveal" or not e["read_only"]

    def paint(self, painter, option, index):
        style = option.widget.style() if option.widget else QtWidgets.QApplication.style()

        base_opt = QtWidgets.QStyleOptionViewItem(option)
        base_opt.text = ""
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, base_opt, painter, option.widget)

        State = QtWidgets.QStyle.StateFlag
        for key, rect in self._rects(option).items():
            btn_opt = QtWidgets.QStyleOptionButton()
            btn_opt.rect = rect
            btn_opt.palette = option.palette
            if key == "browse":
                btn_opt.text = "Browse"
            else:
                btn_opt.icon = get_icon("BUTTONS_folder")
                btn_opt.iconSize = QtCore.QSize(16, 16)
            btn_opt.state = State.State_None
            if self._enabled(index.row(), key):
                btn_opt.state |= State.State_Enabled
            btn_opt.state |= (State.State_Sunken if self._pressed == (index.row(), key)
                              else State.State_Raised)
            painter.save()
            if not btn_opt.state & State.State_Enabled:
                painter.setOpacity(0.35)
            style.drawControl(QtWidgets.QStyle.ControlElement.CE_PushButton, btn_opt, painter, option.widget)
            painter.restore()

    def editorEvent(self, event, model, option, index):
        if event.type() not in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
            return False
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return False

        row = index.row()
        pos = event.position().toPoint()
        hit = next((key for key, rect in self._rects(option).items()
                    if rect.contains(pos) and self._enabled(row, key)), None)
        view = option.widget

        if event.type() == QtCore.QEvent.Type.MouseButtonPress:
            self._pressed = (row, hit) if hit else None
            if view:
                view.viewport().update()
            return hit is not None

        pressed, self._pressed = self._pressed, None
        if view:
            view.viewport().update()
        if hit is None or pressed != (row, hit):
            return False
        if hit == "browse":
            self._window._browse_single(row)
        else:
            self._window._reveal_in_explorer(row)
        return True


class AXReferenceManagerWindow(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AX Reference Manager")
        self.resize(1000, 600)

        self._entries = []
        self._filtered = []
        self._find_pattern = None
        self._replace_str = None
        self._last_hou_selection = set()
        self._unchecked_types = set()
        self._sort_col = None
        self._sort_desc = False
        self._failures = []
        self._scan = None         # running scan_nodes() generator
        self._scan_found = []
        self._scan_message = False
        self._file_check = None   # running FileCheck
        self._next_update = 0.0

        self._scan_timer = QtCore.QTimer(self)
        self._scan_timer.setInterval(0)
        self._scan_timer.timeout.connect(self._scan_step)
        self._check_timer = QtCore.QTimer(self)
        self._check_timer.setInterval(50)
        self._check_timer.timeout.connect(self._take_file_checks)

        self._sel_timer = QtCore.QTimer(self)
        self._sel_timer.setInterval(300)
        self._sel_timer.timeout.connect(self._sync_houdini_selection)

        # Re-filter once typing pauses, not on every keystroke.
        self._search_timer = QtCore.QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self._apply_filter)

        self._build_ui()
        self._build_shortcuts()
        self.refresh()
        self._sel_timer.start()

    # -- UI construction ----------------------------------------------------
    def _button(self, text, slot, tip, icon=None):
        btn = QtWidgets.QPushButton(text)
        if icon:
            btn.setIcon(get_icon(icon))
        btn.setToolTip(tip)
        btn.clicked.connect(lambda *_: slot())
        return btn

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(5)

        # ---- filter rows ----
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        self.search_box = QtWidgets.QLineEdit()
        self.search_box.setPlaceholderText("Filter by node, type or path (* and ? are wildcards)")
        self.search_box.setToolTip("Show only rows that contain this text (Ctrl+F)\n"
                                   "* matches any text, ? matches one character. Example: tex*.exr")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(lambda *_: self._search_timer.start())
        row.addWidget(self.search_box, 1)

        self.type_filter_btn = self._button(
            "Type: All", self._show_type_filter_popup, "Choose which node types to list", "BUTTONS_filter")
        row.addWidget(self.type_filter_btn)

        self.btn_solo = QtWidgets.QPushButton(get_icon("BUTTONS_solo"), "Solo")
        self.btn_solo.setCheckable(True)
        self.btn_solo.setToolTip("List only paths on or inside the nodes selected in Houdini")
        self.btn_solo.toggled.connect(lambda *_: self._apply_filter())
        row.addWidget(self.btn_solo)

        row.addWidget(self._button("Refresh", self._on_refresh_clicked,
                                   "Scan the scene again (F5)", "BUTTONS_reload"))
        root.addLayout(row)

        # Lists on the left, actions on the right. See _fit_tool_row().
        self._tool_row = QtWidgets.QWidget()
        # Fits the narrow version; the full width would stop the panel from shrinking.
        self._tool_row.setMinimumWidth(480)
        self._tool_layout = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, self._tool_row)
        self._tool_layout.setContentsMargins(0, 0, 0, 0)
        self._tool_layout.setSpacing(5)
        self._mode_bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self._mode_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._mode_group = QtWidgets.QButtonGroup(self)
        self._mode_group.setExclusive(True)
        for mode, tip in ((MODE_ALL, "List every file the scene reads"),
                          (MODE_MISSING, "List only files that don't exist"),
                          (MODE_FOUND, "List only files that exist"),
                          (MODE_OUTPUTS, "List only files the scene writes, such as renders and caches")):
            btn = QtWidgets.QPushButton()
            btn.setCheckable(True)
            btn.setChecked(mode == MODE_ALL)
            btn.setToolTip(tip)
            self._mode_group.addButton(btn, mode)
            row.addWidget(btn)
        self._mode_group.idClicked.connect(lambda *_: self._apply_filter())
        row.addStretch()
        self._tool_layout.addWidget(self._mode_bar)

        self._action_bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self._action_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addStretch()
        abs_tip = "Replace $VARIABLES with full paths. Frame and UDIM tokens are kept."
        rel_tip = "Replace the start of full paths with $HIP, $JOB or another matching variable"
        self.btn_relink = self._button(
            "Relink…", self._relink_selected,
            "One row: pick a new file. Several rows: move them to a new folder.")
        self.btn_repath = self._button(
            "Repath Folder…", self._repath_folder,
            "Swap an old folder for a new one in the selected rows, or in all missing rows if none are selected")
        self.btn_search = self._button(
            "Search Directory…", self._search_in_directory,
            "Look for the selected files, or all missing files, in a folder and its subfolders")
        self.btn_make_abs = self._button("Make Absolute", self._make_absolute, abs_tip)
        self.btn_make_rel = self._button("Make Relative", self._make_relative, rel_tip)
        # Stands in for the two buttons above when the panel is narrow.
        self.btn_more = QtWidgets.QPushButton("More")
        menu = QtWidgets.QMenu(self.btn_more)
        menu.setToolTipsVisible(True)
        menu.addAction("Make Absolute", self._make_absolute).setToolTip(abs_tip)
        menu.addAction("Make Relative", self._make_relative).setToolTip(rel_tip)
        self.btn_more.setMenu(menu)
        self.btn_more.hide()
        for btn in (self.btn_relink, self.btn_repath, self.btn_search,
                    self.btn_make_abs, self.btn_make_rel, self.btn_more):
            row.addWidget(btn)

        self.abs_view_cb = QtWidgets.QCheckBox("Absolute paths")
        self.abs_view_cb.setToolTip("Display full paths instead of $VARIABLES. Parameters don't change.\n"
                                    "Unavailable while Find has text, because Replace edits the stored path.")
        self.abs_view_cb.toggled.connect(lambda *_: self._apply_filter())
        row.addWidget(self.abs_view_cb)
        self._tool_layout.addWidget(self._action_bar, 1)
        root.addWidget(self._tool_row)

        self._build_type_popup()
        self._build_table()
        root.addWidget(self.table, 1)
        self._build_find_replace(root)

        # ---- result line ----
        self.status_label = QtWidgets.QLabel()
        self.status_label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.status_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                        QtWidgets.QSizePolicy.Policy.Preferred)
        self.status_label.linkActivated.connect(lambda *_: self._show_failures())
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.status_label, 1)
        self.selection_label = QtWidgets.QLabel()
        self.selection_label.setStyleSheet("font-weight:bold;")
        row.addWidget(self.selection_label)
        root.addLayout(row)

    def _build_type_popup(self):
        self._type_popup = QtWidgets.QFrame(self, QtCore.Qt.WindowType.Popup)
        lay = QtWidgets.QVBoxLayout(self._type_popup)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(self._button("All", lambda: self._set_all_types(True), "List every node type"))
        top.addWidget(self._button("None", lambda: self._set_all_types(False), "Clear all node types"))
        lay.addLayout(top)
        self._type_list = QtWidgets.QListWidget()
        self._type_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._type_list.setFixedWidth(220)
        self._type_list.itemChanged.connect(self._on_type_filter_changed)
        lay.addWidget(self._type_list)
        self._type_popup.hide()

    def _build_table(self):
        self.table = QtWidgets.QTableWidget(0, len(COL_HEADERS))
        self.table.setHorizontalHeaderLabels(COL_HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)

        Mode = QtWidgets.QHeaderView.ResizeMode
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(24)
        header.setDefaultAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        for col, mode, width in ((COL_STATUS, Mode.Fixed, 26), (COL_NODE, Mode.Interactive, 180),
                                 (COL_PARM, Mode.Interactive, 80), (COL_PATH, Mode.Stretch, None),
                                 (COL_ACTIONS, Mode.Fixed, 104)):
            header.setSectionResizeMode(col, mode)
            if width:
                self.table.setColumnWidth(col, width)
        # Rows map to self._filtered by index, so that list is what gets
        # sorted. Qt's own sorting would break the mapping.
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._on_header_clicked)

        self.table.setItemDelegateForColumn(COL_PATH, PathDelegate(self.table))
        self.table.setItemDelegateForColumn(COL_ACTIONS, ActionsDelegate(self, self.table))
        self.table.doubleClicked.connect(self._on_double_click)
        self.table.itemSelectionChanged.connect(self._update_action_bar)
        self.table.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)

        self._empty_label = QtWidgets.QLabel()
        self._empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        self._empty_label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QtWidgets.QVBoxLayout(self.table.viewport()).addWidget(self._empty_label)

    def _build_find_replace(self, root):
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)

        self.find_edit = QtWidgets.QLineEdit()
        self.find_edit.setPlaceholderText("Find (* and ? are wildcards)")
        self.find_edit.setToolTip("Text to replace in the listed paths (Ctrl+H)")
        self.find_edit.setClearButtonEnabled(True)
        self.find_edit.textChanged.connect(lambda *_: self._on_find_changed())
        self.replace_edit = QtWidgets.QLineEdit()
        self.replace_edit.setPlaceholderText("Replace with")
        self.replace_edit.textChanged.connect(lambda *_: self._on_find_changed())
        grid.addWidget(self.find_edit, 0, 0)
        grid.addWidget(self.replace_edit, 0, 1)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        self.match_case_cb = QtWidgets.QCheckBox("Case sensitive")
        self.match_case_cb.toggled.connect(lambda *_: self._on_find_changed())
        row.addWidget(self.match_case_cb)
        self._match_label = QtWidgets.QLabel()
        row.addWidget(self._match_label)
        row.addStretch()
        self.btn_replace_sel = self._button("Replace in Selected", self._replace_selected,
                                            "Replace the text in the selected rows")
        self.btn_replace_all = self._button("Replace All", self._replace_all,
                                            "Replace the text in every listed row")
        row.addWidget(self.btn_replace_sel)
        row.addWidget(self.btn_replace_all)
        grid.addLayout(row, 1, 0, 1, 2)
        root.addLayout(grid)

    def _build_shortcuts(self):
        Ctx = QtCore.Qt.ShortcutContext
        for widget, keys, slot, ctx in (
            (self, "Ctrl+F", self._focus_filter, Ctx.WidgetWithChildrenShortcut),
            (self, "Ctrl+H", self._focus_find, Ctx.WidgetWithChildrenShortcut),
            (self, "F5", self._on_refresh_clicked, Ctx.WidgetWithChildrenShortcut),
            (self.table, "Ctrl+C", self._copy_paths, Ctx.WidgetShortcut),
            (self.table, "Return", self._select_nodes, Ctx.WidgetShortcut),
            (self.table, "Enter", self._select_nodes, Ctx.WidgetShortcut),
        ):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(keys), widget)
            shortcut.setContext(ctx)
            shortcut.activated.connect(slot)

    def _focus_filter(self):
        self.search_box.setFocus()
        self.search_box.selectAll()

    def _focus_find(self):
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    # -- Messages -----------------------------------------------------------
    def _show_result(self, text, failures=()):
        self._failures = list(failures)
        message = html.escape(text)
        if self._failures:
            n = len(self._failures)
            reasons = {reason for _, reason in self._failures}
            why = reasons.pop() if len(reasons) == 1 else "several reasons"
            message += (f" <span style='color:{MISS_RED}'>{n} skipped: {html.escape(why)}.</span>"
                        f" <a href='details' style='color:{MISS_RED}'>Details</a>")
        self.status_label.setText(message)
        self.status_label.setToolTip(text)

    def _show_failures(self):
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Skipped paths")
        lines = [f"{e['key']}\n    {reason}" for e, reason in self._failures]
        box.setText(f"{_plural(len(lines))} not changed.")
        box.setInformativeText("\n".join(lines[:10]) + ("\n…" if len(lines) > 10 else ""))
        if len(lines) > 10:
            box.setDetailedText("\n".join(lines))
        box.exec()

    def _confirm_all(self, action, entries):
        answer = QtWidgets.QMessageBox.question(
            self, action, f"{action} for all {_plural(len(entries), 'listed row')}?")
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    def _node_deleted(self):
        self.refresh()
        self._show_result("That node was deleted. The list is now up to date.")

    # -- Scan and filter ----------------------------------------------------
    def refresh(self):
        """Start a scan. The current list stays up until the new one is ready."""
        self._scan = scan_nodes()
        self._scan_found = []
        self._scan_message = False
        # Small scenes finish here, so the list doesn't flicker after an edit.
        self._scan_step(0.05)
        if self._scan is not None:
            self._scan_timer.start()
            self._update_action_bar()
            if not self._entries:
                self._empty_label.setText("Scanning scene…")

    def _scan_step(self, budget=0.015):
        """Scan for a few milliseconds, then hand control back to Houdini."""
        end = time.perf_counter() + budget
        for entry in self._scan:
            if entry:
                self._scan_found.append(entry)
            if time.perf_counter() > end:
                return
        self._scan = None
        self._scan_timer.stop()
        self._finish_scan()

    def _finish_scan(self):
        # Show the last known state of each file until it is checked again.
        known = {e["expanded"]: e["exists"] for e in self._entries}
        self._entries, self._scan_found = self._scan_found, []
        to_check = []
        for e in self._entries:
            if e["exists"] is None:
                to_check.append(e["expanded"])
                e["exists"] = known.get(e["expanded"])
        if self._file_check:
            self._file_check.cancel()
        self._file_check = FileCheck(to_check) if to_check else None
        self._next_update = 0.0
        if self._file_check:
            self._check_timer.start()

        self._last_hou_selection = {n.path() for n in hou.selectedNodes()}
        self._rebuild_type_list()
        self._apply_filter()
        if self._scan_message:
            self._scan_message = False
            self._show_result(f"Scan finished. {_plural(len(self._entries))} in the scene.")

    def _take_file_checks(self):
        check = self._file_check
        if check is None:
            self._check_timer.stop()
            return
        # Redrawing takes longer with more rows, so redraw less often then.
        start = time.perf_counter()
        if start < self._next_update:
            return
        results = check.take()
        if check.done:
            self._file_check = None
            self._check_timer.stop()
        if not results:
            return
        for e in self._entries:
            if e["expanded"] in results and not e["is_node_ref"]:
                e["exists"] = results[e["expanded"]]
        self._apply_filter()
        now = time.perf_counter()
        self._next_update = now + max(0.2, 5 * (now - start))

    def _on_refresh_clicked(self):
        self.refresh()
        if self._scan is None:
            self._show_result(f"Scan finished. {_plural(len(self._entries))} in the scene.")
        else:
            self._scan_message = True

    def closeEvent(self, event):
        self._sel_timer.stop()
        if self._file_check:
            self._file_check.cancel()
        super().closeEvent(event)

    def hideEvent(self, event):
        self._sel_timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        self._sel_timer.start()
        super().showEvent(event)

    def _fit_tool_row(self):
        """Wrap the actions below the list buttons, then shorten them, to fit the width."""
        def _width(*widgets):
            return sum(w.sizeHint().width() + 4 for w in widgets)

        room = self.width() - 12  # window margins
        modes = _width(*self._mode_group.buttons())
        shared = _width(self.btn_relink, self.btn_repath, self.btn_search, self.abs_view_cb)
        actions = shared + _width(self.btn_make_abs, self.btn_make_rel)
        Direction = QtWidgets.QBoxLayout.Direction
        one_row = modes + actions + 10 <= room
        self._tool_layout.setDirection(Direction.LeftToRight if one_row else Direction.TopToBottom)
        full = one_row or actions <= room
        self.btn_make_abs.setVisible(full)
        self.btn_make_rel.setVisible(full)
        self.btn_more.setVisible(not full)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_tool_row()
        # In a narrow panel the path needs the room; the node tooltip has the parm.
        self.table.setColumnHidden(COL_PARM, self.width() < 600)

    def _apply_filter(self):
        selected = {e["key"] for e in self._selected_entries()}
        text = self.search_box.text().strip()
        text_rx = wildcard_to_regex(text) if text else None
        solo = self.btn_solo.isChecked()
        solo_paths = [n.path() for n in hou.selectedNodes()] if solo else []

        def _passes(e):
            if e["node_type"] in self._unchecked_types:
                return False
            if solo and not any(e["node_path"] == p or e["node_path"].startswith(p.rstrip("/") + "/")
                                for p in solo_paths):
                return False
            return text_rx is None or bool(text_rx.search(e["_search_blob"]))

        # The counts follow every filter except the choice between these lists.
        passing = [e for e in self._entries if _passes(e)]
        outputs = [e for e in passing if e["is_output"]]
        rows = [e for e in passing if not e["is_output"]]
        missing = [e for e in rows if is_missing(e)]
        found = [e for e in rows if e["exists"]]
        by_mode = {MODE_ALL: rows, MODE_MISSING: missing, MODE_FOUND: found, MODE_OUTPUTS: outputs}
        for mode, label in ((MODE_ALL, "All"), (MODE_MISSING, "Missing"), (MODE_FOUND, "Found"),
                            (MODE_OUTPUTS, "Outputs")):
            btn = self._mode_group.button(mode)
            btn.setText(f"{label} {len(by_mode[mode])}")
            font = btn.font()
            font.setBold(btn.isChecked())
            btn.setFont(font)
        self._fit_tool_row()  # the counts change the button widths

        mode = self._mode_group.checkedId()
        self._filtered = list(by_mode[mode])
        self._sort_filtered()

        if self._filtered:
            self._empty_label.hide()
        else:
            if not self._entries:
                message = "No file references in this scene"
            elif solo and not solo_paths:
                message = "Select a node in Houdini to use Solo"
            elif mode in (MODE_MISSING, MODE_FOUND) and any(e["exists"] is None for e in rows):
                message = "Checking files…"
            elif mode == MODE_MISSING and rows:
                message = "No missing files"
            else:
                message = "No paths match the current filters"
            self._empty_label.setText(message)
            self._empty_label.show()

        self._populate_table(selected)
        self._update_match_label()

    def _display_path(self, e):
        absolute = self.abs_view_cb.isChecked() and self._find_pattern is None
        return e["expanded"] if absolute else e["raw"]

    def _sort_filtered(self):
        if self._sort_col is None:
            return
        keys = {
            COL_STATUS: lambda e: 0 if is_missing(e) else 2 if e["is_output"] else 1,
            COL_NODE:   lambda e: e["node_path"].lower(),
            COL_PARM:   lambda e: e["parm_name"].lower(),
            COL_PATH:   lambda e: self._display_path(e).lower(),
        }
        self._filtered.sort(key=keys[self._sort_col], reverse=self._sort_desc)

    def _on_header_clicked(self, col):
        if col != COL_ACTIONS:
            self._sort_desc = not self._sort_desc if col == self._sort_col else False
            self._sort_col = col
        header = self.table.horizontalHeader()
        header.setSortIndicatorShown(self._sort_col is not None)
        if self._sort_col is not None:
            Order = QtCore.Qt.SortOrder
            header.setSortIndicator(
                self._sort_col, Order.DescendingOrder if self._sort_desc else Order.AscendingOrder)
        self._apply_filter()

    def _populate_table(self, selected_keys):
        v_scroll = self.table.verticalScrollBar().value()
        Item = QtWidgets.QTableWidgetItem
        neutral = self.palette().color(QtGui.QPalette.ColorRole.PlaceholderText)

        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        try:
            self.table.clearSelection()
            self.table.clearContents()
            self.table.setRowCount(len(self._filtered))
            for row, e in enumerate(self._filtered):
                if e["is_output"]:
                    symbol, color, tip = "●", neutral, "Output file, written by this node"
                elif e["exists"] is None:
                    symbol, color, tip = "…", neutral, "Checking whether the file exists"
                elif e["exists"]:
                    symbol, color, tip = "●", QtGui.QColor(OK_GREEN), "File found"
                else:
                    symbol, color, tip = "✕", QtGui.QColor(MISS_RED), "File not found"
                status = Item(symbol)
                status.setForeground(color)
                status.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                status.setToolTip(tip)
                self.table.setItem(row, COL_STATUS, status)

                node_item = Item(e["node_path"])
                node_item.setToolTip(f"{e['node_path']}\nType: {e['node_type']}\nParameter: {e['parm_name']}\n"
                                     "Double-click to select the node")
                self.table.setItem(row, COL_NODE, node_item)

                parm_item = Item(e["parm_name"])
                parm_tip = e["parm_name"]
                if e["edit_key"] != e["key"]:
                    parm_tip += f"\nLinked to {e['edit_key']}. Edits change that parameter."
                parm_item.setToolTip(parm_tip)
                self.table.setItem(row, COL_PARM, parm_item)

                path_item = Item(self._display_path(e))
                path_item.setData(QtCore.Qt.ItemDataRole.UserRole,
                                  None if e["is_output"] else e["exists"])
                path_item.setToolTip("\n".join(filter(None, (e["raw"], e["expanded"], e["read_only"]))))
                self.table.setItem(row, COL_PATH, path_item)

                actions = Item()
                actions.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
                actions.setToolTip(
                    blocked_reason(e) or "Browse: pick a new file\nFolder icon: open the containing folder")
                self.table.setItem(row, COL_ACTIONS, actions)
            self._select_rows(i for i, e in enumerate(self._filtered) if e["key"] in selected_keys)
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)

        self.table.verticalScrollBar().setValue(v_scroll)
        self._update_action_bar()

    # -- Selection ----------------------------------------------------------
    def entry_at(self, row):
        return self._filtered[row] if 0 <= row < len(self._filtered) else None

    def _selected_entries(self):
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        return [self._filtered[r] for r in rows if r < len(self._filtered)]

    def _select_rows(self, rows):
        Flag = QtCore.QItemSelectionModel.SelectionFlag
        model = self.table.selectionModel()
        for row in rows:
            model.select(self.table.model().index(row, COL_NODE), Flag.Select | Flag.Rows)

    def _targets(self):
        """Selected rows, or the listed missing files if nothing is selected."""
        return self._selected_entries() or [
            e for e in self._filtered if is_missing(e) and not blocked_reason(e)]

    def _split_targets(self):
        """Targets as (editable entries, [(entry, reason), ...])."""
        targets = self._targets()
        skipped = [(e, blocked_reason(e)) for e in targets if blocked_reason(e)]
        editable = [e for e in targets if not blocked_reason(e)]
        if not editable:
            self._show_result("No paths changed.", skipped)
        return editable, skipped

    def _update_action_bar(self):
        count = len(self._selected_entries())
        scanning = self._scan is not None
        checking = self._file_check.remaining if self._file_check else 0
        self.selection_label.setText(", ".join(filter(None, (
            f"{count} selected" if count else "",
            "scanning scene…" if scanning else f"checking {_plural(checking, 'file')}…" if checking else "",
        ))))
        # During a scan the list may predate the last edit, so it can't be edited.
        self.table.setEnabled(not scanning)
        if scanning:
            for btn in (self.btn_relink, self.btn_replace_sel, self.btn_replace_all,
                        self.btn_make_abs, self.btn_make_rel, self.btn_more,
                        self.btn_repath, self.btn_search):
                btn.setEnabled(False)
            return
        self.btn_relink.setEnabled(count > 0)
        self.btn_replace_sel.setEnabled(count > 0)
        self.btn_replace_all.setEnabled(bool(self._filtered))
        for btn in (self.btn_make_abs, self.btn_make_rel, self.btn_more):
            btn.setEnabled(bool(self._filtered))
        # Without a selection these act on all missing files, so wait until
        # every file has been checked.
        has_targets = bool(self._targets()) and (
            count > 0 or all(e["exists"] is not None for e in self._filtered))
        self.btn_repath.setEnabled(has_targets)
        self.btn_search.setEnabled(has_targets)

    def _sync_houdini_selection(self):
        try:
            selected = {n.path() for n in hou.selectedNodes()}
        except hou.Error:
            return
        if selected == self._last_hou_selection:
            return
        self._last_hou_selection = selected
        if self.btn_solo.isChecked():
            self._apply_filter()

        rows = [i for i, e in enumerate(self._filtered) if e["node_path"] in selected]
        if rows:
            self.table.blockSignals(True)
            self.table.clearSelection()
            self._select_rows(rows)
            self.table.blockSignals(False)
            self._update_action_bar()

    def _select_nodes(self):
        entries = self._selected_entries()
        if not entries:
            return
        try:
            hou.clearAllSelected()
            for e in entries:
                e["node"].setSelected(True)
            pane = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
            if pane:
                pane.cd(entries[0]["node"].parent().path())
                pane.homeToSelection()
        except hou.ObjectWasDeleted:
            self._node_deleted()
        except hou.Error as ex:
            self._show_result(f"Could not select the node: {ex}")

    def _on_double_click(self, index):
        if index.column() != COL_ACTIONS:
            self._select_nodes()

    # -- Type filter --------------------------------------------------------
    def _rebuild_type_list(self):
        types = sorted({e["node_type"] for e in self._entries})
        self._type_list.blockSignals(True)
        self._type_list.clear()
        for t in types:
            item = QtWidgets.QListWidgetItem(t)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Unchecked if t in self._unchecked_types
                               else QtCore.Qt.CheckState.Checked)
            self._type_list.addItem(item)
        self._type_list.setFixedHeight(max(1, min(len(types), 15)) * 24 + 8)
        self._type_list.blockSignals(False)
        self._update_type_btn_label()

    def _show_type_filter_popup(self):
        btn = self.type_filter_btn
        self._type_popup.move(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        self._type_popup.show()
        self._type_popup.raise_()

    def _on_type_filter_changed(self, *_):
        # Remember what was switched off, so types that appear later are listed.
        for i in range(self._type_list.count()):
            item = self._type_list.item(i)
            if item.checkState() == QtCore.Qt.CheckState.Checked:
                self._unchecked_types.discard(item.text())
            else:
                self._unchecked_types.add(item.text())
        self._update_type_btn_label()
        self._apply_filter()

    def _update_type_btn_label(self):
        types = [self._type_list.item(i).text() for i in range(self._type_list.count())]
        checked = sum(1 for t in types if t not in self._unchecked_types)
        label = "All" if checked == len(types) else "None" if not checked else f"{checked}/{len(types)}"
        self.type_filter_btn.setText(f"Type: {label}")

    def _set_all_types(self, checked):
        state = QtCore.Qt.CheckState.Checked if checked else QtCore.Qt.CheckState.Unchecked
        self._type_list.blockSignals(True)
        for i in range(self._type_list.count()):
            self._type_list.item(i).setCheckState(state)
        self._type_list.blockSignals(False)
        self._on_type_filter_changed()

    # -- Edits --------------------------------------------------------------
    def _apply_changes(self, changes, undo_label, verb, skipped=()):
        count, failures = apply_path_changes(changes, undo_label)
        failures = list(skipped) + failures
        if count or any(reason == "Node was deleted" for _, reason in failures):
            self.refresh()
        text = f"{verb} {_plural(count)}." if count else "No paths changed."
        self._show_result(text, failures)

    def _choose_file(self, e):
        picked = hou.ui.selectFile(
            start_directory=os.path.dirname(e["expanded"]),
            title=f"Relink {e['node_path']} [{e['parm_name']}]",
            # Lets the chooser return name.$F4.ext for a frame sequence.
            collapse_sequences=bool(PATH_TOKEN_RE.search(e["expanded"])),
            file_type=hou.fileType.Any,
            chooser_mode=hou.fileChooserMode.Read,
        )
        return retokenize(e["expanded"], picked) if picked else ""

    def _browse_single(self, row):
        e = self.entry_at(row)
        if e is None:
            return
        new_path = self._choose_file(e)
        if new_path:
            self._apply_changes([(e, new_path)], "Relink", "Relinked")

    def _relink_selected(self):
        entries = self._selected_entries()
        if len(entries) > 1:
            self._repath_folder()
        elif entries and blocked_reason(entries[0]):
            self._apply_changes([(entries[0], "")], "Relink", "Relinked")  # reports why
        elif entries:
            self._browse_single(self._filtered.index(entries[0]))

    def _repath_folder(self):
        entries, skipped = self._split_targets()
        if not entries:
            return
        dlg = RepathDialog(entries, self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._apply_changes(dlg.changes(), "Repath Folder", "Repathed", skipped)

    def _search_in_directory(self):
        entries, skipped = self._split_targets()
        if not entries:
            return
        picked = hou.ui.selectFile(
            title=f"Folder to search for {_plural(len(entries), 'file')}",
            collapse_sequences=False,
            file_type=hou.fileType.Directory,
            chooser_mode=hou.fileChooserMode.Read,
        )
        if not picked:
            return
        folder = hou.text.expandString(picked)
        if not os.path.isdir(folder):
            self._show_result(f"Folder not found: {folder}")
            return

        progress = QtWidgets.QProgressDialog("Searching…", "Cancel", 0, 0, self)
        progress.setWindowTitle("Search Directory")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()

        def _tick(count):
            progress.setLabelText(f"Searching… {_plural(count, 'folder')} checked")
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        results = search_directory(folder, entries, _tick)
        progress.close()
        progress.deleteLater()

        if results is None:
            self._show_result("Search cancelled.")
        elif not any(candidates for _, candidates in results):
            self._show_result(f"No matching files in {folder}.")
        else:
            dlg = SearchResultsDialog(results, folder, self)
            if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
                self._apply_changes(dlg.changes(), "Search Directory", "Relinked", skipped)

    def _bulk_targets(self, action):
        """Selected rows, or every listed row once the user confirms."""
        entries = self._selected_entries()
        if entries:
            return entries
        # Without a selection, rows that can't be edited are left out quietly.
        entries = [e for e in self._filtered if not blocked_reason(e)]
        return entries if entries and self._confirm_all(action, entries) else None

    def _make_absolute(self):
        entries = self._bulk_targets("Make Absolute")
        if entries:
            self._apply_changes([(e, e["expanded"]) for e in entries if "$" in e["raw"]],
                                "Make Absolute", "Made absolute:")

    def _make_relative(self):
        entries = self._bulk_targets("Make Relative")
        if not entries:
            return
        variables = houdini_variables()
        changes = []
        for e in entries:
            # A path that already starts with a variable stays as it is.
            new_path = None if e["raw"].startswith("$") else make_relative(e["expanded"], variables)
            if new_path:
                changes.append((e, new_path))
        self._apply_changes(changes, "Make Relative", "Made relative:")

    # -- Find / Replace -----------------------------------------------------
    def _on_find_changed(self):
        text = self.find_edit.text()
        self._find_pattern = wildcard_to_regex(text, self.match_case_cb.isChecked()) if text else None
        self._replace_str = self.replace_edit.text()
        # Replace edits the stored text, so the table shows that text, not
        # absolute paths, while there is something to find.
        if self.abs_view_cb.isEnabled() == bool(text):
            self.abs_view_cb.setEnabled(not text)
            if self.abs_view_cb.isChecked():
                self._apply_filter()
        self._update_match_label()
        self.table.viewport().update()

    def _update_match_label(self):
        if self._find_pattern is None:
            self._match_label.setText("")
            return
        count = sum(1 for e in self._filtered if self._find_pattern.search(e["raw"]))
        self._match_label.setStyleSheet("" if count else f"color:{MISS_RED};")
        self._match_label.setText(f"{_plural(count, 'row')} found" if count else "No matches")

    def _do_replace(self, entries):
        changes = [(e, replace_literal(self._find_pattern, self._replace_str, e["raw"]))
                   for e in entries if self._find_pattern.search(e["raw"])]
        self._apply_changes(changes, "Find & Replace", "Replaced text in")

    def _replace_selected(self):
        if self._find_pattern is None:
            self._show_result("Enter the text to find first.")
        else:
            self._do_replace(self._selected_entries())

    def _replace_all(self):
        if self._find_pattern is None:
            self._show_result("Enter the text to find first.")
            return
        entries = [e for e in self._filtered if self._find_pattern.search(e["raw"])]
        if not entries:
            self._show_result("No matches.")
        elif self._confirm_all("Replace All", entries):
            self._do_replace(entries)

    # -- Row actions --------------------------------------------------------
    def _copy_paths(self):
        entries = self._selected_entries()
        if entries:
            QtWidgets.QApplication.clipboard().setText("\n".join(e["expanded"] for e in entries))
            self._show_result(f"Copied {_plural(len(entries))}.")

    def _reveal_in_explorer(self, row):
        e = self.entry_at(row)
        if e is None or e["is_node_ref"]:
            return
        folder = os.path.dirname(e["expanded"])
        if folder and os.path.isdir(folder):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))
        else:
            self._show_result(f"Folder not found: {folder or e['expanded']}")

    def _context_menu(self, pos):
        entries = self._selected_entries()
        if not entries:
            return
        menu = QtWidgets.QMenu(self)
        menu.addAction("Copy Path", self._copy_paths)
        menu.addAction("Select Node in Houdini", self._select_nodes)
        menu.addAction("Open Containing Folder",
                       lambda: self._reveal_in_explorer(self._filtered.index(entries[0])))
        menu.addSeparator()
        menu.addAction("Relink…", self._relink_selected)
        menu.addAction("Repath Folder…", self._repath_folder)
        menu.addAction("Search Directory…", self._search_in_directory)
        menu.addSeparator()
        menu.addAction("Make Absolute", self._make_absolute)
        menu.addAction("Make Relative", self._make_relative)
        menu.exec(self.table.viewport().mapToGlobal(pos))


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
def _dialog_table(headers, rows):
    table = QtWidgets.QTableWidget(rows, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setTextElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
    return table


def _dialog_buttons(dialog):
    row = QtWidgets.QHBoxLayout()
    row.addStretch()
    cancel = QtWidgets.QPushButton("Cancel")
    cancel.clicked.connect(dialog.reject)
    apply_btn = QtWidgets.QPushButton("Apply")
    apply_btn.setDefault(True)
    apply_btn.clicked.connect(dialog.accept)
    row.addWidget(cancel)
    row.addWidget(apply_btn)
    return row, apply_btn


class RepathDialog(QtWidgets.QDialog):
    """Swap one folder for another in many paths, with a live preview."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Repath Folder")
        self.resize(820, 420)
        self._entries = entries
        self._rows = []  # [entry, new path or None, exists or None while checking]
        self._check = None
        self._known = {}  # results so far, kept while the folders are edited

        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QGridLayout()
        self.old_edit = QtWidgets.QLineEdit(common_folder([e["expanded"] for e in entries]))
        self.new_edit = QtWidgets.QLineEdit()
        self.new_edit.setPlaceholderText("Pick or type a folder. $HIP and $JOB work here.")
        browse = QtWidgets.QPushButton("Browse")
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse)
        form.addWidget(QtWidgets.QLabel("Old folder"), 0, 0)
        form.addWidget(self.old_edit, 0, 1, 1, 2)
        form.addWidget(QtWidgets.QLabel("New folder"), 1, 0)
        form.addWidget(self.new_edit, 1, 1)
        form.addWidget(browse, 1, 2)
        lay.addLayout(form)

        self.only_existing_cb = QtWidgets.QCheckBox("Only apply where the file exists")
        self.only_existing_cb.setChecked(True)
        lay.addWidget(self.only_existing_cb)

        self.table = _dialog_table(["", "Current path", "New path"], len(entries))
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(24)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 26)
        lay.addWidget(self.table, 1)
        buttons, self.apply_btn = _dialog_buttons(self)
        lay.addLayout(buttons)

        self._check_timer = QtCore.QTimer(self)
        self._check_timer.setInterval(100)
        self._check_timer.timeout.connect(self._take_checks)
        self.finished.connect(lambda *_: self._stop_check())
        # Wait for a pause in typing before the preview checks the disk.
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._update_preview)
        for edit in (self.old_edit, self.new_edit):
            edit.textChanged.connect(self._on_edited)
        self.only_existing_cb.toggled.connect(lambda *_: self._update_apply())
        self._update_preview()
        self.new_edit.setFocus()

    def _browse(self):
        # Not hou.ui.selectFile(): its window isn't a child of this modal
        # dialog, so the dialog blocks it from taking any input.
        start = next((folder for folder in (expand_keep_tokens(self.new_edit.text().strip()),
                                            expand_keep_tokens(self.old_edit.text().strip()),
                                            hou.text.expandString("$HIP"))
                      if folder and os.path.isdir(folder)), "")
        picked = QtWidgets.QFileDialog.getExistingDirectory(self, "New folder", start)
        if picked:
            self.new_edit.setText(picked.replace("\\", "/").rstrip("/"))

    def _on_edited(self, *_):
        self.apply_btn.setEnabled(False)  # until the preview catches up
        self._timer.start()

    def _update_preview(self):
        old = expand_keep_tokens(self.old_edit.text().strip())
        new = self.new_edit.text().strip()
        self._stop_check()
        self._rows = []
        self._full_paths = []
        for row, e in enumerate(self._entries):
            path = repath(e["expanded"], old, new)
            full = expand_keep_tokens(path) if path is not None else None
            if full is not None and not os.path.isabs(full):
                self._known[full] = False
            self._full_paths.append(full)
            self._rows.append([e, path, False if full is None else self._known.get(full)])

            status = QtWidgets.QTableWidgetItem()
            status.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            current = QtWidgets.QTableWidgetItem(e["expanded"])
            current.setToolTip(f"{e['key']}\n{e['expanded']}")
            if path is None:
                path_text = "Not in the old folder" if new else ""
            else:
                path_text = path
            target = QtWidgets.QTableWidgetItem(path_text)
            target.setToolTip(path_text)
            for col, item in enumerate((status, current, target)):
                self.table.setItem(row, col, item)
            self._show_status(row)
        to_check = [full for full in self._full_paths if full is not None and full not in self._known]
        if to_check:
            self._check = FileCheck(to_check)
            self._check_timer.start()
        self._update_apply()

    def _show_status(self, row):
        _, path, exists = self._rows[row]
        if path is None:
            symbol, color, tip = "", MISS_RED, ""
        elif exists is None:
            symbol, color, tip = "…", "#858585", "Checking whether the file exists"
        elif exists:
            symbol, color, tip = "●", OK_GREEN, "File found"
        else:
            symbol, color, tip = "✕", MISS_RED, "File not found"
        item = self.table.item(row, 0)
        item.setText(symbol)
        item.setForeground(QtGui.QColor(color))
        item.setToolTip(tip)

    def _take_checks(self):
        results = self._check.take()
        self._known.update(results)
        for row, full in enumerate(self._full_paths):
            if full in results:
                self._rows[row][2] = results[full]
                self._show_status(row)
        if self._check.done:
            self._stop_check()
        self._update_apply()

    def _stop_check(self):
        self._check_timer.stop()
        if self._check:
            self._check.cancel()
            self._check = None

    def _update_apply(self):
        count = len(self.changes())
        waiting = self._check is not None and self.only_existing_cb.isChecked()
        self.apply_btn.setText("Checking files…" if waiting else f"Apply to {_plural(count)}")
        self.apply_btn.setEnabled(count > 0 and not waiting)

    def changes(self):
        only_existing = self.only_existing_cb.isChecked()
        return [(e, path) for e, path, exists in self._rows
                if path is not None and (exists or not only_existing)]


class SearchResultsDialog(QtWidgets.QDialog):
    """Review search matches; choose between duplicates and untick rows to skip."""

    def __init__(self, results, search_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Search Results")
        self.resize(860, 460)
        # Matches first, so files that weren't found don't hide them.
        self._results = sorted(results, key=lambda r: not r[1])
        self._combos = {}

        lay = QtWidgets.QVBoxLayout(self)
        found = sum(1 for _, candidates in results if candidates)
        several = sum(1 for _, candidates in results if len(candidates) > 1)
        text = f"Found {found} of {_plural(len(results), 'file')} in {search_dir}."
        if several:
            text += f" {several} with more than one match: check the New path menus."
        summary = QtWidgets.QLabel(text)
        summary.setWordWrap(True)
        lay.addWidget(summary)

        self.table = _dialog_table(["Node", "Current path", "New path"], len(results))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 200)

        for row, (e, candidates) in enumerate(self._results):
            node = QtWidgets.QTableWidgetItem(e["node_path"])
            node.setToolTip(e["key"])
            if candidates:
                node.setFlags(node.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                node.setCheckState(QtCore.Qt.CheckState.Checked)
            self.table.setItem(row, 0, node)
            current = QtWidgets.QTableWidgetItem(e["expanded"])
            current.setToolTip(e["expanded"])
            self.table.setItem(row, 1, current)
            if len(candidates) > 1:
                combo = QtWidgets.QComboBox()
                for path in candidates:
                    # The shared start of the paths would push the difference out of view.
                    combo.addItem(os.path.relpath(path, search_dir).replace("\\", "/"), path)
                    combo.setItemData(combo.count() - 1, path, QtCore.Qt.ItemDataRole.ToolTipRole)
                combo.setSizeAdjustPolicy(
                    QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                self._combos[row] = combo
                self.table.setCellWidget(row, 2, combo)
            else:
                new = QtWidgets.QTableWidgetItem(candidates[0] if candidates else "Not found")
                new.setForeground(QtGui.QColor(OK_GREEN if candidates else MISS_RED))
                new.setToolTip(new.text())
                self.table.setItem(row, 2, new)
        lay.addWidget(self.table, 1)

        buttons, self.apply_btn = _dialog_buttons(self)
        lay.addLayout(buttons)
        self.table.itemChanged.connect(lambda *_: self._update_apply())
        self._update_apply()

    def _update_apply(self):
        count = len(self.changes())
        self.apply_btn.setText(f"Apply to {_plural(count)}")
        self.apply_btn.setEnabled(count > 0)

    def changes(self):
        result = []
        for row, (e, candidates) in enumerate(self._results):
            if candidates and self.table.item(row, 0).checkState() == QtCore.Qt.CheckState.Checked:
                combo = self._combos.get(row)
                result.append((e, combo.currentData() if combo else candidates[0]))
        return result


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------
def createInterface():
    return AXReferenceManagerWindow()


def launch_ax_reference_manager():
    win = getattr(hou.session, "__ax_reference_manager_win__", None)
    try:
        win.refresh()
    except (AttributeError, RuntimeError):  # never opened, or Qt deleted it
        win = AXReferenceManagerWindow(parent=hou.qt.mainWindow())
        win.setWindowFlags(QtCore.Qt.WindowType.Window)
        hou.session.__ax_reference_manager_win__ = win
    win.show()
    win.raise_()
    win.activateWindow()


if __name__ == "__main__":
    launch_ax_reference_manager()
