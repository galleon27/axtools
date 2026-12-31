"""Presets and helpers for the AX Stylization COP HDA.

`hou` is imported inside functions so the preset tables load without Houdini.
"""

# Every parm a preset controls:
#   scalar: (default, minimum, maximum)
#   vector: ((v0, v1, ...), minimum, maximum)
# Scene/calibration parms (`brush_source`, `seed`, `Mesh Maps`, `normal_y_flip`,
# `height_scale`, `display_helper`) are kept outside SPECS so switching presets
# never overwrites model calibration, brush source, or debug helper previews.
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
    "strokes_mode": (0, 0, 2),                 # 0=multiple, 1=single, 2=custom
    "multiple_strokes_select": (4, 0, 7),      # 0..7: waves..knife (4=strokes)
    "single_stroke_select": (7, 0, 24),        # 0..24: stain..straight_waves (7=oil)
    "brush_hardness": (0.5, 0.0, 1.0),
    "brush_bristle_detail": (0.65, 0.0, 1.0),
    "brush_roughness_edge": (0.5, 0.0, 1.0),
    "brush_padding": (0.08, 0.0, 0.35),
    "brush_flip_x": (0, 0, 1),
    "brush_flip_y": (0, 0, 1),
    "strokes_amount": (0.75, 0.0, 1.0),
    "strokes_scale": (1.5, 0.1, 10.0),
    "strokes_non_uniform": (1, 0, 1),
    "strokes_size": ((1.5, 0.7), 0.1, 4.0),    # 2D non-uniform (X, Y)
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
    "stroke_color_rand": (0.0, 0.0, 1.0),
    "stroke_color_var": (0.18, 0.0, 1.0),
    "stroke_val_var": (0.15, 0.0, 1.0),
    "stroke_rgh_custom": (0, 0, 1),
    "stroke_roughness": (0.45, 0.0, 1.0),
    "roughness_variation": (0.25, 0.0, 1.0),
    "stroke_met_custom": (0, 0, 1),
    "stroke_metallic": (0.0, 0.0, 1.0),
    "metallic_variation": (0.15, 0.0, 1.0),
    "stroke_nrm_custom": (0, 0, 1),
    "stroke_relief": (0.55, 0.0, 1.0),
    "impasto_strength": (0.0, 0.0, 1.0),
    "stroke_relief_var": (0.45, 0.0, 1.0),
    "stroke_nrm_blend": (2, 0, 4),             # 0=rnm, 1=weighted, 2=alpha_blend, 3=combine, 4=replace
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
    # Colorize (Color Override + Grunge Variation + HSV/Value Steps)
    "colorize_color_opacity": (0.0, 0.0, 1.0),
    "colorize_color": ((0.55, 0.50, 0.45), 0.0, 1.0),
    "grunge_variation": (14, 0, 28),           # 0=none, 1..25=SP brushes (14=cloudy), 26..28=3D proc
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
    "lighting_blend_mode": (0, 0, 3),          # 0=lit, 1=overlay, 2=softlight, 3=substance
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
    # Edges and Cavities (+ Color/Surface Sharpen, Substance order)
    "color_sharpen": (0.0, 0.0, 1.0),
    "surface_sharpen": (0.0, 0.0, 1.0),
    "ec_mode": (3, 0, 3),                      # 0=none, 1=cavities, 2=edges, 3=both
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
    "ec_roughness_influence": (0.20, 0.0, 1.0),
    "affect_metallic": (0.65, 0.0, 1.0),
    "affect_normal": (0.70, 0.0, 1.0),
}

DEFAULTS = {name: spec[0] for name, spec in SPECS.items()}

CUSTOM = "custom"
DEFAULT_PRESET = "painterly_oil"

PRESETS = {
    # --- Curated Houdini Presets ---
    "painterly_oil": ("Painterly Oil", dict(
        smoothness=0.55, brush_strokes=0.75, colorize=0.35, gradient=0.20,
        baked_lighting=0.35, edges_cavities=0.45,
        strokes_mode=0, multiple_strokes_select=4, strokes_amount=0.80,
        strokes_scale=1.5, strokes_size=(1.45, 0.72),
        stroke_color_var=0.20, stroke_val_var=0.16, stroke_relief=0.60,
        impasto_strength=0.20, stroke_nrm_custom=1, stroke_relief_var=0.50,
        stroke_nrm_blend=0,
        smooth_radius=4.0, smooth_sharpness=8.0,
        grunge_variation=14, grunge_opacity=0.22,
        warm_cool_shift=0.35, colorize_sat=0.12,
        light_brush_strokes=0.40, light_contrast=0.20,
        color_sharpen=0.15, surface_sharpen=0.10,
    )),
    "gouache_ghibli": ("Gouache / Ghibli", dict(
        smoothness=0.75, brush_strokes=0.60, colorize=0.55, gradient=0.35,
        baked_lighting=0.40, edges_cavities=0.30,
        strokes_mode=0, multiple_strokes_select=2, strokes_amount=0.85,
        strokes_scale=1.3, strokes_size=(1.35, 0.85),
        projection_hardness=0.45, stroke_color_var=0.14, stroke_val_var=0.12,
        stroke_relief=0.25, stroke_nrm_custom=1, stroke_relief_var=0.30,
        smooth_radius=5.0, smooth_anisotropy=0.80, smooth_sharpness=10.0,
        smooth_color=1.0, smooth_ao=0.65,
        grunge_variation=12, grunge_opacity=0.25, grunge_color=(0.30, 0.36, 0.44),
        colorize_sat=0.22, warm_cool_shift=0.55,
        grad_low_col=(0.16, 0.28, 0.38), grad_high_col=(1.0, 0.94, 0.76),
        light_color=(1.0, 0.95, 0.78), sky_color=(0.52, 0.78, 0.98),
        light_brush_strokes=0.35, light_contrast=0.25,
        affect_roughness=0.55, roughness_variation=0.15, affect_normal=0.45,
    )),
    "stylized_game": ("Stylized Game (Hand-Painted)", dict(
        smoothness=0.50, brush_strokes=0.65, colorize=0.40, gradient=0.35,
        baked_lighting=0.55, edges_cavities=0.75,
        strokes_mode=0, multiple_strokes_select=4, strokes_amount=0.78,
        strokes_scale=1.8, strokes_size=(1.60, 0.68),
        projection_hardness=0.65, stroke_color_var=0.16, stroke_val_var=0.14,
        stroke_relief=0.40, stroke_nrm_custom=1, stroke_relief_var=0.35,
        smooth_radius=3.5, smooth_sharpness=9.0,
        grunge_variation=14, grunge_opacity=0.28,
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
        strokes_mode=0, multiple_strokes_select=3, strokes_amount=0.50,
        strokes_scale=2.2, strokes_size=(1.4, 0.7),
        stroke_color_var=0.05, stroke_val_var=0.05, stroke_relief=0.10,
        stroke_relief_var=0.15,
        smooth_radius=5.0, smooth_anisotropy=0.70, smooth_sharpness=14.0,
        smooth_preserve_detail=0.15, smooth_ao=0.70,
        grunge_variation=0, grunge_opacity=0.0,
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
        strokes_mode=1, single_stroke_select=0, strokes_amount=0.82,
        strokes_scale=1.2, strokes_non_uniform=0, strokes_size=(1.1, 1.0),
        strokes_scale_rand=0.55, strokes_rot_rand=0.65, projection_hardness=0.35,
        stroke_color_var=0.22, stroke_val_var=0.18, stroke_relief=0.15,
        stroke_relief_var=0.25,
        smooth_radius=5.5, smooth_anisotropy=0.45, smooth_sharpness=4.0,
        grunge_variation=27, grunge_opacity=0.35, grunge_color=(0.28, 0.34, 0.48),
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
        strokes_mode=0, multiple_strokes_select=3, strokes_amount=0.88,
        strokes_scale=2.0, strokes_size=(1.9, 0.55),
        strokes_follow_surface=0.90, strokes_rot_rand=0.15,
        projection_hardness=0.75, stroke_color_var=0.12, stroke_val_var=0.22,
        stroke_relief=0.45, stroke_nrm_custom=1, stroke_relief_var=0.60,
        smooth_radius=3.0, smooth_sharpness=7.0, smooth_preserve_detail=0.40,
        grunge_variation=28, grunge_opacity=0.35, grunge_color=(0.18, 0.16, 0.15),
        colorize_sat=-0.15, colorize_contrast=0.18, warm_cool_shift=0.20,
        light_brush_strokes=0.55, color_sharpen=0.25, surface_sharpen=0.30,
        edge_intensity=0.70, cavity_intensity=0.85,
        ec_stroke_breakup=0.65, cavity_stroke_breakup=0.60,
        affect_roughness=0.70, roughness_variation=0.35, affect_normal=0.65,
    )),
    "sculpted_clay": ("Sculpted Clay / Soft", dict(
        smoothness=0.80, brush_strokes=0.15, colorize=0.25, gradient=0.30,
        baked_lighting=0.60, edges_cavities=0.45,
        strokes_mode=0, multiple_strokes_select=2, strokes_amount=0.55,
        strokes_scale=1.6, strokes_size=(1.2, 0.9),
        stroke_color_var=0.06, stroke_val_var=0.06, stroke_relief=0.12,
        stroke_relief_var=0.20,
        smooth_radius=6.0, smooth_anisotropy=0.50, smooth_sharpness=6.0,
        smooth_preserve_detail=0.20, smooth_ao=0.75,
        grunge_variation=12, grunge_opacity=0.10,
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
        strokes_mode=0, multiple_strokes_select=7, strokes_amount=0.86,
        strokes_scale=0.95, strokes_size=(1.7, 0.68),
        strokes_scale_rand=0.45, strokes_rot_rand=0.30,
        projection_hardness=0.85, stroke_color_var=0.32, stroke_val_var=0.24,
        stroke_relief=0.85, impasto_strength=0.40, stroke_nrm_custom=1,
        stroke_relief_var=0.75, stroke_nrm_blend=0,
        smooth_radius=3.5, smooth_anisotropy=0.85, smooth_sharpness=11.0,
        smooth_normal=0.35, smooth_height=0.35,
        grunge_variation=26, grunge_opacity=0.25,
        colorize_sat=0.18, colorize_contrast=0.14, warm_cool_shift=0.45,
        light_intensity=0.95, spec_intensity=0.28, spec_gloss=0.60,
        light_brush_strokes=0.60, light_contrast=0.25,
        color_sharpen=0.20, surface_sharpen=0.20,
        edge_intensity=0.55, cavity_intensity=0.55,
        ec_stroke_breakup=0.50, cavity_stroke_breakup=0.45,
        affect_roughness=0.80, roughness_variation=0.40, affect_normal=0.90,
    )),
}

_SP_BASE = {
    'stylization': 1.0,
    'brush_strokes': 1.0,
    'smoothness': 1.0,
    'colorize': 0.0,
    'gradient': 0.0,
    'baked_lighting': 0.0,
    'edges_cavities': 1.0,
    'strokes_mode': 0,
    'multiple_strokes_select': 6,
    'single_stroke_select': 0,
    'strokes_amount': 0.85,
    'strokes_scale': 0.75,
    'strokes_non_uniform': 0,
    'strokes_size': (1.35, 0.65),
    'strokes_scale_rand': 0.5,
    'strokes_follow_surface': 1.0,
    'strokes_rotation': 0.0,
    'strokes_rot_rand': 0.5,
    'projection_hardness': 0.5,
    'normal_threshold': 0.9,
    'stroke_color_custom': 0,
    'stroke_color_opacity': 1.0,
    'stroke_color': (0.5, 0.5, 0.5),
    'stroke_color_rand': 0.0,
    'stroke_color_var': 0.5,
    'stroke_val_var': 0.0,
    'stroke_rgh_custom': 0,
    'stroke_roughness': 0.75,
    'roughness_variation': 0.5,
    'stroke_met_custom': 0,
    'stroke_metallic': 1.0,
    'metallic_variation': 0.0,
    'stroke_nrm_custom': 0,
    'stroke_relief': 1.0,
    'impasto_strength': 0.0,
    'stroke_relief_var': 0.25,
    'stroke_nrm_blend': 2,
    'smooth_color': 0.5,
    'smooth_roughness': 0.5,
    'smooth_metallic': 0.5,
    'smooth_height': 0.5,
    'smooth_normal': 0.5,
    'smooth_ao': 0.5,
    'smooth_radius': 6.0,
    'smooth_anisotropy': 0.75,
    'smooth_sharpness': 10.0,
    'colorize_color_opacity': 1.0,
    'colorize_color': (0.5, 0.5, 0.5),
    'grunge_variation': 0,
    'grunge_opacity': 0.5,
    'grunge_color': (0.25, 0.25, 0.25),
    'grunge_tiling': 8.0,
    'grunge_scale': 0.75,
    'colorize_hue': 0.0,
    'colorize_sat': 0.0,
    'colorize_contrast': 0.0,
    'warm_cool_shift': 0.0,
    'value_steps': 0,
    'grad_mode': 0,
    'grad_low_col': (0.666, 0.666, 0.666),
    'grad_low_opacity': 1.0,
    'grad_low_blend': 0,
    'grad_high_col': (0.666, 0.666, 0.666),
    'grad_high_opacity': 1.0,
    'grad_high_blend': 0,
    'grad_rot_h': 0.0,
    'grad_rot_v': 0.0,
    'grad_invert': 0,
    'grad_offset': 0.0,
    'grad_contrast': 0.5,
    'lighting_blend_mode': 3,
    'light_brush_strokes': 1.0,
    'light_azimuth': 0.0,
    'light_elevation': 65.0,
    'light_color': (0.4, 0.7, 0.75),
    'light_intensity': 1.0,
    'light_wrap': 0.5,
    'light_contrast': 0.5,
    'ambient_intensity': 0.0,
    'ao_shadow_strength': 0.0,
    'spec_intensity': 1.0,
    'spec_color': (1.0, 0.75, 0.5),
    'spec_gloss': 0.5,
    'spec_contrast': 0.5,
    'color_sharpen': 0.25,
    'surface_sharpen': 0.25,
    'ec_mode': 0,
    'edge_intensity': 0.5,
    'edge_contrast': 0.5,
    'edge_spread': 0.25,
    'ec_stroke_breakup': 0.0,
    'edge_use_custom_color': 0,
    'edge_color': (0.333, 0.333, 0.333),
    'cavity_intensity': 0.5,
    'cavity_contrast': 0.5,
    'cavity_spread': 0.25,
    'cavity_stroke_breakup': 0.0,
    'cavity_use_custom_color': 0,
    'cavity_color': (0.333, 0.333, 0.333),
    'affect_roughness': 1.0,
    'affect_metallic': 1.0,
    'affect_normal': 1.0,
}

_SP_PRESETS = {
    'sp_white_base': ('Substance: White Base', dict(_SP_BASE, **{
        'colorize': 1.0, 'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_mode': 1, 
        'single_stroke_select': 14, 'strokes_scale': 0.9, 'strokes_rotation': 90.0, 
        'strokes_rot_rand': 0.1, 'stroke_color': (0.95, 0.95, 0.95), 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.65, 'roughness_variation': 0.3, 'stroke_metallic': 0.0, 
        'smooth_color': 1.0, 'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 
        'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.85, 0.85, 0.85), 'grunge_scale': 1.5, 
        'grad_low_col': (0.667, 0.667, 0.667), 'grad_low_blend': 2, 
        'grad_high_col': (0.667, 0.667, 0.667), 'grad_high_blend': 2, 
        'light_color': (0.824, 0.824, 0.839), 'light_intensity': 0.25, 'light_wrap': 0.49, 
        'light_contrast': 1.0, 'spec_intensity': 0.0, 'spec_gloss': 0.6, 'spec_contrast': 0.0, 
        'color_sharpen': 0.1, 'surface_sharpen': 0.1, 'ec_mode': 3, 'edge_intensity': 0.01, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'edge_color': (0.72, 0.72, 0.72), 
        'cavity_intensity': 0.0, 'cavity_contrast': 0.0, 'cavity_spread': 0.5, 
        'cavity_color': (0.0, 0.206, 1.0),
    })),
    'sp_painterly': ('Substance: Painterly', dict(_SP_BASE, **{
        'multiple_strokes_select': 0, 'strokes_scale': 0.9, 'strokes_scale_rand': 0.47, 
        'projection_hardness': 0.25, 'stroke_color_opacity': 0.0, 'stroke_color_var': 0.35, 
        'stroke_rgh_custom': 1, 'stroke_roughness': 0.7, 'roughness_variation': 0.25, 
        'stroke_metallic': 0.0, 'stroke_nrm_custom': 1, 'smooth_color': 1.0, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.1, 'smooth_ao': 1.0, 'colorize_color': (0.75, 0.75, 0.75), 
        'grunge_opacity': 0.0, 'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 1.5, 
        'grad_low_col': (0.667, 0.667, 0.667), 'grad_low_blend': 2, 
        'grad_high_col': (0.667, 0.667, 0.667), 'grad_high_blend': 2, 
        'light_color': (0.824, 0.824, 0.839), 'light_intensity': 0.25, 'light_wrap': 0.49, 
        'light_contrast': 1.0, 'spec_intensity': 0.0, 'spec_gloss': 0.6, 'spec_contrast': 0.0, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 0.15, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'edge_color': (0.72, 0.72, 0.72), 
        'cavity_intensity': 0.0, 'cavity_contrast': 0.0, 'cavity_spread': 0.0, 
        'cavity_color': (0.0, 0.206, 1.0),
    })),
    'sp_hand_painted': ('Substance: Hand Painted', dict(_SP_BASE, **{
        'baked_lighting': 0.5, 'multiple_strokes_select': 0, 'strokes_non_uniform': 1, 
        'strokes_follow_surface': 0.0, 'projection_hardness': 0.25, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_var': 0.35, 'stroke_roughness': 0.5, 'roughness_variation': 0.0, 
        'stroke_metallic': 0.0, 'smooth_color': 1.0, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.75, 0.75, 0.75), 'grunge_opacity': 0.0, 
        'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 1.5, 
        'grad_low_col': (0.667, 0.667, 0.667), 'grad_low_blend': 2, 
        'grad_high_col': (0.667, 0.667, 0.667), 'grad_high_blend': 2, 
        'light_color': (0.0, 0.71, 1.0), 'light_intensity': 0.25, 'light_contrast': 0.0, 
        'spec_intensity': 0.0, 'spec_contrast': 0.35, 'color_sharpen': 0.5, 
        'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 0.01, 'edge_contrast': 0.0, 
        'edge_spread': 0.0, 'edge_color': (0.914, 0.544, 0.144), 'cavity_contrast': 0.0, 
        'cavity_spread': 0.0, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.458, 0.203, 0.0),
    })),
    'sp_contrasted': ('Substance: Contrasted', dict(_SP_BASE, **{
        'colorize': 1.0, 'baked_lighting': 0.5, 'multiple_strokes_select': 0, 
        'strokes_non_uniform': 1, 'strokes_scale_rand': 0.4, 'projection_hardness': 0.75, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_var': 0.9, 'stroke_roughness': 1.0, 'roughness_variation': 0.25, 
        'stroke_metallic': 0.0, 'smooth_color': 1.0, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'colorize_color_opacity': 0.0, 'grunge_variation': 21, 'grunge_opacity': 0.1, 
        'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 1.29, 
        'grad_low_col': (0.333, 0.333, 0.333), 'light_azimuth': 180.0, 
        'light_color': (0.339, 0.682, 0.823), 'light_intensity': 0.5, 'light_contrast': 0.0, 
        'spec_intensity': 0.0, 'color_sharpen': 0.5, 'surface_sharpen': 0.5,
    })),
    'sp_washed_out': ('Substance: Washed Out', dict(_SP_BASE, **{
        'colorize': 1.0, 'gradient': 1.0, 'baked_lighting': 0.5, 'multiple_strokes_select': 0, 
        'strokes_non_uniform': 1, 'strokes_scale_rand': 0.4, 'strokes_rotation': 45.0, 
        'strokes_rot_rand': 0.46, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_color_var': 0.0, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.6, 'roughness_variation': 0.1, 'stroke_metallic': 0.0, 
        'metallic_variation': 0.5, 'smooth_color': 1.0, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.435, 0.435, 0.435), 'grunge_variation': 9, 'grunge_opacity': 0.1, 
        'grunge_color': (0.696, 0.696, 0.696), 'grunge_scale': 0.8, 'grad_mode': 1, 
        'grad_low_col': (0.183, 0.169, 0.144), 'grad_low_opacity': 0.5, 
        'grad_high_col': (0.64, 0.517, 0.217), 'grad_high_opacity': 0.19, 'grad_high_blend': 2, 
        'light_brush_strokes': 0.5, 'light_intensity': 0.0, 'spec_color': (0.769, 0.7, 0.489), 
        'spec_gloss': 0.53, 'spec_contrast': 0.25, 'color_sharpen': 1.0, 
        'surface_sharpen': 0.15, 'ec_mode': 3, 'edge_intensity': 0.01, 'edge_contrast': 0.0, 
        'edge_spread': 0.01, 'edge_use_custom_color': 1, 'edge_color': (0.706, 0.6, 0.408), 
        'cavity_intensity': 1.0, 'cavity_contrast': 0.0, 'cavity_spread': 0.3, 
        'cavity_stroke_breakup': 0.25, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.505, 0.394, 0.303),
    })),
    'sp_colorized': ('Substance: Colorized', dict(_SP_BASE, **{
        'colorize': 1.0, 'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_non_uniform': 1, 
        'strokes_scale_rand': 0.05, 'strokes_rotation': 45.0, 'projection_hardness': 0.0, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_var': 0.0, 'stroke_rgh_custom': 1, 'roughness_variation': 0.3, 
        'stroke_metallic': 0.0, 'smooth_color': 1.0, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.157, 0.122, 0.149), 'grunge_variation': 20, 'grunge_opacity': 0.1, 
        'grunge_color': (0.0, 0.833, 0.789), 'grunge_scale': 0.6, 'grad_mode': 1, 
        'grad_low_col': (0.0, 0.408, 0.625), 'grad_low_opacity': 0.2, 
        'grad_high_col': (0.0, 0.767, 0.917), 'grad_high_blend': 1, 
        'light_brush_strokes': 0.75, 'light_color': (0.036, 0.735, 1.0), 
        'light_intensity': 0.5, 'light_contrast': 0.25, 'spec_intensity': 0.5, 
        'spec_color': (0.769, 0.7, 0.489), 'spec_contrast': 0.75, 'edge_intensity': 0.0, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'cavity_intensity': 0.15, 
        'cavity_contrast': 0.0, 'cavity_spread': 0.1,
    })),
    'sp_neon': ('Substance: Neon', dict(_SP_BASE, **{
        'colorize': 0.85, 'gradient': 0.75, 'baked_lighting': 1.0, 
        'multiple_strokes_select': 0, 'strokes_scale': 1.05, 'strokes_non_uniform': 1, 
        'strokes_scale_rand': 0.7, 'strokes_rotation': -90.0, 'projection_hardness': 0.0, 
        'stroke_color_custom': 1, 'stroke_color_opacity': 0.25, 
        'stroke_color': (0.298, 0.0, 1.0), 'stroke_color_rand': 0.55, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.7, 'roughness_variation': 0.3, 'metallic_variation': 0.25, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.0, 'smooth_ao': 0.0, 'colorize_color': (0.157, 0.122, 0.149), 
        'grunge_variation': 4, 'grunge_opacity': 0.1, 'grunge_color': (0.875, 0.682, 0.0), 
        'grad_mode': 1, 'grad_low_col': (0.0, 0.515, 1.0), 'grad_low_opacity': 0.3, 
        'grad_high_col': (0.86, 0.136, 0.51), 'grad_high_blend': 2, 'grad_offset': -0.3, 
        'grad_contrast': 0.35, 'light_color': (1.0, 0.0, 0.971), 'light_intensity': 0.3, 
        'light_wrap': 0.8, 'light_contrast': 0.25, 'spec_intensity': 0.5, 
        'spec_color': (0.0, 1.0, 0.785), 'spec_gloss': 0.45, 'spec_contrast': 0.75, 
        'color_sharpen': 0.3, 'surface_sharpen': 0.3, 'edge_intensity': 1.0, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'ec_stroke_breakup': 0.75, 
        'edge_color': (1.0, 0.0, 0.446), 'cavity_intensity': 0.92, 'cavity_contrast': 0.0, 
        'cavity_spread': 0.65, 'cavity_stroke_breakup': 0.4, 
        'cavity_color': (0.0, 0.333, 0.219),
    })),
    'sp_purple_strokes': ('Substance: Purple Strokes', dict(_SP_BASE, **{
        'colorize': 0.99, 'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_mode': 1, 
        'multiple_strokes_select': 0, 'single_stroke_select': 10, 'strokes_scale': 0.98, 
        'strokes_scale_rand': 0.7, 'strokes_rotation': 135.0, 'projection_hardness': 0.25, 
        'stroke_color_custom': 1, 'stroke_color_opacity': 0.5, 'stroke_color': (0.3, 0.0, 1.0), 
        'stroke_color_rand': 0.5, 'stroke_color_var': 0.1, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.8, 'roughness_variation': 0.35, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.157, 0.122, 0.149), 'grunge_opacity': 0.0, 
        'grunge_color': (0.875, 0.682, 0.0), 'grunge_scale': 0.7, 
        'grad_low_col': (0.388, 0.227, 0.718), 'grad_low_opacity': 0.3, 
        'grad_high_col': (0.388, 0.227, 0.718), 'grad_high_opacity': 0.3, 'grad_invert': 1, 
        'grad_offset': -0.8, 'grad_contrast': 0.25, 'light_color': (0.833, 0.581, 0.826), 
        'light_intensity': 0.7, 'light_contrast': 0.25, 'spec_intensity': 0.0, 'ec_mode': 3, 
        'edge_contrast': 0.02, 'edge_spread': 0.0, 'ec_stroke_breakup': 0.21, 
        'edge_use_custom_color': 1, 'edge_color': (0.671, 0.349, 0.753), 
        'cavity_intensity': 0.91, 'cavity_contrast': 0.02, 'cavity_spread': 0.7, 
        'cavity_stroke_breakup': 0.7, 'cavity_color': (0.0, 0.333, 0.219),
    })),
    'sp_colorful_strokes': ('Substance: Colorful Strokes', dict(_SP_BASE, **{
        'gradient': 1.0, 'multiple_strokes_select': 0, 'strokes_non_uniform': 1, 
        'strokes_follow_surface': 0.0, 'strokes_rotation': 90.0, 'strokes_rot_rand': 0.0, 
        'stroke_color_custom': 1, 'stroke_color_opacity': 0.85, 
        'stroke_color': (0.678, 0.329, 0.176), 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.52, 'stroke_metallic': 0.0, 'smooth_color': 1.0, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.1, 'smooth_ao': 1.0, 'colorize_color': (0.157, 0.122, 0.149), 
        'grunge_opacity': 0.1, 'grunge_color': (0.875, 0.682, 0.0), 'grad_mode': 1, 
        'grad_low_col': (0.373, 0.2, 0.118), 'grad_low_opacity': 0.6, 'grad_low_blend': 1, 
        'grad_high_col': (0.969, 0.361, 0.027), 'grad_high_opacity': 0.3, 'grad_high_blend': 2, 
        'grad_contrast': 0.25, 'light_color': (1.0, 0.0, 0.971), 'light_intensity': 0.3, 
        'light_wrap': 0.8, 'light_contrast': 0.25, 'spec_intensity': 0.5, 
        'spec_color': (0.0, 1.0, 0.785), 'spec_gloss': 0.45, 'spec_contrast': 0.75, 
        'color_sharpen': 1.0, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 0.2, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'ec_stroke_breakup': 0.5, 
        'edge_use_custom_color': 1, 'edge_color': (0.29, 0.11, 0.835), 'cavity_intensity': 1.0, 
        'cavity_contrast': 0.0, 'cavity_spread': 1.0, 'cavity_stroke_breakup': 0.5, 
        'cavity_use_custom_color': 1, 'cavity_color': (0.678, 0.329, 0.176),
    })),
    'sp_vibrant_green': ('Substance: Vibrant Green', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'multiple_strokes_select': 3, 
        'strokes_size': (1.35, 0.98), 'strokes_scale_rand': 0.4, 'strokes_rotation': 45.0, 
        'projection_hardness': 0.25, 'stroke_color_custom': 1, 'stroke_color_opacity': 0.1, 
        'stroke_color': (0.0, 1.0, 0.4), 'stroke_color_rand': 0.25, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.6, 'stroke_metallic': 0.0, 'stroke_nrm_custom': 1, 
        'smooth_color': 0.75, 'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 
        'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 0.0, 
        'colorize_color_opacity': 0.35, 'colorize_color': (0.157, 0.122, 0.149), 
        'grunge_variation': 21, 'grunge_color': (0.0, 0.0, 0.0), 'grunge_scale': 1.5, 
        'grad_mode': 1, 'grad_low_col': (0.0, 0.292, 0.114), 'grad_low_opacity': 0.3, 
        'grad_high_col': (0.917, 0.452, 0.0), 'grad_high_opacity': 0.5, 'grad_offset': 0.1, 
        'light_color': (1.0, 0.58, 0.0), 'light_intensity': 0.5, 'light_contrast': 0.25, 
        'spec_intensity': 0.1, 'spec_color': (0.489, 0.716, 0.769), 'spec_contrast': 0.3, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.5, 'ec_mode': 2, 'edge_intensity': 1.0, 
        'edge_contrast': 0.0, 'edge_spread': 0.2, 'ec_stroke_breakup': 0.75, 
        'edge_use_custom_color': 1, 'edge_color': (0.733, 0.62, 0.373), 
        'cavity_intensity': 0.25, 'cavity_contrast': 0.0, 'cavity_spread': 0.75, 
        'cavity_stroke_breakup': 0.5, 'cavity_color': (0.7, 0.7, 0.7),
    })),
    'sp_cell_shading': ('Substance: Cell Shading', dict(_SP_BASE, **{
        'colorize': 1.0, 'multiple_strokes_select': 3, 'strokes_non_uniform': 1, 
        'strokes_size': (1.35, 0.98), 'strokes_scale_rand': 0.0, 'strokes_follow_surface': 0.0, 
        'strokes_rotation': 45.0, 'projection_hardness': 1.0, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_color_rand': 0.25, 'stroke_color_var': 0.0, 
        'stroke_rgh_custom': 1, 'stroke_roughness': 0.7, 'roughness_variation': 0.2, 
        'stroke_metallic': 0.0, 'stroke_nrm_custom': 1, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color_opacity': 0.0, 'colorize_color': (0.435, 0.435, 0.435), 
        'grunge_variation': 4, 'grunge_opacity': 0.1, 'grunge_color': (0.329, 0.329, 0.329), 
        'grunge_scale': 1.5, 'grad_low_col': (0.917, 0.452, 0.0), 'grad_low_opacity': 0.5, 
        'grad_high_col': (0.917, 0.452, 0.0), 'grad_high_opacity': 0.5, 'grad_offset': 0.1, 
        'light_color': (1.0, 0.58, 0.0), 'light_intensity': 0.5, 'light_contrast': 0.25, 
        'spec_intensity': 0.1, 'spec_color': (0.489, 0.716, 0.769), 'spec_contrast': 0.3, 
        'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_contrast': 1.0, 'edge_spread': 0.0, 
        'ec_stroke_breakup': 0.5, 'edge_use_custom_color': 1, 'edge_color': (0.0, 0.0, 0.0), 
        'cavity_intensity': 0.25, 'cavity_contrast': 1.0, 'cavity_spread': 0.0, 
        'cavity_stroke_breakup': 0.5, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.7, 0.7, 0.7),
    })),
    'sp_outlines': ('Substance: Outlines', dict(_SP_BASE, **{
        'brush_strokes': 0.99, 'strokes_scale_rand': 0.0, 'strokes_rot_rand': 0.0, 
        'projection_hardness': 0.0, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_color_rand': 0.25, 'stroke_color_var': 0.0, 
        'stroke_roughness': 0.0, 'roughness_variation': 0.0, 'stroke_metallic': 0.0, 
        'stroke_relief': 0.0, 'smooth_color': 1.0, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color_opacity': 0.0, 'colorize_color': (0.435, 0.435, 0.435), 
        'grunge_variation': 4, 'grunge_opacity': 0.1, 'grunge_color': (0.329, 0.329, 0.329), 
        'grunge_scale': 1.5, 'grad_low_col': (0.917, 0.452, 0.0), 'grad_low_opacity': 0.5, 
        'grad_high_col': (0.917, 0.452, 0.0), 'grad_high_opacity': 0.5, 'grad_offset': 0.1, 
        'light_color': (1.0, 0.58, 0.0), 'light_intensity': 0.5, 'light_contrast': 0.25, 
        'spec_intensity': 0.1, 'spec_color': (0.489, 0.716, 0.769), 'spec_contrast': 0.3, 
        'color_sharpen': 0.0, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 1.0, 
        'edge_contrast': 1.0, 'edge_spread': 0.0, 'ec_stroke_breakup': 1.0, 
        'edge_use_custom_color': 1, 'edge_color': (0.0, 0.0, 0.0), 'cavity_intensity': 1.0, 
        'cavity_contrast': 1.0, 'cavity_spread': 0.05, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.063, 0.059, 0.059),
    })),
    'sp_semi_realistic': ('Substance: Semi Realistic', dict(_SP_BASE, **{
        'multiple_strokes_select': 0, 'strokes_non_uniform': 1, 'strokes_scale_rand': 0.47, 
        'strokes_rotation': 135.0, 'strokes_rot_rand': 0.0, 'projection_hardness': 0.25, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_rand': 0.25, 'stroke_color_var': 0.0, 'stroke_roughness': 1.0, 
        'roughness_variation': 0.0, 'stroke_metallic': 0.0, 'smooth_color': 0.3, 
        'smooth_roughness': 0.0, 'smooth_metallic': 0.0, 'smooth_height': 0.0, 
        'smooth_normal': 0.0, 'smooth_ao': 0.0, 'colorize_color_opacity': 0.0, 
        'colorize_color': (0.435, 0.435, 0.435), 'grunge_variation': 4, 'grunge_opacity': 0.1, 
        'grunge_color': (0.329, 0.329, 0.329), 'grunge_scale': 1.5, 
        'grad_low_col': (0.917, 0.452, 0.0), 'grad_low_opacity': 0.5, 
        'grad_high_col': (0.917, 0.452, 0.0), 'grad_high_opacity': 0.5, 'grad_offset': 0.1, 
        'light_color': (1.0, 0.58, 0.0), 'light_intensity': 0.5, 'light_contrast': 0.0, 
        'spec_intensity': 0.1, 'spec_color': (0.489, 0.716, 0.769), 'spec_contrast': 0.3, 
        'color_sharpen': 0.1, 'surface_sharpen': 0.1, 'ec_mode': 3, 'edge_intensity': 0.1, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'edge_use_custom_color': 1, 
        'edge_color': (1.0, 0.425, 0.0), 'cavity_intensity': 0.3, 'cavity_contrast': 0.0, 
        'cavity_spread': 0.05, 'cavity_stroke_breakup': 0.2, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.458, 0.178, 0.0),
    })),
    'sp_dusty': ('Substance: Dusty', dict(_SP_BASE, **{
        'colorize': 1.0, 'multiple_strokes_select': 2, 'strokes_scale': 0.9, 
        'strokes_rot_rand': 0.1, 'projection_hardness': 0.0, 'stroke_color_custom': 1, 
        'stroke_color_opacity': 0.4, 'stroke_color': (0.6, 0.6, 0.6), 'stroke_color_var': 0.2, 
        'stroke_rgh_custom': 1, 'stroke_roughness': 0.7, 'roughness_variation': 0.2, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 0.0, 
        'smooth_normal': 0.0, 'smooth_ao': 1.0, 'colorize_color_opacity': 0.25, 
        'colorize_color': (0.773, 0.773, 0.773), 'grunge_variation': 4, 'grunge_opacity': 0.3, 
        'grunge_color': (0.773, 0.773, 0.773), 'grunge_scale': 1.5, 
        'grad_low_col': (0.917, 0.452, 0.0), 'grad_low_opacity': 0.5, 
        'grad_high_col': (0.917, 0.452, 0.0), 'grad_high_opacity': 0.5, 'grad_offset': 0.1, 
        'light_color': (1.0, 0.58, 0.0), 'light_intensity': 0.5, 'light_contrast': 0.0, 
        'spec_intensity': 0.1, 'spec_color': (0.489, 0.716, 0.769), 'spec_contrast': 0.3, 
        'color_sharpen': 0.5, 'ec_mode': 3, 'edge_intensity': 0.0, 'edge_contrast': 1.0, 
        'edge_spread': 0.05, 'ec_stroke_breakup': 0.5, 'edge_color': (1.0, 0.0, 0.446), 
        'cavity_intensity': 0.1, 'cavity_contrast': 1.0, 'cavity_spread': 0.2, 
        'cavity_stroke_breakup': 0.2, 'cavity_color': (0.458, 0.178, 0.0),
    })),
    'sp_vibrance': ('Substance: Vibrance', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_mode': 1, 'single_stroke_select': 10, 
        'strokes_scale': 1.05, 'strokes_non_uniform': 1, 'strokes_scale_rand': 0.0, 
        'strokes_rotation': 70.0, 'strokes_rot_rand': 0.1, 'projection_hardness': 0.25, 
        'stroke_color_opacity': 0.4, 'stroke_color': (0.6, 0.6, 0.6), 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.6, 'stroke_metallic': 0.0, 'metallic_variation': 0.5, 
        'smooth_color': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color_opacity': 0.0, 'colorize_color': (0.494, 0.494, 0.494), 
        'grunge_variation': 9, 'grunge_opacity': 0.25, 'grunge_color': (0.237, 0.237, 0.237), 
        'grunge_scale': 1.5, 'grad_mode': 1, 'grad_low_col': (0.129, 0.0, 1.0), 
        'grad_low_opacity': 0.5, 'grad_low_blend': 2, 'grad_high_col': (1.0, 0.0, 0.0), 
        'grad_high_opacity': 0.2, 'grad_high_blend': 2, 'grad_offset': -1.0, 
        'light_color': (0.0, 0.71, 1.0), 'light_wrap': 0.6, 'light_contrast': 0.0, 
        'spec_color': (1.0, 0.512, 0.0), 'spec_gloss': 0.55, 'ec_mode': 3, 
        'edge_contrast': 1.0, 'edge_spread': 0.0, 'ec_stroke_breakup': 1.0, 
        'edge_color': (1.0, 0.0, 0.446), 'cavity_intensity': 0.1, 'cavity_contrast': 1.0, 
        'cavity_spread': 0.1, 'cavity_stroke_breakup': 1.0, 
        'cavity_color': (0.458, 0.178, 0.0),
    })),
    'sp_flat_shaded': ('Substance: Flat Shaded', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'edges_cavities': 0.0, 
        'multiple_strokes_select': 7, 'strokes_non_uniform': 1, 'strokes_size': (1.35, 0.85), 
        'strokes_rot_rand': 0.1, 'stroke_color': (0.498, 0.498, 0.498), 
        'stroke_color_var': 0.0, 'stroke_rgh_custom': 1, 'stroke_roughness': 0.7, 
        'roughness_variation': 0.2, 'smooth_color': 0.99, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color_opacity': 0.5, 'colorize_color': (0.773, 0.773, 0.773), 
        'grunge_variation': 21, 'grunge_opacity': 0.4, 'grunge_color': (0.357, 0.1, 0.1), 
        'grunge_scale': 1.5, 'grad_mode': 1, 'grad_low_col': (0.094, 0.135, 0.174), 
        'grad_low_opacity': 0.58, 'grad_low_blend': 2, 'grad_high_col': (0.917, 0.452, 0.0), 
        'grad_high_opacity': 0.1, 'grad_high_blend': 2, 'light_color': (0.318, 0.373, 0.404), 
        'light_intensity': 0.0, 'light_contrast': 0.2, 'spec_color': (0.317, 0.371, 0.406), 
        'spec_gloss': 0.89, 'spec_contrast': 0.0, 'surface_sharpen': 0.5, 'edge_contrast': 1.0, 
        'edge_spread': 0.0, 'ec_stroke_breakup': 1.0, 'edge_color': (1.0, 0.0, 0.446), 
        'cavity_intensity': 0.1, 'cavity_contrast': 1.0, 'cavity_spread': 0.1, 
        'cavity_stroke_breakup': 1.0, 'cavity_color': (0.458, 0.178, 0.0),
    })),
    'sp_gradient': ('Substance: Gradient', dict(_SP_BASE, **{
        'brush_strokes': 0.0, 'gradient': 1.0, 'edges_cavities': 0.0, 
        'multiple_strokes_select': 0, 'strokes_scale': 0.9, 'strokes_non_uniform': 1, 
        'strokes_size': (1.35, 0.78), 'strokes_scale_rand': 0.0, 
        'stroke_color': (0.498, 0.498, 0.498), 'stroke_color_var': 1.0, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.6, 'roughness_variation': 0.3, 'stroke_metallic': 0.0, 
        'smooth_color': 0.25, 'smooth_roughness': 0.0, 'smooth_metallic': 0.0, 
        'smooth_height': 0.0, 'smooth_normal': 0.0, 'smooth_ao': 0.0, 
        'colorize_color_opacity': 0.0, 'colorize_color': (0.542, 0.23, 0.0), 
        'grunge_variation': 3, 'grunge_color': (0.251, 0.2, 0.126), 'grunge_scale': 1.2, 
        'grad_mode': 1, 'grad_low_col': (0.38, 0.38, 0.38), 'grad_low_blend': 2, 
        'grad_high_col': (0.573, 0.573, 0.573), 'grad_high_opacity': 0.5, 'grad_high_blend': 2, 
        'grad_offset': 0.1, 'light_color': (1.0, 0.387, 0.0), 'light_wrap': 0.21, 
        'light_contrast': 0.26, 'spec_intensity': 0.0, 'spec_color': (0.317, 0.371, 0.406), 
        'spec_gloss': 0.89, 'spec_contrast': 0.0, 'ec_mode': 1, 'edge_contrast': 0.0, 
        'edge_spread': 0.0, 'ec_stroke_breakup': 1.0, 'edge_color': (1.0, 0.0, 0.446), 
        'cavity_intensity': 1.0, 'cavity_contrast': 0.0, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.339, 0.211, 0.166),
    })),
    'sp_sunny_lighting': ('Substance: Sunny Lighting', dict(_SP_BASE, **{
        'gradient': 0.5, 'baked_lighting': 1.0, 'strokes_non_uniform': 1, 
        'strokes_size': (1.35, 0.78), 'strokes_scale_rand': 0.0, 'strokes_rotation': 50.0, 
        'projection_hardness': 1.0, 'stroke_color_var': 1.0, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.5, 'roughness_variation': 0.25, 'stroke_metallic': 0.0, 
        'smooth_color': 1.0, 'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 
        'smooth_height': 1.0, 'smooth_normal': 0.0, 'smooth_ao': 1.0, 
        'grad_low_col': (0.0, 0.141, 1.0), 'grad_low_opacity': 0.35, 'grad_low_blend': 2, 
        'grad_high_col': (0.0, 0.141, 1.0), 'grad_high_opacity': 0.35, 'grad_high_blend': 2, 
        'grad_rot_v': -90.0, 'grad_contrast': 0.0, 'light_color': (1.0, 1.0, 1.0), 
        'light_wrap': 0.6, 'light_contrast': 0.2, 'spec_color': (0.839, 0.531, 0.102), 
        'spec_gloss': 0.4, 'spec_contrast': 0.4, 'color_sharpen': 0.5, 'surface_sharpen': 0.5, 
        'ec_mode': 3, 'edge_contrast': 0.0, 'edge_spread': 1.0, 'edge_use_custom_color': 1, 
        'edge_color': (0.0, 0.0, 0.0), 'cavity_contrast': 0.0, 'cavity_spread': 1.0, 
        'cavity_use_custom_color': 1, 'cavity_color': (0.0, 0.0, 0.0),
    })),
    'sp_shiny_lighting': ('Substance: Shiny Lighting', dict(_SP_BASE, **{
        'baked_lighting': 1.0, 'edges_cavities': 0.0, 'strokes_scale': 0.9, 
        'strokes_non_uniform': 1, 'strokes_size': (1.35, 0.78), 'strokes_scale_rand': 0.0, 
        'strokes_rotation': 80.0, 'projection_hardness': 1.0, 
        'stroke_color': (0.498, 0.498, 0.498), 'stroke_color_var': 1.0, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.5, 'roughness_variation': 0.0, 'stroke_metallic': 0.0, 
        'stroke_nrm_custom': 1, 'stroke_nrm_blend': 1, 'smooth_color': 1.0, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.0, 'smooth_ao': 1.0, 'colorize_color_opacity': 0.0, 
        'grunge_variation': 3, 'grunge_opacity': 0.3, 'grunge_color': (0.7, 0.7, 0.7), 
        'grunge_scale': 1.12, 'grad_low_col': (0.122, 0.149, 0.396), 'grad_low_blend': 1, 
        'grad_high_col': (0.122, 0.149, 0.396), 'grad_high_blend': 1, 'grad_rot_v': -90.0, 
        'grad_contrast': 0.25, 'light_color': (1.0, 1.0, 1.0), 'light_intensity': 0.6, 
        'light_contrast': 0.2, 'spec_intensity': 0.5, 'spec_color': (0.792, 0.753, 0.686), 
        'spec_gloss': 0.4, 'spec_contrast': 0.9, 'color_sharpen': 0.24, 'ec_mode': 3, 
        'edge_contrast': 0.0, 'edge_spread': 0.5, 'edge_use_custom_color': 1, 
        'edge_color': (0.0, 0.0, 0.0), 'cavity_contrast': 0.0, 'cavity_spread': 0.5, 
        'cavity_use_custom_color': 1, 'cavity_color': (0.0, 0.0, 0.0),
    })),
    'sp_burnt_lighting': ('Substance: Burnt Lighting', dict(_SP_BASE, **{
        'colorize': 1.0, 'baked_lighting': 1.0, 'multiple_strokes_select': 4, 
        'strokes_scale': 1.05, 'strokes_non_uniform': 1, 'strokes_size': (1.35, 0.78), 
        'strokes_scale_rand': 0.0, 'strokes_follow_surface': 0.0, 'strokes_rot_rand': 0.46, 
        'projection_hardness': 0.25, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_color_var': 1.0, 'stroke_rgh_custom': 1, 
        'stroke_roughness': 0.6, 'roughness_variation': 0.23, 'stroke_metallic': 0.0, 
        'metallic_variation': 0.5, 'stroke_nrm_custom': 1, 'smooth_color': 1.0, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.0, 'smooth_ao': 1.0, 'colorize_color': (0.231, 0.231, 0.231), 
        'grunge_variation': 4, 'grunge_opacity': 0.1, 'grunge_color': (0.3, 0.3, 0.3), 
        'grunge_scale': 0.21, 'grad_low_col': (0.122, 0.149, 0.396), 'grad_low_blend': 1, 
        'grad_high_col': (0.122, 0.149, 0.396), 'grad_high_blend': 1, 'grad_rot_v': -90.0, 
        'grad_contrast': 0.25, 'light_color': (0.914, 0.627, 0.361), 'light_contrast': 1.0, 
        'spec_color': (0.859, 0.357, 0.169), 'spec_gloss': 0.35, 'spec_contrast': 0.0, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 0.0, 
        'edge_contrast': 0.0, 'edge_spread': 0.0, 'ec_stroke_breakup': 0.3, 
        'edge_color': (0.505, 0.482, 0.435), 'cavity_intensity': 1.0, 'cavity_contrast': 0.0, 
        'cavity_spread': 0.15, 'cavity_stroke_breakup': 0.25, 'cavity_use_custom_color': 1, 
        'cavity_color': (0.063, 0.059, 0.059),
    })),
    'sp_skin': ('Substance: Skin', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_mode': 1, 'single_stroke_select': 5, 
        'strokes_scale': 0.9, 'strokes_size': (1.35, 0.78), 'strokes_scale_rand': 0.0, 
        'strokes_rotation': 135.0, 'projection_hardness': 0.0, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_rgh_custom': 1, 'stroke_roughness': 0.55, 
        'roughness_variation': 0.25, 'stroke_metallic': 0.0, 'smooth_color': 0.9, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 1.0, 'smooth_ao': 1.0, 'colorize_color': (0.231, 0.231, 0.231), 
        'grunge_variation': 4, 'grunge_opacity': 0.1, 'grunge_color': (0.3, 0.3, 0.3), 
        'grunge_scale': 0.21, 'grad_low_col': (0.275, 0.188, 0.153), 'grad_low_opacity': 0.25, 
        'grad_low_blend': 1, 'grad_high_col': (0.275, 0.188, 0.153), 'grad_high_opacity': 0.25, 
        'grad_high_blend': 1, 'grad_rot_v': -90.0, 'grad_offset': 0.2, 'grad_contrast': 0.25, 
        'light_azimuth': -90.0, 'light_elevation': 0.0, 'light_color': (1.0, 1.0, 1.0), 
        'light_intensity': 0.15, 'light_wrap': 0.4, 'light_contrast': 0.85, 
        'spec_intensity': 0.0, 'spec_color': (1.0, 0.736, 0.448), 'spec_gloss': 0.7, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.4, 'ec_mode': 3, 'edge_intensity': 0.1, 
        'edge_contrast': 1.0, 'edge_spread': 0.1, 'ec_stroke_breakup': 0.1, 
        'edge_color': (0.0, 0.0, 0.0), 'cavity_intensity': 1.0, 'cavity_contrast': 1.0, 
        'cavity_spread': 0.0, 'cavity_stroke_breakup': 1.0, 
        'cavity_color': (0.063, 0.059, 0.059),
    })),
    'sp_skin_lit': ('Substance: Skin Lit', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'strokes_size': (1.35, 0.78), 
        'strokes_rot_rand': 0.0, 'projection_hardness': 0.0, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_color_var': 0.0, 'stroke_roughness': 1.0, 
        'stroke_metallic': 0.0, 'smooth_color': 0.3, 'smooth_roughness': 0.0, 
        'smooth_metallic': 0.0, 'smooth_height': 0.0, 'smooth_normal': 0.0, 'smooth_ao': 0.0, 
        'colorize_color': (0.231, 0.231, 0.231), 'grunge_variation': 4, 'grunge_opacity': 0.1, 
        'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 0.21, 
        'grad_low_col': (0.376, 0.137, 0.122), 'grad_low_blend': 1, 
        'grad_high_col': (0.376, 0.137, 0.122), 'grad_high_blend': 1, 'grad_rot_v': -90.0, 
        'grad_contrast': 0.1, 'light_brush_strokes': 0.5, 'light_color': (1.0, 1.0, 1.0), 
        'light_intensity': 0.2, 'light_wrap': 0.3, 'light_contrast': 0.0, 
        'spec_intensity': 0.4, 'spec_color': (0.909, 0.836, 0.683), 'spec_gloss': 0.35, 
        'spec_contrast': 0.35, 'color_sharpen': 0.1, 'surface_sharpen': 0.2, 'ec_mode': 1, 
        'edge_intensity': 0.1, 'edge_contrast': 0.0, 'edge_spread': 0.1, 
        'ec_stroke_breakup': 0.1, 'edge_color': (0.0, 0.0, 0.0), 'cavity_intensity': 0.1, 
        'cavity_contrast': 0.0, 'cavity_spread': 0.5, 'cavity_stroke_breakup': 0.5, 
        'cavity_color': (0.063, 0.059, 0.059),
    })),
    'sp_metal': ('Substance: Metal', dict(_SP_BASE, **{
        'single_stroke_select': 5, 'strokes_scale': 1.05, 'strokes_scale_rand': 0.05, 
        'strokes_rotation': 82.8, 'strokes_rot_rand': 0.2, 'projection_hardness': 0.75, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_var': 0.0, 'stroke_rgh_custom': 1, 'stroke_roughness': 0.2, 
        'roughness_variation': 0.35, 'stroke_met_custom': 1, 'metallic_variation': 0.2, 
        'stroke_nrm_custom': 1, 'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 
        'smooth_height': 1.0, 'smooth_normal': 0.35, 'smooth_ao': 1.0, 
        'grad_low_col': (0.333, 0.333, 0.333), 'color_sharpen': 0.5, 'surface_sharpen': 0.0, 
        'ec_mode': 3, 'edge_intensity': 1.0, 'edge_contrast': 1.0, 'edge_spread': 1.0, 
        'ec_stroke_breakup': 0.5, 'cavity_intensity': 1.0, 'cavity_contrast': 1.0, 
        'cavity_spread': 0.01,
    })),
    'sp_metal_brushed': ('Substance: Metal Brushed', dict(_SP_BASE, **{
        'multiple_strokes_select': 3, 'single_stroke_select': 5, 'strokes_scale': 1.12, 
        'strokes_non_uniform': 1, 'strokes_size': (1.35, 0.91), 'strokes_scale_rand': 0.2, 
        'strokes_rotation': 140.0, 'strokes_rot_rand': 0.0, 'projection_hardness': 0.25, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.633, 1.0, 0.0), 
        'stroke_color_var': 0.0, 'stroke_rgh_custom': 1, 'stroke_roughness': 0.2, 
        'roughness_variation': 0.35, 'stroke_met_custom': 1, 'metallic_variation': 0.15, 
        'smooth_roughness': 1.0, 'smooth_metallic': 1.0, 'smooth_height': 1.0, 
        'smooth_normal': 0.35, 'smooth_ao': 1.0, 'colorize_color': (0.231, 0.231, 0.231), 
        'grunge_opacity': 0.1, 'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 0.21, 
        'grad_low_col': (0.275, 0.188, 0.153), 'grad_low_opacity': 0.15, 'grad_low_blend': 1, 
        'grad_high_col': (0.275, 0.188, 0.153), 'grad_high_opacity': 0.15, 
        'grad_high_blend': 1, 'grad_rot_v': -90.0, 'grad_contrast': 0.0, 
        'light_brush_strokes': 0.25, 'light_color': (1.0, 1.0, 1.0), 'light_intensity': 0.1, 
        'light_wrap': 0.4, 'light_contrast': 0.85, 'spec_intensity': 0.0, 
        'spec_color': (0.909, 0.836, 0.683), 'spec_gloss': 0.45, 'spec_contrast': 0.0, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 1.0, 
        'edge_contrast': 0.0, 'edge_spread': 1.0, 'ec_stroke_breakup': 0.5, 
        'edge_color': (0.0, 0.0, 0.0), 'cavity_intensity': 1.0, 'cavity_contrast': 0.0, 
        'cavity_spread': 0.01, 'cavity_color': (0.0, 0.208, 1.0),
    })),
    'sp_gemstones': ('Substance: Gemstones', dict(_SP_BASE, **{
        'gradient': 1.0, 'multiple_strokes_select': 2, 'strokes_scale': 1.05, 
        'strokes_size': (1.35, 0.78), 'strokes_scale_rand': 0.05, 
        'strokes_follow_surface': 0.0, 'strokes_rotation': 90.0, 'projection_hardness': 0.0, 
        'stroke_color_opacity': 0.0, 'stroke_color': (0.678, 0.769, 0.49), 
        'stroke_color_var': 0.75, 'stroke_rgh_custom': 1, 'stroke_roughness': 0.55, 
        'stroke_metallic': 0.0, 'smooth_color': 0.85, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.231, 0.231, 0.231), 'grunge_variation': 4, 'grunge_opacity': 0.1, 
        'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 0.21, 'grad_mode': 1, 
        'grad_low_col': (0.494, 0.494, 0.494), 'grad_low_opacity': 0.5, 'grad_low_blend': 1, 
        'grad_high_col': (0.672, 0.664, 0.664), 'grad_high_blend': 2, 'grad_contrast': 0.4, 
        'light_azimuth': 180.0, 'light_elevation': 90.0, 'light_color': (0.4, 0.702, 0.749), 
        'light_intensity': 0.2, 'light_wrap': 0.0, 'light_contrast': 0.0, 
        'spec_intensity': 0.0, 'spec_color': (0.909, 0.836, 0.683), 'spec_gloss': 0.25, 
        'spec_contrast': 0.0, 'color_sharpen': 1.0, 'surface_sharpen': 0.45, 'ec_mode': 2, 
        'edge_intensity': 0.1, 'edge_contrast': 1.0, 'edge_spread': 0.01, 
        'edge_use_custom_color': 1, 'edge_color': (0.863, 0.855, 0.49), 
        'cavity_intensity': 0.1, 'cavity_contrast': 1.0, 'cavity_spread': 0.5, 
        'cavity_stroke_breakup': 0.5, 'cavity_color': (0.063, 0.059, 0.059),
    })),
    'sp_wood': ('Substance: Wood', dict(_SP_BASE, **{
        'gradient': 1.0, 'baked_lighting': 1.0, 'single_stroke_select': 5, 
        'strokes_non_uniform': 1, 'strokes_size': (1.35, 0.91), 'strokes_scale_rand': 0.0, 
        'strokes_rotation': 90.0, 'projection_hardness': 0.15, 'stroke_color_opacity': 0.0, 
        'stroke_color': (0.633, 1.0, 0.0), 'stroke_rgh_custom': 1, 'stroke_roughness': 0.6, 
        'roughness_variation': 0.25, 'stroke_metallic': 0.0, 'metallic_variation': 0.5, 
        'stroke_nrm_custom': 1, 'smooth_color': 0.9, 'smooth_roughness': 1.0, 
        'smooth_metallic': 1.0, 'smooth_height': 1.0, 'smooth_normal': 1.0, 'smooth_ao': 1.0, 
        'colorize_color': (0.231, 0.231, 0.231), 'grunge_variation': 4, 'grunge_opacity': 0.1, 
        'grunge_color': (0.3, 0.3, 0.3), 'grunge_scale': 0.21, 
        'grad_low_col': (0.275, 0.188, 0.153), 'grad_low_opacity': 0.15, 'grad_low_blend': 1, 
        'grad_high_col': (0.275, 0.188, 0.153), 'grad_high_opacity': 0.15, 
        'grad_high_blend': 1, 'grad_rot_v': -90.0, 'grad_contrast': 0.0, 
        'light_brush_strokes': 0.25, 'light_color': (1.0, 1.0, 1.0), 'light_intensity': 0.1, 
        'light_wrap': 0.4, 'light_contrast': 0.85, 'spec_intensity': 0.0, 
        'spec_color': (0.909, 0.836, 0.683), 'spec_gloss': 0.45, 'spec_contrast': 0.0, 
        'color_sharpen': 0.5, 'surface_sharpen': 0.0, 'ec_mode': 3, 'edge_intensity': 0.1, 
        'edge_contrast': 1.0, 'edge_spread': 0.1, 'ec_stroke_breakup': 1.0, 
        'edge_use_custom_color': 1, 'edge_color': (0.0, 0.0, 0.0), 'cavity_intensity': 0.1, 
        'cavity_contrast': 1.0, 'cavity_spread': 0.5, 'cavity_stroke_breakup': 1.0, 
        'cavity_use_custom_color': 1, 'cavity_color': (0.0, 0.208, 1.0),
    })),
}

PRESETS.update(_SP_PRESETS)

POSITION_INPUT = 6      # `position` input port on AX_stylization
MESH_INPUT = 9          # `mesh` geometry input port on AX_stylization
METALNESS_INPUT = 10    # `metalness` input port on AX_stylization
STAMP_INPUT = 11        # `stamp` custom brush alpha input port on AX_stylization
HEIGHT_INPUT = 12       # `height` material height input port on AX_stylization
BAKE_POSITION_SLOT = 3  # `position` slot on unpack_bake (curv, occ, wnrm, pos)


def _eval_parm(node, name, default=None):
    """Evaluate scalar `name` on `node`, returning `default` if missing."""
    parm = node.parm(name)
    return parm.eval() if parm is not None else default


def _eval_parm_string(node, name, default=None):
    """Evaluate string/menu token `name` on `node`, returning `default` if missing."""
    parm = node.parm(name)
    return parm.evalAsString() if parm is not None else default


def _set_parm(node, name, value):
    """Safely set a scalar parm or vector parmTuple, ignoring missing parms."""
    if isinstance(value, (tuple, list)):
        pt = node.parmTuple(name)
        if pt is not None and len(pt) == len(value):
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

    token = _eval_parm_string(node, "operation")
    if token is None:
        return
    preset = PRESETS.get(token)
    if preset is None:
        return
    values = dict(DEFAULTS, **preset[1])
    with hou.undos.group("AX Stylization: apply preset"):
        for name, value in values.items():
            _set_parm(node, name, value)
    node.updateParmStates()


def _read_position(node):
    """Valid surface positions as an (n, 3) float32 array, or None if unavailable."""
    import hou
    import numpy

    wired = {c.inputIndex() for c in node.inputConnections()}
    layer = None
    used_mesh = False
    if POSITION_INPUT in wired:
        layer = node.node("inputs").layer(POSITION_INPUT)
    elif MESH_INPUT in wired:
        mp = node.node("mesh_position")
        layer = mp.layer(0) if mp is not None else None
        used_mesh = True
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
    pts = (
        numpy.frombuffer(layer.allBufferElements(), dtype=dtype)
        .astype(numpy.float32)
        .reshape(-1, layer.channelCount())[:, :3]
    )

    valid = None
    if used_mesh:
        unpack_adj = node.node("unpack_adjacency")
        mask_layer = unpack_adj.layer(0) if unpack_adj is not None else None
        if mask_layer is not None and mask_layer.channelCount() >= 1:
            m_dtype = dtypes.get(mask_layer.storageType())
            if m_dtype is not None:
                mask = numpy.frombuffer(
                    mask_layer.allBufferElements(), dtype=m_dtype
                ).reshape(-1, mask_layer.channelCount())[:, 0]
                if len(mask) == len(pts):
                    valid = (mask > 0.5) & numpy.isfinite(pts).all(axis=1)
    if valid is None:
        valid = numpy.any(pts != 0, axis=1) & numpy.isfinite(pts).all(axis=1)
    return pts[valid]


def _show_warning(message):
    """Show a warning dialog, or print the message when there is no UI."""
    import hou

    if hou.isUIAvailable():
        hou.ui.displayMessage(
            message, severity=hou.severityType.Warning, title="AX Stylization"
        )
    else:
        print(f"AX Stylization warning: {message}")


def fit_position(node):
    """Set height_min, height_max, obj_size and obj_center from the position map or mesh.

    Returns False, with a warning and no parm changes, when there is nothing to fit to.
    """
    import hou

    points = _read_position(node)
    if points is None:
        _show_warning(
            "Nothing to fit to. Wire a float position map, bake cable, or mesh first."
        )
        return False
    if not len(points):
        _show_warning("Nothing to fit to. The position map is empty.")
        return False
    low = points.min(axis=0)
    high = points.max(axis=0)
    axis = 2 if _eval_parm(node, "up_axis", 0) == 1 else 1
    with hou.undos.group("AX Stylization: fit to position map"):
        for name, value in (
            ("height_min", low[axis]),
            ("height_max", high[axis]),
            ("obj_size", (high - low).max()),
        ):
            _set_parm(node, name, float(value))
        _set_parm(node, "obj_center", tuple(float(v) for v in (low + high) * 0.5))
    return True


def _hsv_to_rgb(h, s, v):
    """Convert HSV in [0, 1] to an RGB 3-tuple."""
    import colorsys

    return tuple(round(c, 3) for c in colorsys.hsv_to_rgb(h % 1.0, s, v))


def randomized_values(rng=None, has_stamp=False):
    """Return a coherent randomized parm dict (all values inside SPECS bounds) plus seed."""
    import random

    r = rng if rng is not None else random.Random()
    base_hue = r.random()
    comp_hue = (base_hue + r.uniform(0.35, 0.65)) % 1.0
    analog_hue = (base_hue + r.uniform(-0.14, 0.14)) % 1.0

    brush_w = round(r.uniform(0.45, 1.0), 2)
    smooth_w = round(r.uniform(0.30, 1.0), 2)
    colorize_w = round(r.uniform(0.15, 0.85), 2) if r.random() < 0.75 else 0.0
    grad_w = round(r.uniform(0.15, 0.85), 2) if r.random() < 0.65 else 0.0
    light_w = round(r.uniform(0.20, 0.90), 2) if r.random() < 0.65 else 0.0
    ec_w = round(r.uniform(0.20, 0.95), 2) if r.random() < 0.80 else 0.0

    if has_stamp and r.random() < 0.15:
        s_mode = 2
    else:
        s_mode = 0 if r.random() < 0.72 else 1

    non_unif = 1 if r.random() < 0.75 else 0
    sx = round(r.uniform(0.75, 2.2), 2)
    sy = round(r.uniform(0.40, 1.35), 2)
    use_custom_col = 1 if r.random() < 0.28 else 0
    use_custom_rgh = 1 if r.random() < 0.45 else 0
    use_custom_nrm = 1 if r.random() < 0.45 else 0
    use_impasto = round(r.uniform(0.12, 0.55), 2) if r.random() < 0.40 else 0.0
    use_grunge = r.randint(1, 28) if r.random() < 0.75 else 0
    use_steps = r.choice([0, 0, 0, 4, 5, 6, 8])
    light_mode = r.choice([0, 1, 2, 3, 3])
    ec_mode = r.choice([1, 2, 3, 3])

    vals = dict(
        stylization=1.0,
        brush_strokes=brush_w,
        smoothness=smooth_w,
        colorize=colorize_w,
        gradient=grad_w,
        baked_lighting=light_w,
        edges_cavities=ec_w,
        strokes_mode=s_mode,
        multiple_strokes_select=r.randint(0, 7),
        single_stroke_select=r.randint(0, 24),
        brush_hardness=round(r.uniform(0.25, 0.85), 2),
        brush_bristle_detail=round(r.uniform(0.30, 1.0), 2),
        brush_roughness_edge=round(r.uniform(0.20, 0.85), 2),
        brush_padding=round(r.uniform(0.04, 0.14), 2),
        brush_flip_x=r.randint(0, 1),
        brush_flip_y=r.randint(0, 1),
        strokes_amount=round(r.uniform(0.50, 1.0), 2),
        strokes_scale=round(r.uniform(0.55, 2.8), 2),
        strokes_non_uniform=non_unif,
        strokes_size=(sx, sy),
        strokes_scale_rand=round(r.uniform(0.10, 0.75), 2),
        strokes_follow_surface=round(r.choice([0.0, r.uniform(0.45, 1.0)]), 2),
        strokes_rotation=round(r.uniform(-180.0, 180.0), 1),
        strokes_rot_rand=round(r.uniform(0.05, 0.65), 2),
        projection_hardness=round(r.uniform(0.15, 0.90), 2),
        normal_threshold=round(r.uniform(0.45, 0.92), 2),
        stroke_color_custom=use_custom_col,
        stroke_color_opacity=round(r.uniform(0.20, 0.70), 2),
        stroke_color=_hsv_to_rgb(analog_hue, r.uniform(0.25, 0.75), r.uniform(0.40, 0.92)),
        stroke_color_rand=round(r.uniform(0.0, 0.65), 2),
        stroke_color_var=round(r.uniform(0.0, 0.45), 2),
        stroke_val_var=round(r.uniform(0.0, 0.25), 2),
        stroke_rgh_custom=use_custom_rgh,
        stroke_roughness=round(r.uniform(0.20, 0.85), 2),
        roughness_variation=round(r.uniform(0.05, 0.45), 2),
        stroke_met_custom=0,
        stroke_metallic=0.0,
        metallic_variation=round(r.uniform(0.0, 0.35), 2),
        stroke_nrm_custom=use_custom_nrm,
        stroke_relief=round(r.uniform(0.25, 1.0), 2),
        impasto_strength=use_impasto,
        stroke_relief_var=round(r.uniform(0.10, 0.75), 2),
        stroke_nrm_blend=r.choice([0, 1, 2, 2]),
        smooth_color=round(r.uniform(0.35, 1.0), 2),
        smooth_roughness=round(r.uniform(0.35, 1.0), 2),
        smooth_metallic=round(r.uniform(0.35, 1.0), 2),
        smooth_height=round(r.uniform(0.30, 1.0), 2),
        smooth_normal=round(r.uniform(0.15, 1.0), 2),
        smooth_ao=round(r.uniform(0.30, 1.0), 2),
        smooth_radius=round(r.uniform(2.5, 8.0), 1),
        smooth_anisotropy=round(r.uniform(0.35, 0.95), 2),
        smooth_sharpness=round(r.uniform(4.0, 14.0), 1),
        smooth_preserve_detail=round(r.uniform(0.0, 0.35), 2),
        colorize_color_opacity=round(r.uniform(0.10, 0.35), 2) if r.random() < 0.25 else 0.0,
        colorize_color=_hsv_to_rgb(base_hue, r.uniform(0.20, 0.65), r.uniform(0.45, 0.85)),
        grunge_variation=use_grunge,
        grunge_opacity=round(r.uniform(0.12, 0.55), 2),
        grunge_color=_hsv_to_rgb(comp_hue, r.uniform(0.15, 0.55), r.uniform(0.18, 0.55)),
        grunge_tiling=round(r.uniform(1.5, 10.0), 1),
        grunge_scale=round(r.uniform(0.45, 2.0), 2),
        colorize_hue=round(r.uniform(-25.0, 25.0), 1),
        colorize_sat=round(r.uniform(-0.20, 0.35), 2),
        colorize_contrast=round(r.uniform(-0.10, 0.25), 2),
        warm_cool_shift=round(r.uniform(-0.45, 0.55), 2),
        value_steps=use_steps,
        value_softness=round(r.uniform(0.12, 0.45), 2),
        grad_mode=r.randint(0, 2),
        grad_source=r.choice([0, 0, 1, 2]),
        grad_blend_mode=r.choice([1, 2, 3, 4]),
        grad_low_col=_hsv_to_rgb(comp_hue, r.uniform(0.25, 0.65), r.uniform(0.12, 0.38)),
        grad_low_opacity=round(r.uniform(0.20, 0.75), 2),
        grad_low_blend=r.choice([0, 1, 2, 3]),
        grad_mid_col=_hsv_to_rgb(base_hue, r.uniform(0.10, 0.35), r.uniform(0.42, 0.62)),
        grad_high_col=_hsv_to_rgb(analog_hue, r.uniform(0.20, 0.65), r.uniform(0.75, 0.98)),
        grad_high_opacity=round(r.uniform(0.15, 0.70), 2),
        grad_high_blend=r.choice([0, 2, 3, 5]),
        grad_mid_pos=round(r.uniform(0.30, 0.70), 2),
        grad_rot_h=round(r.uniform(-180.0, 180.0), 1),
        grad_rot_v=round(r.uniform(-45.0, 45.0), 1),
        grad_invert=r.randint(0, 1),
        grad_offset=round(r.uniform(-0.25, 0.25), 2),
        grad_contrast=round(r.uniform(0.0, 0.65), 2),
        lighting_blend_mode=light_mode,
        light_brush_strokes=round(r.uniform(0.20, 1.0), 2),
        light_azimuth=round(r.uniform(-180.0, 180.0), 1),
        light_elevation=round(r.uniform(20.0, 80.0), 1),
        light_color=_hsv_to_rgb(analog_hue, r.uniform(0.15, 0.55), r.uniform(0.85, 1.0)),
        light_intensity=round(r.uniform(0.0, 1.1), 2),
        light_wrap=round(r.uniform(0.20, 0.75), 2),
        light_contrast=round(r.uniform(0.0, 0.65), 2),
        sky_color=_hsv_to_rgb((comp_hue + 0.05) % 1.0, r.uniform(0.25, 0.55), r.uniform(0.75, 0.98)),
        ground_color=_hsv_to_rgb(base_hue, r.uniform(0.15, 0.40), r.uniform(0.20, 0.40)),
        ambient_intensity=0.0 if light_mode == 3 else round(r.uniform(0.35, 0.80), 2),
        ao_shadow_strength=0.0 if light_mode == 3 else round(r.uniform(0.20, 0.70), 2),
        shadow_color=_hsv_to_rgb(comp_hue, r.uniform(0.30, 0.60), r.uniform(0.12, 0.30)),
        spec_intensity=round(r.uniform(0.0, 0.85), 2),
        spec_color=_hsv_to_rgb(analog_hue, r.uniform(0.10, 0.45), r.uniform(0.75, 1.0)),
        spec_gloss=round(r.uniform(0.25, 0.90), 2),
        spec_contrast=round(r.uniform(0.0, 0.55), 2),
        color_sharpen=round(r.uniform(0.0, 0.55), 2),
        surface_sharpen=round(r.uniform(0.0, 0.45), 2),
        ec_mode=ec_mode,
        edge_intensity=round(r.uniform(0.15, 0.95), 2),
        edge_contrast=round(r.uniform(0.25, 0.80), 2),
        edge_spread=round(r.uniform(0.0, 0.60), 2),
        edge_use_custom_color=1 if r.random() < 0.30 else 0,
        edge_color=_hsv_to_rgb(analog_hue, r.uniform(0.15, 0.55), r.uniform(0.82, 1.0)),
        ec_stroke_breakup=round(r.uniform(0.0, 0.75), 2),
        cavity_intensity=round(r.uniform(0.15, 0.95), 2),
        cavity_contrast=round(r.uniform(0.25, 0.80), 2),
        cavity_spread=round(r.uniform(0.0, 0.60), 2),
        cavity_ao_weight=round(r.uniform(0.20, 0.75), 2),
        cavity_use_custom_color=1 if r.random() < 0.30 else 0,
        cavity_color=_hsv_to_rgb(comp_hue, r.uniform(0.25, 0.65), r.uniform(0.06, 0.28)),
        cavity_stroke_breakup=round(r.uniform(0.0, 0.75), 2),
        affect_roughness=round(r.uniform(0.55, 1.0), 2),
        ec_roughness_influence=round(r.uniform(0.0, 0.40), 2),
        affect_metallic=round(r.uniform(0.55, 1.0), 2),
        affect_normal=round(r.uniform(0.45, 1.0), 2),
    )
    return vals, r.randint(1, 1000)


def randomize(node, seed=None):
    """Randomize stylization parameters while keeping scene calibration untouched."""
    import random
    import hou

    rng = random.Random(seed) if seed is not None else random.Random()
    wired = {c.inputIndex() for c in node.inputConnections()}
    vals, new_seed = randomized_values(rng=rng, has_stamp=(STAMP_INPUT in wired))
    with hou.undos.group("AX Stylization: randomize"):
        _set_parm(node, "operation", CUSTOM)
        _set_parm(node, "seed", new_seed)
        for name, value in vals.items():
            _set_parm(node, name, value)
    node.updateParmStates()
