"""Presets and helpers for the AX Smart Mask COP HDA.

`hou` is imported inside functions so the preset tables load without Houdini.
"""

# Every parm a preset controls: (default, minimum, maximum).
SPECS = {
    # Sources
    "w_edge": (0.0, 0.0, 1.0),
    "w_cavity": (0.0, 0.0, 1.0),
    "w_occ": (0.0, 0.0, 1.0),
    "w_top": (0.0, 0.0, 1.0),
    "w_bottom": (0.0, 0.0, 1.0),
    "w_thin": (0.0, 0.0, 1.0),
    "w_fill": (0.0, 0.0, 1.0),
    "edge_range": (0.5, 0.01, 1.0),
    "cavity_range": (0.5, 0.01, 1.0),
    "occ_range": (0.5, 0.01, 1.0),
    "gate_up": (0.0, 0.0, 1.0),
    "gate_side": (0.0, 0.0, 1.0),
    "edge_protect": (0.0, 0.0, 1.0),
    # Breakup
    "breakup": (0.0, 0.0, 1.0),
    "breakup_scale": (1.0, 0.05, 10.0),
    "chips": (0.0, 0.0, 1.0),
    "chips_scale": (1.0, 0.05, 10.0),
    "speckle": (0.0, 0.0, 1.0),
    "speckle_scale": (1.0, 0.05, 10.0),
    "streaks": (0.0, 0.0, 1.0),
    "streak_scale": (1.0, 0.05, 10.0),
    "streak_length": (8.0, 1.0, 32.0),
    "scratches": (0.0, 0.0, 1.0),
    "scratch_scale": (1.0, 0.05, 10.0),
    # Output
    "level": (0.5, 0.0, 1.0),
    "softness": (0.4, 0.0, 1.0),
    "opacity": (1.0, 0.0, 1.0),
    "invert": (0, 0, 1),
}

DEFAULTS = {name: spec[0] for name, spec in SPECS.items()}

CUSTOM = "custom"
DEFAULT_PRESET = "edge_wear_light"

PRESETS = {
    "edge_wear_light": ("Edge Wear Light", dict(
        w_edge=1, edge_range=0.5, breakup=0.35, level=0.6, softness=0.2)),
    "edge_wear_heavy": ("Edge Wear Heavy", dict(
        w_edge=1, edge_range=0.2, breakup=0.5, chips=0.3, level=0.35, softness=0.2)),
    "edges_scratched": ("Scratched Edges", dict(
        w_edge=1, edge_range=0.3, scratches=0.8, breakup=0.2, level=0.3, softness=0.2)),
    "edges_rust": ("Edge Rust", dict(
        w_edge=1, edge_range=0.25, breakup=0.7, speckle=0.4, level=0.3)),
    "edges_dusty": ("Dusty Edges", dict(
        w_edge=1, edge_range=0.3, speckle=0.6, level=0.25, softness=0.5)),
    "edges_soft": ("Soft Edge Highlight", dict(
        w_edge=1, edge_range=0.6, level=0.4, softness=0.8)),
    "paint_chipped": ("Chipped Paint", dict(
        w_edge=1, w_fill=0.3, chips=0.8, breakup=0.4, level=0.35, softness=0.05)),
    "paint_peeling": ("Peeling Paint", dict(
        w_fill=0.6, w_edge=0.6, w_thin=0.3, breakup=0.8, breakup_scale=2,
        level=0.4, softness=0.04)),
    "cavity_dirt": ("Cavity Dirt", dict(
        w_cavity=1, w_occ=0.5, breakup=0.4, level=0.35)),
    "cavity_rust": ("Cavity Rust", dict(
        w_cavity=1, w_occ=0.4, breakup=0.6, speckle=0.5, level=0.3, softness=0.25)),
    "cavity_dust": ("Cavity Dust", dict(
        w_cavity=0.8, w_occ=0.8, gate_up=0.6, speckle=0.3, level=0.3, softness=0.6)),
    "occlusion_dirt": ("Occlusion Dirt", dict(
        w_occ=1, breakup=0.3, level=0.35, softness=0.5)),
    "grime_heavy": ("Heavy Grime", dict(
        w_occ=1, w_cavity=0.8, w_fill=0.3, breakup=0.6, speckle=0.3, level=0.3)),
    "dust_top": ("Top Dust", dict(
        w_top=1, breakup=0.3, speckle=0.3, level=0.35, softness=0.6)),
    "snow_top": ("Snow", dict(
        w_top=1, w_cavity=0.3, breakup=0.25, level=0.5, softness=0.08)),
    "moss": ("Moss", dict(
        w_top=0.8, w_cavity=0.6, w_occ=0.5, breakup=0.7, chips=0.3,
        level=0.4, softness=0.15)),
    "ground_dirt": ("Ground Dirt", dict(
        w_bottom=1, w_occ=0.3, breakup=0.5, level=0.35)),
    "mud_splash": ("Mud Splashes", dict(
        w_bottom=1, speckle=0.7, speckle_scale=0.5, breakup=0.4,
        level=0.25, softness=0.1)),
    "sun_fade": ("Sun Fade", dict(
        w_top=1, breakup=0.2, breakup_scale=0.5, level=0.4, softness=0.9)),
    "leaks": ("Leaks and Drips", dict(
        w_fill=0.5, w_cavity=0.6, streaks=0.9, gate_side=0.8, level=0.25)),
    "rust_patches": ("Rust Patches", dict(
        w_fill=0.7, w_occ=0.5, breakup=0.8, breakup_scale=1.5, speckle=0.3,
        level=0.35, softness=0.1)),
    "scratches_fine": ("Fine Scratches", dict(
        w_fill=1, scratches=1, scratch_scale=2, level=0.5, softness=0.2)),
    "scratches_heavy": ("Heavy Scratches", dict(
        w_fill=1, scratches=1, scratch_scale=0.7, breakup=0.3,
        level=0.35, softness=0.15)),
    "grunge": ("General Grunge", dict(
        w_fill=1, breakup=0.7, speckle=0.3, level=0.4, softness=0.5)),
}

POSITION_INPUT = 3  # also the position layer's slot in the cable unpack


def preset_menu(node):
    """Flat token/label list for the Operation menu."""
    items = [CUSTOM, "Custom"]
    for token, (label, _) in PRESETS.items():
        items += [token, label]
    return items


def apply_preset(node):
    """Write the selected preset into the node's parms. Custom changes nothing."""
    import hou

    operation = node.parm("operation")
    if operation is None:
        return
    preset = PRESETS.get(operation.evalAsString())
    if preset is None:
        return
    values = dict(DEFAULTS, **preset[1])
    with hou.undos.group("AX Smart Mask: apply preset"):
        for name, value in values.items():
            parm = node.parm(name)
            if parm is not None:
                parm.set(value)


def _read_position(node):
    """Position input as an (n, 3) float array, or None if nothing is wired."""
    import hou
    import numpy

    # The position input if wired, otherwise the layer in the bake cable.
    if any(c.inputIndex() == POSITION_INPUT for c in node.inputConnections()):
        layer = node.node("inputs").layer(POSITION_INPUT)
    else:
        unpack = node.node("unpack_bake")
        layer = unpack.layer(POSITION_INPUT) if unpack is not None else None
    if layer is None or layer.channelCount() < 3:
        return None
    dtypes = {
        hou.imageLayerStorageType.Float16: numpy.float16,
        hou.imageLayerStorageType.Float32: numpy.float32,
    }
    dtype = dtypes.get(layer.storageType())
    if dtype is None:
        return None
    data = numpy.frombuffer(layer.allBufferElements(), dtype=dtype)
    return data.reshape(-1, layer.channelCount())[:, :3]


def fit_position(node):
    """Set height_min, height_max and obj_size from the position map."""
    import hou
    import numpy

    points = _read_position(node)
    if points is None:
        raise hou.NodeError("Wire a float position map into the position input first.")
    points = points[numpy.any(points != 0, axis=1) & numpy.isfinite(points).all(axis=1)]
    if not len(points):
        raise hou.NodeError("The position map is empty.")
    low = points.min(axis=0)
    high = points.max(axis=0)
    up_axis = node.parm("up_axis")
    axis = 2 if up_axis is not None and up_axis.eval() == 1 else 1
    with hou.undos.group("AX Smart Mask: fit to position map"):
        for name, value in (
            ("height_min", low[axis]),
            ("height_max", high[axis]),
            ("obj_size", (high - low).max()),
        ):
            parm = node.parm(name)
            if parm is not None:
                parm.set(float(value))
