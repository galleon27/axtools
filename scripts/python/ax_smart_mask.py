"""Effects and helpers for the AX Smart Mask COP HDA.

`hou` is imported inside functions so the tables load without Houdini.
"""

# Every slider an effect can use: (label, default, minimum, maximum).
SPECS = {
    # Shared by all effects
    "level": ("Level", 0.5, 0.0, 1.0),
    "contrast": ("Contrast", 0.5, 0.0, 1.0),
    "scale": ("Scale", 1.0, 0.05, 10.0),
    # Own sliders
    "length": ("Length", 0.3, 0.0, 1.0),
    "variation": ("Variation", 0.5, 0.0, 1.0),
    "drip_width": ("Drip Width", 1.0, 0.1, 5.0),
    "drips": ("Drips", 1.0, 0.0, 1.0),
    "wobble": ("Wobble", 0.2, 0.0, 1.0),
    "edge_width": ("Edge Width", 0.3, 0.0, 1.0),
    "edge_amount": ("Edge Amount", 0.5, 0.0, 1.0),
    "flake_size": ("Flake Size", 1.0, 0.1, 5.0),
    "cracks": ("Cracks", 0.5, 0.0, 1.0),
    "bubbles": ("Bubbles", 0.5, 0.0, 1.0),
    "chip_size": ("Chip Size", 1.0, 0.1, 5.0),
    "scratches": ("Scratches", 0.5, 0.0, 1.0),
    "density": ("Density", 0.5, 0.0, 1.0),
    "stroke_length": ("Stroke Length", 0.7, 0.05, 1.0),
    "stroke_width": ("Stroke Width", 1.0, 0.1, 5.0),
    "cavity_amount": ("Cavities", 0.7, 0.0, 1.0),
    "edge_protect": ("Protect Edges", 0.8, 0.0, 1.0),
    "up_amount": ("Facing Up", 1.0, 0.0, 1.0),
    "occlusion": ("Occlusion", 0.5, 0.0, 1.0),
    "height": ("Height", 0.35, 0.0, 1.0),
    "splashes": ("Splashes", 0.4, 0.0, 1.0),
    "clump_size": ("Clump Size", 1.0, 0.1, 5.0),
    "speckle": ("Speckle", 0.3, 0.0, 1.0),
}
SHARED = ("level", "contrast", "scale")
DEFAULTS = {name: spec[1] for name, spec in SPECS.items()}

DEFAULT_PRESET = "leaks"

# token: (label, own sliders in display order, values that differ from DEFAULTS).
# The order is the kernel's effect index: only append.
PRESETS = {
    "leaks": ("Leaks",
              ("length", "variation", "drip_width", "wobble", "edge_width", "occlusion"), dict(
        level=0.48, contrast=0.35, length=0.55, variation=0.75, wobble=0.25,
        edge_width=0.35, occlusion=0.7)),
    "dripping_rust": ("Dripping Rust",
                      ("length", "variation", "drip_width", "drips", "wobble",
                       "edge_width", "occlusion", "up_amount"), dict(
        level=0.46, contrast=0.66, length=0.52, variation=0.68, drip_width=0.8,
        drips=0.88, wobble=0.32, edge_width=0.45, occlusion=0.85, up_amount=0.6)),
    "paint_peeling": ("Peeling Paint",
                      ("flake_size", "edge_amount", "edge_width", "cracks", "bubbles"), dict(
        level=0.38, contrast=0.92, edge_amount=0.75, edge_width=0.4,
        cracks=0.75, bubbles=0.45)),
    "paint_wear": ("Paint Wear", ("edge_width", "variation", "occlusion", "flake_size"), dict(
        level=0.5, contrast=0.85, edge_width=0.4, variation=0.7, occlusion=0.75)),
    "metal_edge_wear": ("Metal Edge Wear",
                        ("edge_width", "variation", "scratches", "occlusion"), dict(
        level=0.48, contrast=0.68, edge_width=0.4, variation=0.65,
        scratches=0.6, occlusion=0.8)),
    "edge_damage": ("Edge Damage", ("edge_width", "variation", "chip_size"), dict(
        level=0.62, contrast=0.9, edge_width=0.55, variation=0.9, chip_size=1.1)),
    "scratches": ("Scratches",
                  ("density", "stroke_length", "stroke_width", "edge_amount"), dict(
        level=0.62, contrast=0.6, density=0.72, stroke_length=0.82,
        stroke_width=1.15, edge_amount=0.0)),
    "dirt": ("Dirt", ("cavity_amount", "variation", "edge_protect", "up_amount"), dict(
        level=0.55, contrast=0.4, cavity_amount=0.75, variation=0.7,
        edge_protect=0.75, up_amount=0.3)),
    "dust": ("Dust", ("up_amount", "occlusion", "variation"), dict(
        level=0.48, contrast=0.25, up_amount=0.9, occlusion=0.6, variation=0.55)),
    "ground_dirt": ("Ground Dirt", ("height", "variation", "splashes", "occlusion"), dict(
        level=0.52, contrast=0.5, height=0.35, variation=0.8,
        splashes=0.55, occlusion=0.65)),
    "moss": ("Moss", ("up_amount", "occlusion", "clump_size"), dict(
        level=0.48, contrast=0.78, up_amount=0.85, occlusion=0.7, clump_size=1.0)),
    "grunge": ("Grunge", ("variation", "speckle"), dict(
        level=0.5, contrast=0.45, variation=0.8, speckle=0.35)),
    "cavity_rust": ("Cavity Rust", ("cavity_amount", "occlusion", "up_amount", "variation"), dict(
        level=0.56, contrast=0.62, cavity_amount=0.85, occlusion=0.88,
        up_amount=0.5, variation=0.65)),
    "edges_strong": ("Edges Strong", ("edge_width", "variation", "occlusion"), dict(
        level=0.54, contrast=0.82, edge_width=0.48, variation=0.55, occlusion=0.85)),
    "oil_leaks": ("Oil Leaks",
                  ("length", "variation", "drip_width", "wobble", "edge_width", "occlusion"), dict(
        level=0.44, contrast=0.55, length=0.65, variation=0.8, drip_width=0.65,
        wobble=0.18, edge_width=0.25, occlusion=0.9)),
    "dust_occlusion": ("Dust Occlusion",
                       ("occlusion", "up_amount", "edge_protect", "variation"), dict(
        level=0.52, contrast=0.32, occlusion=0.9, up_amount=0.5,
        edge_protect=0.85, variation=0.55)),
    "edge_rust": ("Edge Rust", ("edge_width", "variation", "occlusion"), dict(
        level=0.52, contrast=0.65, edge_width=0.55, variation=0.7, occlusion=0.4)),
    "snow_accumulation": ("Snow / Sand",
                          ("up_amount", "occlusion", "variation", "clump_size"), dict(
        level=0.5, contrast=0.72, up_amount=0.95, occlusion=0.55,
        variation=0.5, clump_size=1.35)),
}

POSITION_INPUT = 3
BAKE_INPUT = 6
MESH_INPUT = 7


def visible_sliders(token):
    """Shared and own sliders of an effect, in display order."""
    return SHARED + PRESETS[token][1]


def apply_preset(node):
    """Set every effect slider to the selected effect's values. Seed is kept."""
    import hou

    operation = node.parm("operation")
    preset = PRESETS.get(operation.evalAsString()) if operation is not None else None
    if preset is None:
        return
    values = dict(DEFAULTS, **preset[2])
    with hou.undos.group("AX Smart Mask: apply preset"):
        for name, value in values.items():
            parm = node.parm(name)
            if parm is not None:
                parm.set(value)


def _read_position(node):
    """Position input as an (n, 3) float array, or None if nothing is wired."""
    import hou
    import numpy

    # Same priority as the kernel: separate wire, mesh, bake cable.
    wired = {c.inputIndex() for c in node.inputConnections()}
    if POSITION_INPUT in wired:
        source, output = node.node("inputs"), POSITION_INPUT
    elif MESH_INPUT in wired:
        source, output = node.node("mesh_position"), 0
    else:
        source, output = node.node("unpack_bake"), POSITION_INPUT
    layer = source.layer(output) if source is not None else None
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
        raise hou.NodeError("Wire a mesh, a position map or a bake cable first.")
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


def input_changed(kwargs):
    """Refit when a wire that can carry the position is connected."""
    import hou

    node = kwargs["node"]
    index = kwargs.get("input_index")
    if index not in (POSITION_INPUT, BAKE_INPUT, MESH_INPUT) or index not in {
            c.inputIndex() for c in node.inputConnections()}:
        return
    try:
        fit_position(node)
    except hou.Error:
        pass  # nothing to fit yet: the button reports why
