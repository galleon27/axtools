# AX Constellation — image → astronomically plausible constellation (HDA)

## Context
The user wants a Houdini setup that turns a silhouette image (example: cave-painting style
figures, dark ink on white, chalky texture, separate shapes: two people, a fire, grass tufts)
into constellations that follow established astronomical conventions, not just "dots on a
shape". The result: a SOP HDA `AX_constellation`. You press Reload and it analyses the image, builds
a star catalog (figure stars + field stars + IAU-style boundaries) and stores it in a Stash.
Live wrangles then handle the display: star size and colour from magnitude and colour index,
stick-figure lines with gaps, graticule, and projection to a celestial sphere or a flat chart.

### Conventions the tool follows (put these in the Help too)
- **Magnitudes (Pogson):** flux ∝ 10^(−0.4 m). Disk radius ∝ sqrt(flux) at `size_gamma`=1,
  i.e. radius ∝ 10^(−0.2·γ·(m − m_bright)). This matches how printed atlases scale star disks.
- **Star counts:** whole-sky count brighter than m ≈ 10^(0.48·m + 0.84) (≈9,000 at m=6.5,
  ≈500 at m=4). Field-star density and *all* magnitude sampling use p(m) ∝ 10^(0.48·m), so
  you get few bright stars and many faint ones.
- **Figure stars:** stick figures are a convention (H.A. Rey / Sky & Telescope / Stellarium),
  not an IAU standard. Typical figures have 5–20 stars of mag ~0.5–4.5, are mostly
  tree-like, use stars as the only vertices, and their lines stop short of star disks.
- **Colour:** B−V colour index → temperature (Ballesteros 2012:
  T = 4600·(1/(0.92·BV+1.7) + 1/(0.92·BV+0.62))) → blackbody colour.
- **Bayer designations:** Greek letters by brightness inside each constellation (α brightest),
  after ω Latin a–z.
- **Boundaries (IAU 1930, Delporte):** edges run only along constant RA or constant Dec, and
  the regions tile the sky. The tool does this on an RA/Dec cell grid: each cell goes to the
  nearest constellation, so the boundaries form staircases.
- **Orientation:** sky seen from inside: north up, **east left**. Image +x maps to west and
  image +y to north, so the figure reads unmirrored both on the sphere (seen from its centre)
  and on the chart.

## Decisions (defaults; all are parms)
- Each separate shape (connected ink region) becomes its own constellation. Shapes closer than
  `group_distance` merge, so strokes of one grass tuft group together. A menu switches to
  "whole image = one constellation". Shapes smaller than `min_area` are ignored.
- Node kind: generates geometry → colour `(0.145, 0.667, 0.557)`, icon `custom_hda_icon`,
  submenu `AX`.
- Python package (several modules): `python3.13libs/ax_constellation/`. Pure modules
  (`image.py`, `graph.py`, `astro.py`) use only numpy + PIL (both ship with Houdini; PIL is
  already used by `scripts/python/sampleColorFromImageHDA.py`). Only `build.py` imports
  `hou`. No scipy, and no Python SOP: geometry goes into a Stash SOP (per CLAUDE.md).

Branch: `claude/houdini-constellation-generator-9j06k5`.

---

## Step 1 — `python3.13libs/ax_constellation/image.py` (numpy + PIL only)
Pixel coords: `(row, col)` numpy arrays, `mask[row, col]` bool = ink.

- `load_mask(path, res, threshold, invert, use_alpha, close_radius) -> (mask, (H, W))`
  - `PIL.Image.open(path)`; if `use_alpha` and the image has alpha: ink = alpha > threshold.
    Otherwise convert to `"L"`, ink = lum/255 < threshold (`invert` flips this for light ink
    on dark).
  - Resize first so the longest side = `res` (LANCZOS), then threshold.
  - Closing to remove the chalk speckles: `ImageFilter.MaxFilter`/`MinFilter` with size
    `2*close_radius+1` on the mask as an `"L"` image (dilate ink, then erode). Skip if 0.
- `label_components(mask) -> (labels int32 array, count)`: 8-connected, iterative BFS with a
  `collections.deque` (fine at ≤1024 px). Background = 0, components 1..count.
- `fill_holes(mask, max_hole_px)`: label `~mask` (4-conn). Any background component that does
  not touch the border and has ≤ `max_hole_px` pixels becomes ink.
- `thickness(mask) -> float array`: erode repeatedly with `MinFilter(3)` and record, per
  pixel, how many erosions it survives (a cheap distance transform).
- `thin(mask) -> bool array`: Zhang–Suen thinning, vectorised. Pad by 1. Neighbours:
  P2=N(r−1,c), P3=NE, P4=E, P5=SE, P6=S, P7=SW, P8=W, P9=NW. B = sum, A = number of 0→1
  transitions in P2,P3,…,P9,P2. Sub-iteration 1 removes where 2≤B≤6, A==1, P2·P4·P6==0,
  P4·P6·P8==0. Sub-iteration 2 is the same but with P2·P4·P8==0 and P2·P6·P8==0. Loop until no change.
- Module cache: `_cache = {}` keyed by `(path, os.path.getmtime(path), res, threshold, invert,
  use_alpha, close_radius)` → `(mask, shape)`. Add `clear_cache()`.

## Step 2 — `python3.13libs/ax_constellation/graph.py` (numpy only)
- `skeleton_graph(skel) -> (nodes, edges)`
  - Neighbour count with 8-conn: endpoints n==1, junction pixels n≥3. Cluster junction
    pixels that touch each other (8-conn) into one node. Node = dict
    `{"rc": (r, c) of the member pixel nearest the centroid, "pixels": set}`.
  - Trace: from every node pixel, step to each neighbouring skeleton pixel that isn't in the
    same node and walk until you reach a node pixel. Edge = `(i, j, path list of (r, c))`.
    Keep a visited set of `(start_pixel, first_step)` so you don't trace an edge twice.
  - A closed loop with no nodes: make its first pixel a node.
- `prune_spurs(nodes, edges, min_len_px)`: remove edges that end in a degree-1 node and
  are shorter than `min_len_px` (do it twice). Then merge nodes left at degree 2 by
  joining their two paths. Drop orphan nodes.
- `rdp(path, eps) -> list of indices`: Ramer–Douglas–Peucker.
- `figure_from_skeleton(skel, thick, eps_px, min_spacing_px, spur_px, max_stars) ->
  (stars, links)`
  1. `skeleton_graph` → `prune_spurs(spur_px)`.
  2. For each edge path, run `rdp(path, eps)`. Interior kept vertices become "bend" stars.
     Graph nodes become "end" (deg 1) or "junction" (deg ≥3) stars. Links connect
     consecutive stars along each path.
  3. Merge stars closer than `min_spacing_px` (union-find). The merged star sits at the
     member with the highest importance. Remap links, then drop self-links and duplicates.
  4. Importance = 2·[junction] + 1.5·[end] + 0.5·[bend] + thickness[r,c]/thickness.max().
  5. If stars > `max_stars`: eps *= 1.25 and redo from 2 (max 20 tries). If it is still too
     many, keep it and return a warning string.
  Return `stars = [{"rc", "importance", "role"}]`, `links = [(a, b)]`, `warnings`.

## Step 3 — `python3.13libs/ax_constellation/astro.py` (numpy only)
Equatorial unit vectors in the astronomy frame: `d = (cos δ cos α, cos δ sin α, sin δ)`,
α and δ in radians.
- `radec_to_vec(ra_deg, dec_deg)`, `vec_to_radec(v) -> (ra_deg in [0,360), dec_deg)`.
- `tangent_frame(ra0_deg, dec0_deg) -> (c, e, n)`: c = centre,
  e = (−sin α0, cos α0, 0), n = (−sin δ0 cos α0, −sin δ0 sin α0, cos δ0).
- `image_to_vec(x, y, fov_deg, frame)`: x, y in [−0.5, 0.5] of the longest image side
  (y up). s = 2·tan(fov/2); u = x·s, v = y·s; `d = normalize(c − u·e + v·n)` (gnomonic;
  image +x → west). Vectorised over arrays. Clamp fov to [1, 120].
- `vec_to_image(d, fov_deg, frame)`: inverse (t = d/dot(d,c); x = −dot(t,e)/s,
  y = dot(t,n)/s). Returns NaN where dot(d,c) ≤ 0.
- `sample_mags(rng, count, m_lo, m_hi, k=0.48)`: inverse CDF
  `m = log10(10^(k·m_lo) + r·(10^(k·m_hi) − 10^(k·m_lo)))/k`.
- `sky_density(limit_mag) = 10**(0.48*limit_mag + 0.84) / 41253.0` (stars per deg²).
- `sample_bv(rng, count, mean, spread)`: normal, clipped to [−0.33, 2.0].
- `field_stars(rng, frame, fov, aspect_wh, limit_mag, density_scale, avoid_dirs,
  avoid_deg)`: cap half-angle θ = atan(s/2·sqrt(1+(1/aspect)²)) (or with aspect, whichever
  side is longer). Cap area = 2π(1−cos θ)·(180/π)². N = Poisson(density·area·density_scale).
  Directions are uniform in the cap (z = cos-angle uniform in [cos θ,1], φ uniform, in frame
  c,e,n). Keep those whose `vec_to_image` lands inside the image rectangle and that are
  farther than `avoid_deg` from every avoid dir. Mags from `sample_mags(−1.5, limit_mag)`.
- `figure_mags(rng, importances, bright, faint)`: `sample_mags(len, bright, faint)`, sorted
  ascending, first forced to `bright`. Assign by importance rank (most important = brightest).
- `bayer_letters(mags) -> list[str]`: rank by mag. Greek α…ω (24), then Latin a…z, then "".
- `iau_boundaries(frame, fov, aspect_wh, const_dirs, cell_deg, margin_cells, smooth)`:
  - Dec range and RA range (relative to α0, wrapped to (−180,180]) from the image border
    sampled 16 points per side, padded by `margin_cells`. Dec step = cell_deg, RA step =
    min(cell_deg / max(cos δ0, 0.1), 30).
  - Cell label: −1 if the cell centre is outside the image rect (with margin) or
    dot(d,c) ≤ 0. Otherwise the index of the constellation with the smallest angular
    distance to any of its figure stars.
  - If `smooth`: one 3×3 majority pass over labels ≥0 (don't change −1 cells).
  - Edges where neighbouring labels differ (out-of-grid counts as −1). Edges between RA
    neighbours lie along a meridian, edges between Dec neighbours along a parallel
    (small circle). Sample each edge every ≤0.25° in RA or Dec, so it follows the true
    RA/Dec line after projection. Return `[(points_dir_array, label_a, label_b)]`.
  - Also return `cell_label(d)` (or the grid itself) so field stars get their constellation.

## Step 4 — `python3.13libs/ax_constellation/build.py` (imports hou)
- `_parm(node, name, default=None)`: returns default when the parm is missing (same as
  `sampleColorFromImageHDA._parm_value`); `_read_settings(node) -> dict` with all parms of
  Step 6.
- `_report_warnings(node, warnings)`: copy the pattern from
  `scripts/python/sampleColorFromImageHDA.py:_report_warnings` (addWarning only works during a
  cook; this runs from a button). Show each unique message once.
- `generate(settings) -> dict catalog` (no hou):
  1. `load_mask` → `fill_holes(max_hole_px = min_area·H·W)` → `label_components`. Drop
     components with area < `min_area`·H·W. Group: `group_mode` 0 = merge components whose
     bounding boxes, grown by `group_distance`·max(H,W), overlap (union-find); 1 = all in
     one.
  2. Per group: `thin(group mask)`, `thickness(group mask)`, then `figure_from_skeleton`
     with eps = `simplify`·group diagonal, min_spacing = `min_spacing`·diag,
     spur = `prune_spurs`·diag, `max_stars`. Pixel → x = (c+0.5−W/2)/L,
     y = (H/2−r−0.5)/L with L = max(H,W). Then `image_to_vec`.
  3. `rng = numpy.random.default_rng(seed)`. Figure mags via `figure_mags(bright_mag,
     faint_mag)`, B−V via `sample_bv` (both figure and field stars).
  4. Field stars (`limit_mag`, `density_scale`, avoid 0.4° around figure stars), then
     boundaries. Field stars get `constellation` from the boundary cell grid (−1 outside).
  5. Bayer per constellation over stars with mag ≤ `bayer_limit` (figure + field).
  6. Art grid: 33×33 points over the image rect (uv = image uv), dirs via `image_to_vec`.
  Raise `ValueError` with a clear message if no component survives.
- `to_geometry(catalog) -> hou.Geometry`. Use bulk setters (`createPoints`,
  `setPointFloatAttribValues`).
  - Point attribs: `dir` (vector, astro frame), `P` = dir, `ra` (hours), `dec` (deg),
    `mag`, `bv`, `kind` int (0 field, 1 figure, 2 line, 3 boundary, 4 art), `constellation`
    int, `importance`, `bayer` string, `uv` (art only).
  - Point groups `stars` (kind 0/1), `figure_stars` (kind 1).
  - Prims: one 2-point polyline per link with its own points (copy dir + mag), in prim
    group `figure_lines`; boundary polylines in `boundaries` with prim ints `const_a`,
    `const_b`; art quads in `figure_art`. Prim int `constellation` on lines and art.
  - Detail: `ra0` (deg), `dec0`, `fov`, `bright_mag`, vectors `center_dir`, `east`,
    `north` (astro frame), string `image_path`, int `constellation_count`.
- `rebuild(node)`: settings → `generate` (catch `ValueError`/`OSError` → `raise
  hou.NodeError(str)`) → `node.node("stash_catalog").parm("stash").set(geo)` →
  `_report_warnings`.
- `clear_cache(node=None)`: `image.clear_cache()`.

## Step 5 — `python3.13libs/ax_constellation/__init__.py`
Import submodules. Add wrappers `rebuild(node)` and `clear_cache(node)` that call `build.*`
at call time (so they keep working after a reload), plus `dev_reload()` that runs
`importlib.reload` on image, graph, astro, build in that order.

## Step 6 — HDA `otls/AX_constellation.hdalc` (first-build hython script in scratchpad)
Follow CLAUDE.md "First build". Type `AX_constellation`, label `AX Constellation`, SOP.

**Internal network** (inside the subnet; VEX goes in wrangles; `ch("../parm")` reads HDA parms):
- `stash_catalog` (Stash).
- Stars: `blast_stars` (keep point group `stars`, delete non-selected) → `star_look` (point
  wrangle):
  ```c
  float m0 = detail(0, "bright_mag");
  if (f@mag > ch("../display_limit")) { removepoint(0, @ptnum); return; }
  f@flux = pow(10, -0.4 * (f@mag - m0));
  f@pscale = radians(ch("../star_size")) * pow(10, -0.2 * ch("../size_gamma") * (f@mag - m0)); // × R in project
  float bv = f@bv;
  f@temperature = 4600 * (1.0/(0.92*bv + 1.7) + 1.0/(0.92*bv + 0.62));
  vector c = xyztorgb(blackbody(f@temperature, 1));
  c = max(c, 0); c /= max(c.x, max(c.y, c.z));
  v@Cd = lerp({1,1,1}, c, ch("../color_amount"));
  ```
  Check in hython that `blackbody()` returns XYZ: a 3000 K star should come out orange and
  a 20000 K star blue-white. If it already returns RGB, drop `xyztorgb`.
- Lines: `blast_lines` (keep prim group `figure_lines`) → `line_build` (primitive wrangle):
  read both points' `dir`/`mag`. The gap at each end is
  `ch("../line_gap")*radians(ch("../star_size"))*pow(10,-0.2*γ*(mag−m0)) +
  radians(ch("../line_gap_min"))`. ang = acos(clamp(dot(a,b),−1,1)). If ang ≤ gapA+gapB,
  remove the prim. Otherwise build a new polyline: t from gapA/ang to 1−gapB/ang, n =
  max(2, ceil(degrees(ang)/0.5)+1) points, d = (sin((1−t)ang)·a + sin(t·ang)·b)/sin(ang).
  Set `dir` and copy `constellation`, put it in group `figure_lines`, then remove the
  original prim with its points.
- Boundaries: `blast_bounds` (keep `boundaries`) → `polypath_bounds` (PolyPath, joins edge
  pieces into long runs).
- Graticule: `blast_all` (delete everything, keeps detail attribs) → `graticule`
  (detail wrangle). Draws RA meridians every `grid_ra_step` hours and Dec parallels every
  `grid_dec_step`°, sampled every 1° in the astro frame. Keep only points within (cap
  half-angle + 10°) of `center_dir`, start a new polyline whenever a run is broken, and
  put the prims in group `graticule`.
- Art: `blast_art` (keep `figure_art`).
- Each of the 4 optional streams goes into a Switch (`switch_lines`, `switch_bounds`,
  `switch_grid`, `switch_art`) with input 1 = an empty Null. Expression `1-ch("../show_x")`.
- `merge_all` → `project` (point wrangle):
  ```c
  vector d = normalize(v@dir);
  vector c = detail(0,"center_dir"), e = detail(0,"east"), n = detail(0,"north");
  float R = ch("../sky_radius"); int mode = chi("../output_mode");
  if (mode == 0) {             // sphere, aligned: centre at -Z, north +Y, seen from origin
      v@P = R * set(-dot(d,e), dot(d,n), -dot(d,c));
  } else if (mode == 1) {      // sphere, true equatorial orientation (Y = celestial north)
      v@P = R * set(d.x, d.z, -d.y);
  } else {                     // flat chart, stereographic, north up, east left, XY plane
      float k = 2*R / (1 + dot(d,c));
      v@P = set(-dot(d,e)*k, dot(d,n)*k, 0);
  }
  if (haspointattrib(0,"pscale") && inpointgroup(0,"stars",@ptnum)) f@pscale *= R;
  f@width = radians(ch("../line_width")) * R;
  ```
  → `output0`.

**Parms** (every one has `help=`; Simple folders; main action and input on top):
- Top: `reload` (button, callback `import ax_constellation; ax_constellation.rebuild(kwargs["node"])`),
  `image` (file, image filter), `clear_cache` (button → `ax_constellation.clear_cache(kwargs["node"])`).
- Folder **Output** (live): `output_mode` menu (Sphere aligned / Sphere equatorial /
  Flat chart), `sky_radius` 100, `show_lines` 1, `show_bounds` 1, `show_grid` 0,
  `show_art` 0.
- Folder **Image** (reload): `analysis_res` 512, `threshold` 0.5, `invert` 0,
  `use_alpha` 1, `close_radius` 2, `min_area` 0.002, `group_mode` menu (By proximity /
  Whole image), `group_distance` 0.03.
- Folder **Figure** (reload): `simplify` 0.04, `min_spacing` 0.06, `prune_spurs` 0.06,
  `max_stars` 18, `bright_mag` 0.5, `faint_mag` 4.5, `seed` 0.
- Folder **Sky** (reload): `ra_center` 5.5 (hours), `dec_center` 10, `fov` 40,
  `limit_mag` 6.5, `density_scale` 1, `bv_mean` 0.65, `bv_spread` 0.45, `bayer_limit` 5.0,
  `boundary_cell` 2.0, `boundary_margin` 1, `boundary_smooth` 1.
- Folder **Display** (live): `display_limit` 6.5, `star_size` 0.35 (deg), `size_gamma` 1,
  `color_amount` 1, `line_gap` 1.5, `line_gap_min` 0.3 (deg), `line_width` 0.05 (deg),
  `grid_ra_step` 1 (h), `grid_dec_step` 10.

OnCreated (Python): `node.setColor(hou.Color((0.145, 0.667, 0.557)))`. `setIcon("custom_hda_icon")`.
Tools.shelf submenu `AX`. Help per CLAUDE.md: header with `#icon: custom_hda_icon`, a
one-line summary, an Overview that explains the conventions list from Context (honestly:
lines are a convention, boundaries IAU-style, synthetic catalog), plus `@parameters`. Run
the `avoid-ai-writing` skill (technical voice) on the Help prose and the tooltips before you
write them in.

## Step 7 — Tests `tests/test_ax_constellation.py` (no hou; numpy + PIL)
Add `python3.13libs` to `sys.path` like the existing tests do (check
`tests/test_ax_asset_library.py` for the pattern).
- `thin` of a filled 40×10 rectangle is 1 px wide and connected.
- `skeleton_graph` of a thick drawn "T" (PIL `ImageDraw.line` width 6) → 3 end nodes,
  1 junction; "X" → 4 ends, 1 junction.
- `figure_from_skeleton` respects `max_stars`; there are no self-links.
- `sample_mags`: of 20,000 samples in [0,6], fraction with m<5 ≈ 10^(−0.48) (±0.02).
- `bayer_letters([3.0, 1.0, 2.0])` == `["γ", "α", "β"]`.
- Projection round-trip `vec_to_image(image_to_vec(x,y))` ≈ (x,y). Image +x lies at lower
  RA (west) than the centre; image +y at higher Dec.
- `iau_boundaries` on two constellations: every edge has constant RA or constant Dec
  across its points (within 1e−6), and at least one edge separates labels 0 and 1.
- `generate` on a synthetic image with two separate blobs → `constellation_count` == 2,
  every figure star mag within [bright, faint], and exactly one star per constellation
  with mag == bright_mag.

## Verification
1. `hython -m unittest tests.test_ax_constellation` (and with plain python3 + numpy/PIL).
2. hython smoke script (scratchpad): create the HDA in `/obj/geo`, set `image` to the
   user's example image (`1.6.1.jpg`), and press Reload via `parm("reload").pressButton()`. Check:
   3–6 constellations (2 figures + fire + grass groups), each with ≤18 figure stars, a few
   hundred field stars, boundary prims present, no warnings for the figures. Cycle all 3
   `output_mode` values without errors.
3. Render a flat-chart view (`output_mode`=2) to PNG in the scratchpad and look at it: the
   figures must appear unmirrored (the person holding the bowl on the left), the lines must
   stop short of the stars, and star colours must range from blue-white to orange.
4. Diff the DialogScript/Help after the build. Run `codemap update --all`.
5. Report the changed files and how each step was checked.

## Files
- New: `python3.13libs/ax_constellation/{__init__,image,graph,astro,build}.py`,
  `otls/AX_constellation.hdalc`, `tests/test_ax_constellation.py`.
- Reuse: `_parm`/`_report_warnings` pattern from `scripts/python/sampleColorFromImageHDA.py`.
