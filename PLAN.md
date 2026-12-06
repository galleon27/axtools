# Add AO and translucency maps to material creation

## Context
Two separate material paths exist:
- Asset library: `python3.13libs/ax_asset_library/materials.py` (`_karma`, `_octane`, `_redshift`),
  fed by `textures.WIRED`. Neither AO nor translucency is wired. `translucency` is filed under `other`.
- HDAs: `scripts/python/createMaterials.py` (`UnifiedMaterialBuilder`, Octane/Redshift) and
  `scripts/python/createSolarisMaterials.py` (`MaterialBuilder`, Octane/Karma/Redshift).
  AO is already handled in both (`setup_albedo_ao`). Translucency is missing from both.

Already done (don't redo): `createSolarisMaterials.py` Karma `opacity_dict` now uses port
`opacity` instead of `transmission` (line 120), so it no longer clashes with translucency.

## Translucency rule (all renderers identical)
Translucency map (colour image, sRGB) -> transmission colour. Transmission weight = 0.5.
Thin walled = on. Weight and thin walled are only set when a translucency map exists.

| Renderer | Map input | Weight (0.5) | Thin walled (on) |
|---|---|---|---|
| Octane (`NT_MAT_STANDARD_SURFACE`) | `transmissionColor`, via `NT_TEX_IMAGE` | `transmission` | `thinWall` |
| Karma (`mtlxstandard_surface`) | `transmission_color`, via `mtlximage` (color3) | `transmission` | `thin_walled` |
| Redshift (`OpenPBRMaterial`) | `transmission_color`, via `redshift::TextureSampler` | `transmission_weight` | `geometry_thin_walled` |

## Steps
1. `textures.py`: add a `translucency` channel to `CHANNEL_KEYWORDS` (keywords `translucency`,
   `translucent`, `sss`), removed from `other`. Add `translucency` to `WIRED` and `COLOR_CHANNELS`.
   Add `ao` to `WIRED`.
2. `materials.py`: in `_karma`, `_octane`, `_redshift`, wire `translucency` per the table, using
   `_set` for weight and thin walled. Wire `ao` by multiplying into base colour when a basecolor
   map exists (Karma `mtlxmultiply`, Octane `NT_TEX_MULTIPLY`, Redshift `redshift::RSMathMul`),
   the same pattern `setup_albedo_ao` uses in the HDA scripts.
3. `createMaterials.py`: add `'translucency'` to `_setup_config` (octane: `NT_TEX_IMAGE`, sRGB,
   input `transmissionColor`; redshift: `TextureSampler`, sRGB, input `transmission_color`), one
   `create_texture_node('translucency', ...)` call per engine in the `changes` lists (~lines
   359-381), and set weight and thin walled on the surface node.
4. `createSolarisMaterials.py`: add a `translucency_dict` in `_setup_config` for all three
   renderers, include it in the `get_material_names` suffix list (~line 142), add a
   `create_texture_node` call near line 431, and set weight and thin walled.
5. HDA parms: both scripts read suffix and directory parms. Add `translucency_suffix` and
   `translucencydir` (plus Help text and tooltips, run through `avoid-ai-writing`) to the Create
   Materials and Create Solaris Materials HDAs in `otls/`. Patch in place with hython after a
   backup, diffing DialogScript and Help before and after ("Changing HDAs"). Read the new suffix
   parm through a helper that returns nothing if the parm is missing, so older instances keep working.
6. Tests: extend `tests/test_ax_asset_library.py` (classify) and `..._hou.py` (build per renderer).
7. Run `codemap update --all`.

## Verification
Run the unittest modules in hython. Run both HDAs on a folder with translucency maps for each
renderer and check the connections, weight (0.5) and thin-walled values.
