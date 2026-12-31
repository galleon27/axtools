"""Presets and helpers for the AX Stylization COP HDA.

`hou` is imported inside functions so the preset tables load without Houdini.
"""

# Every parm a preset controls:
#   scalar: (default, minimum, maximum)
#   rgb:    ((r, g, b), 0.0, 1.0)
# Scene/calibration parms (`seed`, `Mesh Maps`, `normal_y_flip`, `height_scale`,
# `display_helper`) are kept outside SPECS so switching presets never overwrites
# model calibration or toggles debug helper previews.
SPECS = {
    # Master & module weights (Substance Painter order)
    "stylization": (1.0, 0.0, 1.0),
    "brush_strokes": (0.75, 0.0, 1.0),
    "smoothness": (0.55, 0.0, 1.0),
    "colorize": (0.35, 0.0, 1.0),
    "gradient": (0.20, 0.0, 1.0),
    "baked_lighting": (0.35, 0.0, 1.0),
    "edges_cavities": (0.45, 0.0, 1.0),
    # Brush Strokes
    "strokes_mode": (1, 0, 6),
    "strokes_amount": (0.75, 0.0, 1.0),
    "strokes_scale": (1.5, 0.1, 10.0),
    "strokes_non_uniform": (1, 0, 1),
    "strokes_size": (2.2, 0.25, 6.0),
    "strokes_scale_rand": (0.35, 0.0, 1.0),
    "strokes_follow_surface": (0.75, 0.0, 1.0),
    "strokes_rotation": (25.0, -180.0, 180.0),
    "strokes_rot_rand": (0.25, 0.0, 1.0),
    "projection_hardness": (0.55, 0.0, 1.0),
    "normal_threshold": (0.35, 0.0, 1.0),
    # Brush Strokes Effects
    "stroke_color_custom": (0, 0, 1),
    "stroke_color_opacity": (0.50, 0.0, 1.0),
    "stroke_color": ((0.82, 0.74, 0.62), 0.0, 1.0),
    "stroke_color_var": (0.18, 0.0, 1.0),
    "stroke_val_var": (0.15, 0.0, 1.0),
    "stroke_rgh_custom": (0, 0, 1),
    "stroke_roughness": (0.45, 0.0, 1.0),
    "stroke_met_custom": (0, 0, 1),
    "stroke_metallic": (0.0, 0.0, 1.0),
    "metallic_variation": (0.15, 0.0, 1.0),
    "stroke_relief": (0.55, 0.0, 1.0),
    "stroke_relief_var": (0.45, 0.0, 1.0),
    "stroke_nrm_blend": (0, 0, 2),
    # Smoothness (per-channel Kuwahara weights + kernel controls)
    "smooth_color": (1.0, 0.0, 1.0),
    "smooth_roughness": (0.75, 0.0, 1.0),
    "smooth_metallic": (0.75, 0.0, 1.0),
    "smooth_height": (0.65, 0.0, 1.0),
    "smooth_normal": (0.70, 0.0, 1.0),
    "smooth_ao": (0.45, 0.0, 1.0),
    "smooth_radius": (4.0, 1.0, 12.0),
    "smooth_anisotropy": (0.75, 0.0, 1.0),
    "smooth_sharpness": (8.0, 1.0, 16.0),
    "smooth_preserve_detail": (0.0, 0.0, 1.0),
    # Colorize (Color Override + 3D Grunge + HSV/Value Steps)
    "colorize_color_opacity": (0.0, 0.0, 1.0),
    "colorize_color": ((0.55, 0.50, 0.45), 0.0, 1.0),
    "grunge_variation": (0, 0, 5),
    "grunge_opacity": (0.20, 0.0, 1.0),
    "grunge_color": ((0.36, 0.30, 0.26), 0.0, 1.0),
    "grunge_tiling": (2.0, 0.1, 16.0),
    "grunge_scale": (1.0, 0.1, 8.0),
    "colorize_hue": (0.0, -180.0, 180.0),
    "colorize_sat": (0.12, -1.0, 1.0),
    "colorize_contrast": (0.08, -1.0, 1.0),
    "warm_cool_shift": (0.35, -1.0, 1.0),
    "value_steps": (0, 0, 16),
    "value_softness": (0.35, 0.0, 1.0),
    # Gradient
    "grad_mode": (2, 0, 2),
    "grad_source": (0, 0, 2),
    "grad_blend_mode": (3, 0, 6),
    "grad_low_col": ((0.18, 0.22, 0.34), 0.0, 1.0),
    "grad_low_opacity": (0.80, 0.0, 1.0),
    "grad_low_blend": (1, 0, 6),
    "grad_mid_col": ((0.52, 0.50, 0.48), 0.0, 1.0),
    "grad_high_col": ((0.95, 0.90, 0.78), 0.0, 1.0),
    "grad_high_opacity": (0.80, 0.0, 1.0),
    "grad_high_blend": (5, 0, 6),
    "grad_mid_pos": (0.50, 0.05, 0.95),
    "grad_rot_h": (0.0, -180.0, 180.0),
    "grad_rot_v": (0.0, -90.0, 90.0),
    "grad_invert": (0, 0, 1),
    "grad_offset": (0.0, -1.0, 1.0),
    "grad_contrast": (0.0, 0.0, 1.0),
    # Baked Lighting
    "lighting_blend_mode": (0, 0, 2),
    "light_brush_strokes": (0.35, 0.0, 1.0),
    "light_azimuth": (45.0, -180.0, 180.0),
    "light_elevation": (52.0, -90.0, 90.0),
    "light_color": ((1.0, 0.94, 0.82), 0.0, 1.0),
    "light_intensity": (0.85, 0.0, 2.0),
    "light_wrap": (0.45, 0.0, 1.0),
    "light_contrast": (0.15, 0.0, 1.0),
    "sky_color": ((0.55, 0.72, 0.95), 0.0, 1.0),
    "ground_color": ((0.30, 0.24, 0.22), 0.0, 1.0),
    "ambient_intensity": (0.55, 0.0, 2.0),
    "ao_shadow_strength": (0.50, 0.0, 1.0),
    "shadow_color": ((0.14, 0.16, 0.28), 0.0, 1.0),
    "spec_intensity": (0.18, 0.0, 1.0),
    "spec_color": ((1.0, 0.96, 0.88), 0.0, 1.0),
    "spec_gloss": (0.45, 0.0, 1.0),
    "spec_contrast": (0.15, 0.0, 1.0),
    "color_sharpen": (0.0, 0.0, 1.0),
    "surface_sharpen": (0.0, 0.0, 1.0),
    # Edges and Cavities
    "ec_mode": (0, 0, 2),
    "edge_intensity": (0.65, 0.0, 2.0),
    "edge_contrast": (0.50, 0.0, 1.0),
    "edge_spread": (0.35, 0.0, 1.0),
    "edge_use_custom_color": (0, 0, 1),
    "edge_color": ((0.96, 0.92, 0.84), 0.0, 1.0),
    "ec_stroke_breakup": (0.35, 0.0, 1.0),
    "cavity_intensity": (0.70, 0.0, 2.0),
    "cavity_contrast": (0.45, 0.0, 1.0),
    "cavity_spread": (0.35, 0.0, 1.0),
    "cavity_ao_weight": (0.45, 0.0, 1.0),
    "cavity_use_custom_color": (0, 0, 1),
    "cavity_color": ((0.10, 0.08, 0.14), 0.0, 1.0),
    "cavity_stroke_breakup": (0.35, 0.0, 1.0),
    # PBR Channels
    "affect_roughness": (0.65, 0.0, 1.0),
    "roughness_variation": (0.25, 0.0, 1.0),
    "ec_roughness_influence": (0.20, 0.0, 1.0),
    "affect_metallic": (0.65, 0.0, 1.0),
    "affect_normal": (0.70, 0.0, 1.0),
}

DEFAULTS = {name: spec[0] for name, spec in SPECS.items()}

CUSTOM = "custom"
DEFAULT_PRESET = "painterly_oil"

PRESETS = {
    "painterly_oil": ("Painterly Oil", dict(
        smoothness=0.55, brush_strokes=0.75, colorize=0.35, gradient=0.20,
        baked_lighting=0.35, edges_cavities=0.45,
        strokes_mode=1, strokes_amount=0.80, strokes_scale=1.5, strokes_size=2.0,
        stroke_color_var=0.20, stroke_val_var=0.16, stroke_relief=0.60,
        stroke_relief_var=0.50,
        smooth_radius=4.0, smooth_sharpness=8.0,
        grunge_variation=0, grunge_opacity=0.22,
        warm_cool_shift=0.35, colorize_sat=0.12,
        light_brush_strokes=0.40, light_contrast=0.20,
        color_sharpen=0.15, surface_sharpen=0.10,
    )),
    "gouache_ghibli": ("Gouache / Ghibli", dict(
        smoothness=0.75, brush_strokes=0.60, colorize=0.55, gradient=0.35,
        baked_lighting=0.40, edges_cavities=0.30,
        strokes_mode=2, strokes_amount=0.85, strokes_scale=1.3, strokes_size=1.8,
        projection_hardness=0.45, stroke_color_var=0.14, stroke_val_var=0.12,
        stroke_relief=0.25, stroke_relief_var=0.30,
        smooth_radius=5.0, smooth_anisotropy=0.80, smooth_sharpness=10.0,
        smooth_color=1.0, smooth_ao=0.65,
        grunge_variation=1, grunge_opacity=0.25, grunge_color=(0.30, 0.36, 0.44),
        colorize_sat=0.22, warm_cool_shift=0.55,
        grad_low_col=(0.16, 0.28, 0.38), grad_high_col=(1.0, 0.94, 0.76),
        light_color=(1.0, 0.95, 0.78), sky_color=(0.52, 0.78, 0.98),
        light_brush_strokes=0.35, light_contrast=0.25,
        affect_roughness=0.55, roughness_variation=0.15, affect_normal=0.45,
    )),
    "stylized_game": ("Stylized Game (Hand-Painted)", dict(
        smoothness=0.50, brush_strokes=0.65, colorize=0.40, gradient=0.35,
        baked_lighting=0.55, edges_cavities=0.75,
        strokes_mode=0, strokes_amount=0.78, strokes_scale=1.8, strokes_size=2.4,
        projection_hardness=0.65, stroke_color_var=0.16, stroke_val_var=0.14,
        stroke_relief=0.40, stroke_relief_var=0.35,
        smooth_radius=3.5, smooth_sharpness=9.0,
        grunge_variation=0, grunge_opacity=0.28,
        colorize_sat=0.15, colorize_contrast=0.12, warm_cool_shift=0.40,
        light_intensity=0.95, ao_shadow_strength=0.60, spec_intensity=0.24,
        light_brush_strokes=0.45, light_contrast=0.30, spec_contrast=0.35,
        color_sharpen=0.20, surface_sharpen=0.25,
        edge_intensity=0.85, edge_contrast=0.58, cavity_intensity=0.85,
        cavity_ao_weight=0.55, ec_stroke_breakup=0.45, cavity_stroke_breakup=0.40,
        affect_roughness=0.75, roughness_variation=0.30, ec_roughness_influence=0.35,
    )),
    "comic_cel": ("Comic / Cel Shaded", dict(
        smoothness=0.85, brush_strokes=0.20, colorize=0.80, gradient=0.15,
        baked_lighting=0.50, edges_cavities=0.85,
        strokes_mode=0, strokes_amount=0.50, strokes_scale=2.2,
        stroke_color_var=0.05, stroke_val_var=0.05, stroke_relief=0.10,
        stroke_relief_var=0.15,
        smooth_radius=5.0, smooth_anisotropy=0.70, smooth_sharpness=14.0,
        smooth_preserve_detail=0.15, smooth_ao=0.70,
        grunge_opacity=0.0,
        colorize_sat=0.20, colorize_contrast=0.20, warm_cool_shift=0.25,
        value_steps=5, value_softness=0.15,
        light_wrap=0.15, light_intensity=1.0, ambient_intensity=0.45,
        light_brush_strokes=0.15, light_contrast=0.70, spec_contrast=0.75,
        edge_intensity=0.55, edge_contrast=0.72, edge_spread=0.20,
        cavity_intensity=0.95, cavity_contrast=0.70, cavity_spread=0.25,
        cavity_use_custom_color=1, cavity_color=(0.06, 0.05, 0.09),
        ec_stroke_breakup=0.15, cavity_stroke_breakup=0.10,
        affect_roughness=0.40, affect_normal=0.30,
    )),
    "watercolor": ("Watercolor Wash", dict(
        smoothness=0.65, brush_strokes=0.70, colorize=0.45, gradient=0.45,
        baked_lighting=0.20, edges_cavities=0.35,
        strokes_mode=3, strokes_amount=0.82, strokes_scale=1.2,
        strokes_non_uniform=0, strokes_size=1.2, strokes_scale_rand=0.55,
        strokes_rot_rand=0.65, projection_hardness=0.35,
        stroke_color_var=0.22, stroke_val_var=0.18, stroke_relief=0.15,
        stroke_relief_var=0.25,
        smooth_radius=5.5, smooth_anisotropy=0.45, smooth_sharpness=4.0,
        grunge_variation=4, grunge_opacity=0.35, grunge_color=(0.28, 0.34, 0.48),
        colorize_sat=0.18, warm_cool_shift=0.30,
        grad_source=0, grad_blend_mode=3,
        grad_low_col=(0.24, 0.30, 0.48), grad_high_col=(0.98, 0.94, 0.86),
        edge_intensity=0.35, cavity_intensity=0.60, cavity_spread=0.50,
        ec_stroke_breakup=0.55, cavity_stroke_breakup=0.55,
        affect_roughness=0.50, roughness_variation=0.20, affect_normal=0.35,
    )),
    "dry_brush_sketch": ("Dry Brush / Illustrated", dict(
        smoothness=0.35, brush_strokes=0.85, colorize=0.45, gradient=0.25,
        baked_lighting=0.30, edges_cavities=0.70,
        strokes_mode=4, strokes_amount=0.88, strokes_scale=2.0, strokes_size=3.2,
        strokes_follow_surface=0.90, strokes_rot_rand=0.15,
        projection_hardness=0.75, stroke_color_var=0.12, stroke_val_var=0.22,
        stroke_relief=0.45, stroke_relief_var=0.60,
        smooth_radius=3.0, smooth_sharpness=7.0, smooth_preserve_detail=0.40,
        grunge_variation=5, grunge_opacity=0.35, grunge_color=(0.18, 0.16, 0.15),
        colorize_sat=-0.15, colorize_contrast=0.18, warm_cool_shift=0.20,
        light_brush_strokes=0.55, color_sharpen=0.25, surface_sharpen=0.30,
        edge_intensity=0.70, cavity_intensity=0.85,
        ec_stroke_breakup=0.65, cavity_stroke_breakup=0.60,
        affect_roughness=0.70, roughness_variation=0.35, affect_normal=0.65,
    )),
    "sculpted_clay": ("Sculpted Clay / Soft", dict(
        smoothness=0.80, brush_strokes=0.15, colorize=0.25, gradient=0.30,
        baked_lighting=0.60, edges_cavities=0.45,
        strokes_mode=2, strokes_amount=0.55, strokes_scale=1.6,
        stroke_color_var=0.06, stroke_val_var=0.06, stroke_relief=0.12,
        stroke_relief_var=0.20,
        smooth_radius=6.0, smooth_anisotropy=0.50, smooth_sharpness=6.0,
        smooth_preserve_detail=0.20, smooth_ao=0.75,
        grunge_variation=0, grunge_opacity=0.10,
        colorize_sat=0.08, warm_cool_shift=0.25,
        light_wrap=0.65, light_intensity=0.80, ambient_intensity=0.70,
        ao_shadow_strength=0.60, spec_intensity=0.12, light_brush_strokes=0.15,
        edge_intensity=0.45, edge_spread=0.65, cavity_intensity=0.55,
        cavity_spread=0.65, cavity_ao_weight=0.60,
        ec_stroke_breakup=0.10, cavity_stroke_breakup=0.10,
        affect_roughness=0.50, roughness_variation=0.10, affect_normal=0.55,
    )),
    "impasto_knife": ("Impasto Palette Knife", dict(
        smoothness=0.45, brush_strokes=0.90, colorize=0.40, gradient=0.20,
        baked_lighting=0.45, edges_cavities=0.40,
        strokes_mode=5, strokes_amount=0.86, strokes_scale=0.95, strokes_size=2.4,
        strokes_scale_rand=0.45, strokes_rot_rand=0.30,
        projection_hardness=0.85, stroke_color_var=0.32, stroke_val_var=0.24,
        stroke_relief=0.85, stroke_relief_var=0.75,
        smooth_radius=3.5, smooth_anisotropy=0.85, smooth_sharpness=11.0,
        smooth_normal=0.35, smooth_height=0.35,
        grunge_variation=3, grunge_opacity=0.25,
        colorize_sat=0.18, colorize_contrast=0.14, warm_cool_shift=0.45,
        light_intensity=0.95, spec_intensity=0.28, spec_gloss=0.60,
        light_brush_strokes=0.60, light_contrast=0.25,
        color_sharpen=0.20, surface_sharpen=0.20,
        edge_intensity=0.55, cavity_intensity=0.55,
        ec_stroke_breakup=0.50, cavity_stroke_breakup=0.45,
        affect_roughness=0.80, roughness_variation=0.40, affect_normal=0.90,
    )),
}

POSITION_INPUT = 6      # `position` input port on AX_stylization
MESH_INPUT = 9          # `mesh` geometry input port on AX_stylization
METALNESS_INPUT = 10    # `metalness` input port on AX_stylization
STAMP_INPUT = 11        # `stamp` custom brush alpha input port on AX_stylization
BAKE_POSITION_SLOT = 3  # `position` slot on unpack_bake (curv, occ, wnrm, pos)


def _get_parm(node, name):
    """Return parm or parmTuple for `name`, or None if missing."""
    parm = node.parm(name)
    if parm is not None:
        return parm
    return node.parmTuple(name)


def _set_parm(node, name, value):
    """Safely set a scalar parm or RGB parmTuple, ignoring missing parms."""
    if isinstance(value, (tuple, list)):
        pt = node.parmTuple(name)
        if pt is not None:
            pt.set(value)
    else:
        parm = node.parm(name)
        if parm is not None:
            parm.set(value)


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
    with hou.undos.group("AX Stylization: apply preset"):
        for name, value in values.items():
            _set_parm(node, name, value)


def _read_position(node):
    """Position source as an (n, 3) float array, or None if unavailable."""
    import hou
    import numpy

    wired = {c.inputIndex() for c in node.inputConnections()}
    layer = None
    if POSITION_INPUT in wired:
        layer = node.node("inputs").layer(POSITION_INPUT)
    elif MESH_INPUT in wired:
        mp = node.node("mesh_position")
        layer = mp.layer(0) if mp is not None else None
    else:
        unpack = node.node("unpack_bake")
        layer = unpack.layer(BAKE_POSITION_SLOT) if unpack is not None else None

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
    """Set height_min, height_max, obj_size and obj_center from the position map or mesh."""
    import hou
    import numpy

    points = _read_position(node)
    if points is None:
        raise hou.NodeError(
            "Wire a float position map, bake cable, or mesh geometry first."
        )
    points = points[numpy.any(points != 0, axis=1) & numpy.isfinite(points).all(axis=1)]
    if not len(points):
        raise hou.NodeError("The position map is empty.")
    low = points.min(axis=0)
    high = points.max(axis=0)
    up_axis = node.parm("up_axis")
    axis = 2 if up_axis is not None and up_axis.eval() == 1 else 1
    with hou.undos.group("AX Stylization: fit to position map"):
        for name, value in (
            ("height_min", low[axis]),
            ("height_max", high[axis]),
            ("obj_size", (high - low).max()),
        ):
            _set_parm(node, name, float(value))
        _set_parm(node, "obj_center", tuple(float(v) for v in (low + high) * 0.5))
