# AX Constellation (VEX) — image → astronomically plausible constellation

## Context
The user wants a Houdini setup that turns a silhouette image (example: cave-painting style
figures, dark chalky ink on white; the shapes are two people, a fire and grass tufts) into
constellations that follow established astronomical conventions. An earlier plan did the
image analysis and geometry building in Python. The user rejected it because Python is slow
at generating geometry, and it is kept as `PLAN_a.md` for reference. This plan does all of the
image analysis and geometry in native SOPs and VEX inside the HDA, with **no external Python
module**. Per CLAUDE.md, VEX tools live as wrangles inside the HDA. Houdini caches each SOP's
output, so changing a display parm only recooks the cheap display wrangles at the end. The
image analysis recooks only when an image or analysis parm changes.

### Conventions the tool follows (also go into the Help)
- **Magnitudes (Pogson):** flux ∝ 10^(−0.4 m). Disk radius ∝ 10^(−0.2·γ·(m − m_bright))
  (γ=1 → disk area ∝ flux, as in printed atlases).
- **Star counts:** whole-sky N(<m) ≈ 10^(0.48·m + 0.84) (≈9,000 at m=6.5). All magnitude
  sampling uses p(m) ∝ 10^(0.48·m), with inverse CDF
  `m = log10(10^(k·m0) + r·(10^(k·m1) − 10^(k·m0)))/k`, k=0.48.
- **Figure stars:** stick figures are a convention (Rey / Sky & Telescope / Stellarium), not
  an IAU standard. They use 5–20 stars of mag ~0.5–4.5, are mostly tree-like, have stars
  as their only vertices, and their lines stop short of the star disks.
- **Colour:** B−V → T = 4600·(1/(0.92·BV+1.7) + 1/(0.92·BV+0.62)) (Ballesteros 2012) →
  blackbody colour.
- **Bayer:** Greek letters by brightness inside each constellation, then Latin a–z.
- **Boundaries (IAU 1930, Delporte):** the regions tile the sky, and their edges run only
  along constant RA or constant Dec. Each RA/Dec cell goes to the nearest constellation.
- **Orientation:** north up, east left (the sky seen from inside). Image +x → west, image
  +y → north, so the figure reads unmirrored.

## Decisions
- Single HDA `otls/AX_constellation.hdalc`, SOP, label `AX Constellation`. It generates
  geometry, so colour `(0.145, 0.667, 0.557)`, icon `custom_hda_icon`, submenu `AX`. No
  inputs.
- No Python module, no Python SOP. The only Python is OnCreated (colour) and the Reload
  button's one-line callback, which CLAUDE.md requires for geometry-generating HDAs (Step 8).
- Image → 2D volume (Volume SOP + Volume Wrangle with `colormap`). The skeleton comes from
  Zhang–Suen thinning in Volume Wrangles inside a feedback For-Each loop. Graph building,
  figure simplification and the astronomy run in Detail/Point/Prim wrangles.
- Each separate shape becomes a constellation, and shapes whose bounding boxes come within
  `group_distance` merge (grass strokes). A menu switches to "whole image = one".
- The astronomy frame is the same as in `PLAN_a.md`. Unit vector
  `d = (cos δ cos α, cos δ sin α, sin δ)`. Centre frame: c = d(α0,δ0),
  e = (−sin α0, cos α0, 0), n = (−sin δ0 cos α0, −sin δ0 sin α0, cos δ0).
  Image → sky (gnomonic): s = 2·tan(fov/2), `d = normalize(c − x·s·e + y·s·n)` with x, y in
  [−0.5, 0.5] of the longest side.

Branch: `claude/houdini-constellation-generator-9j06k5`.

## Step 1 — Shared VEX header (inside the HDA, not on disk)
Add an HDA section `constellation.h`
(`definition.addSection("constellation.h", text)`). Every wrangle that uses it starts with
`#include "opdef:..?constellation.h"`. If that include path does not resolve from a
wrangle inside the HDA in Houdini 22, stop and report it; don't paste copies instead.
Functions:
- `vector sky_frame_c/e/n(float ra0_deg, dec0_deg)`: the three vectors above.
- `vector img_to_dir(float x, y, fov_deg; vector c, e, n)`: gnomonic, fov clamped
  to [1, 120].
- `vector2 dir_to_img(vector d; float fov_deg; vector c, e, n)`: inverse
  (t = d/dot(d,c); x = −dot(t,e)/s, y = dot(t,n)/s). Returns {1e9,1e9} when dot(d,c) ≤ 0.
- `float sample_mag(float r, m0, m1)`: the inverse CDF above.
- `float gauss(float r1, r2)`: Box–Muller.
- `float bv_to_temp(float bv)`, `float star_radius(float mag, m0, size_deg, gamma)`
  = radians(size_deg)·10^(−0.2·gamma·(mag−m0)).
- `string bayer(int rank)`: an array of 24 Greek letters, then "a".."z", then "".
- `vector sky_to_P(vector d; int mode; float R; vector c, e, n)`: mode 0 = sphere aligned
  `R·(−d·e, d·n, −d·c)`. Mode 1 = sphere equatorial `R·(d.x, d.z, −d.y)`. Mode 2 =
  stereographic chart `k=2R/(1+d·c)`, `(−d·e·k, d·n·k, 0)`.

## Step 2 — Image → ink volume
Nodes in order (names exact):
1. `image_info` (Attribute Wrangle, Run Over Detail, no input). Gets
   `teximport(chs("../image"), "texture:resolution", res)` and writes detail
   `img_w`, `img_h`. It also writes `vol_w`/`vol_h` = image size scaled so the longest side =
   `ch("../analysis_res")` (ints, ≥8), plus `aspect_x = img_w/L`, `aspect_y = img_h/L`
   with L = max(img_w, img_h). If the resolution reads 0, call `error("Image not found: ...")`.
2. `ink_volume` (Volume SOP). Name `ink`, 2D (Z division 1). The resolution expressions
   read `detail("../image_info","vol_w",0)` / `vol_h`. Size = `aspect_x`, `aspect_y`, one
   voxel deep, centred at the origin.
3. `sample_ink` (Volume Wrangle): `u = @P.x/aspect_x + 0.5`, `v = @P.y/aspect_y + 0.5`.
   Read the colour with `vector4 c = colormap(chs("../image"), u, v)`. If
   `chi("../use_alpha")` is on and the alpha is below 1 anywhere, ink = c.a; otherwise ink
   = luminance < `ch("../threshold")` (`chi("../invert")` flips it). Write `@ink` as 0/1.
   Check that v=0 is the image bottom: the figures must come out upright.
4. `close_ink` (Volume Blur, radius `ch("../close_radius")` voxels) → `rethreshold`
   (Volume Wrangle: `@ink = @ink > 0.5`). This fills the chalk speckles.
5. `contour` (Convert Volume SOP on `rethreshold`, iso 0.5), used later as the edge cloud
   for thickness.

## Step 3 — Zhang–Suen thinning (feedback loop)
`thin_begin` (Block Begin, Fetch Feedback) → `thin_a` → `thin_b` → `thin_count` → `thin_end`
(Block End, Gather Method Feedback, Iterations = `ch("../analysis_res")`, Stop Condition =
`detail("../thin_count","removed",0) == 0`. Check the expression path from inside the
block in Houdini 22).
- `thin_a` / `thin_b` (Volume Wrangles, both read neighbours from input 0 with
  `volumeindex(0, "ink", set(@ix+dx, @iy+dy, 0))`, treating out-of-range voxels as 0).
  P2=N(iy+1), P3=NE, P4=E, P5=SE, P6=S, P7=SW, P8=W, P9=NW (note the +y is up in the
  volume). B = sum, A = number of 0→1 transitions around P2..P9,P2. Remove (set `@ink=0`,
  `@removed=1`) when ink, 2≤B≤6 and A==1, and for `thin_a` P2·P4·P6==0 and P4·P6·P8==0,
  for `thin_b` P2·P4·P8==0 and P2·P6·P8==0. Otherwise `@removed=0`. Create the `removed`
  volume once, before the loop, in `rethreshold` (`f@removed = 0`).
- `thin_count` (Volume Reduce, sum of `removed` → detail `removed`; sum both passes. If the
  reduce only sees `thin_b`'s values, have `thin_b` write `@removed = max(removed from
  input, own)`).

## Step 4 — Skeleton → curve graph
1. `skel_points` (Detail Wrangle, input 0 = loop output, input 1 = `contour`). Two loops
   over ix, iy using `volumeindex`:
   - Pass 1: one point per skeleton voxel (P = voxel centre from `volumeindexpos`), with
     int attribs `ix`, `iy`. Keep a `map[] = ix + iy·W → ptnum` (−1 otherwise).
   - Pass 2: for each skeleton voxel, add a 2-point polyline to the E and N neighbours.
     Also add one to NE/NW, but only if both orthogonal cells shared with that diagonal are
     empty (this avoids triangles). Then remove the volume prim (`removeprim(0,0,1)`).
2. `thickness` (Point Wrangle, input 1 = `contour`):
   `f@thick = distance(@P, point(1,"P",nearpoint(1,@P)))`.
3. `join_1` (PolyPath): curves now break at ends and junctions.
4. `prune` (Primitive Wrangle): if either end point has `neighbourcount == 1` and the prim
   length (sum of segment lengths) < `ch("../prune_spurs")`·(image diagonal in world units,
   = length(set(aspect_x,aspect_y))), `removeprim(0,@primnum,1)`.
5. `join_2` (PolyPath), then `clean_1` (Clean, remove unused points), then `shapes`
   (Connectivity, primitive attrib `shape`).

## Step 5 — `build_figures` (Detail Wrangle, input 0 = `shapes`)
Everything uses arrays. The output replaces the input geometry: build new points and prims,
then `removeprim` and `removepoint` all the old ones at the end.
1. **Shapes and groups:** per `shape`, compute the bbox from prim points. Drop shapes whose
   bbox diagonal < `ch("../min_size")`·image diagonal. `group_mode` 0: union-find shapes
   whose bboxes, grown by `group_distance`·image diagonal, overlap. 1: one group. The
   group index (0..k−1, in order of first appearance) is the **constellation**.
2. **Candidate stars:** per curve prim, collect its point list. Run RDP with tolerance
   eps = `simplify`·(that constellation's bbox diagonal), iteratively with an index stack.
   The curve's end points get role 2 (junction) if neighbourcount ≥3, else 1 (end). Kept
   interior points get role 0 (bend). Record links between consecutive kept points. Dedup
   points that are shared between curves by their old ptnum.
3. **Importance:** 2·[junction] + 1.5·[end] + 0.5·[bend] + thick/max_thick(constellation).
4. **Merge:** union-find candidates of the same constellation closer than
   `min_spacing`·diagonal. The representative is the most important member. Remap links,
   then drop self-links and duplicates.
5. **Max stars:** while count > `max_stars`, remove the least important degree-2 star and
   join its two neighbours with a link. If there is none, remove the least important
   degree-1 star and its link. Repeat until ≤ max_stars.
6. **Output:** for each star, add a point with P = image-plane position, `constellation`,
   `importance`, `role`, `kind`=1. For each link, add a 2-point polyline (sharing those
   points) in prim group `figure_lines`, with prim int `constellation`. Detail int
   `constellation_count`.
   If no constellation survives: `error("No shapes found: check threshold / invert / min size")`.

## Step 6 — Sky catalog
1. `to_sky` (Detail Wrangle on `build_figures`). Write detail attribs `ra0` =
   `ch("../ra_center")`·15, `dec0`, `fov`, `bright_mag`, vectors `center_dir`, `east`,
   `north`. For each star point, image x = P.x (already in [−0.5,0.5]·aspect), y = P.y,
   then `v@dir = img_to_dir(...)`, `ra`, `dec`, and `P = dir`. Per constellation:
   collect stars, draw `n` mags with `sample_mag(rand(seed·…), bright_mag, faint_mag)`,
   sort ascending and set the first = bright_mag. Assign them by importance rank, most
   important = brightest. `bv = clamp(bv_mean + bv_spread·gauss(...), −0.33, 2.0)`. Use
   `rand(set(ptnum, seed, salt))` for all randomness.
2. `field_stars` (Detail Wrangle, input 0 = `to_sky`, input 1 = `to_sky`).
   Density = `density_scale`·10^(0.48·limit_mag + 0.84)/41253 per deg². Cap half-angle θ =
   atan((s/2)·length(set(aspect_x, aspect_y))). Cap area = 2π(1−cos θ)(180/π)². N =
   rint(density·area). Sample z uniform in [cos θ, 1] and φ in [0, 2π) in the (c,e,n)
   frame. Keep a sample only if `dir_to_img` is inside the image rect and
   `nearpoint(1, d, radians(0.4))` finds no figure star (P = dir there). Give each kept
   star `kind`=0, `mag = sample_mag(r, −1.5, limit_mag)`, `bv` as above, and
   `constellation` = −1 for now.
3. `boundaries` (Detail Wrangle, input 0 = `field_stars`, input 1 = `to_sky` figure stars).
   - Grid: Dec/RA ranges come from 16 samples per image edge (RA taken relative to α0,
     wrapped to (−180,180]), padded by `boundary_margin` cells. dDec =
     `boundary_cell`, dRA = min(boundary_cell/max(cos δ0,0.1), 30).
   - Label = −1 if the cell centre is outside the image rect or behind. Otherwise
     `point(1,"constellation", nearpoint(1, d))` (the chord distance on unit vectors has the
     same order as angle).
   - If `boundary_smooth`: one 3×3 majority pass over cells ≥0.
   - Emit edges where neighbouring labels differ (outside the grid = −1); skip −1|−1, and
     skip −1|x when `show_outer` is 0. Constant-RA edges and constant-Dec edges get points
     every ≤0.25° in Dec/RA. Each edge becomes a polyline in prim group `boundaries` with
     prim ints `const_a`, `const_b`, and points with `dir`, P=dir, `kind`=3.
   - Store the grid on the detail (`cell_labels` int array, `grid_ra0`, `grid_dec0`,
     `grid_dra`, `grid_ddec`, `grid_nra`, `grid_ndec`).
4. `field_const` (Point Wrangle, group `@kind==0`): look up the cell of `dir` in the detail
   grid and set `constellation`.
5. `bayer` (Detail Wrangle): per constellation, take the stars (kind 0/1) with mag ≤
   `bayer_limit`, `argsort` them by mag and set `s@bayer = bayer(rank)`.
6. `art_grid` (Grid SOP, 32×32, size `aspect_x`×`aspect_y`, XY plane) → `art_sky` (Point
   Wrangle, input 1 = `to_sky` for its detail): `v@uv = set(P.x/aspect_x+0.5,
   P.y/aspect_y+0.5, 0)`, `v@dir = img_to_dir(P.x, P.y, ...)`, `P = dir`, `kind` 4, then
   prim group `figure_art`. Copy the detail attribs from input 1 (Attribute Copy, detail,
   or read them with `detail(1, ...)` in `project`; pick one and use it consistently).
7. `catalog` (Merge of `bayer` and `art_sky`). This is the cached end of the analysis.

## Step 7 — Display (live; same VEX as `PLAN_a.md` Step 6)
From `catalog`: `blast_stars` (keep `@kind<2` points, delete prims) → `star_look`. Lines:
`blast_lines` (keep `figure_lines`) → `line_build` (great-circle slerp, gaps from
`star_radius`). Boundaries: `blast_bounds` → `polypath_bounds`. Grid: `blast_all` →
`graticule`. Art: `blast_art`. Each optional stream goes into a Switch with an empty Null
on input 1 (`1-ch("../show_x")`). Then `merge_all` → `project` (`sky_to_P` plus pscale·R,
`width`) → `output0`. Copy the `star_look`, `line_build`, `graticule` and `project` specs
from `PLAN_a.md` Step 6, swapping the inline maths for the header functions. Keep the
`blackbody` check: 3000 K must look orange and 20000 K blue-white. If `blackbody` already
returns RGB, drop `xyztorgb`.

## Step 8 — HDA build, parms, Reload
First-build hython script in the scratchpad, per CLAUDE.md "First build" (subnet in
`/obj/geo`, `createDigitalAsset`, `setParmTemplateGroup`, `setIcon("custom_hda_icon")`,
OnCreated with `node.setColor(hou.Color((0.145, 0.667, 0.557)))` +
`OnCreated/IsPython`, Help, and the `constellation.h` section). Tools.shelf submenu `AX`.

**Reload button** (`reload`): the callback is a 2-statement Python script:
`hou.hscript("texcache -c"); kwargs["node"].node("sample_ink").cook(force=True)`. First
run `hou.hscript("help texcache")` in hython to confirm the flag that clears the texture
cache. If there is none, stop and report. It must re-read an image that changed on disk
under the same path (test it: overwrite the file, press Reload, and the result changes).

**Parms** (all `help=`, Simple folders; same names and defaults as `PLAN_a.md` Step 6 unless listed):
- Top: `reload`, `image` (file, image).
- **Output**: `output_mode` (Sphere aligned / Sphere equatorial / Flat chart),
  `sky_radius` 100, `show_lines` 1, `show_bounds` 1, `show_outer` 1, `show_grid` 0,
  `show_art` 0.
- **Image**: `analysis_res` 256 (performance: thinning cost grows with res²·iterations),
  `threshold` 0.5, `invert` 0, `use_alpha` 1, `close_radius` 1.5, `min_size` 0.05,
  `group_mode`, `group_distance` 0.03.
- **Figure**: `simplify` 0.04, `min_spacing` 0.06, `prune_spurs` 0.06, `max_stars` 18,
  `bright_mag` 0.5, `faint_mag` 4.5, `seed` 0.
- **Sky**: `ra_center` 5.5 h, `dec_center` 10, `fov` 40, `limit_mag` 6.5, `density_scale` 1,
  `bv_mean` 0.65, `bv_spread` 0.45, `bayer_limit` 5, `boundary_cell` 2, `boundary_margin`
  1, `boundary_smooth` 1.
- **Display**: `display_limit` 6.5, `star_size` 0.35°, `size_gamma` 1, `color_amount` 1,
  `line_gap` 1.5, `line_gap_min` 0.3°, `line_width` 0.05°, `grid_ra_step` 1 h,
  `grid_dec_step` 10.

Help: write it per CLAUDE.md (header, `#icon: custom_hda_icon`, summary, an Overview
explaining the conventions list, and that lines are a convention while the catalog is
synthetic), plus `@parameters`. Run the `avoid-ai-writing` skill (technical voice) on the
Help prose and tooltips first.

## Verification
All checks run in a hython script in the scratchpad (there's no Python module, so no
unittest file):
1. **Synthetic images** (write them with PIL into the scratchpad):
   - A thick "T" gives 4 figure stars (3 ends, 1 junction) and 3 lines.
   - An "X" gives 5 stars.
   - Two separate blobs give `constellation_count` 2.
   - Every figure-star mag is in [bright, faint], exactly one per constellation equals
     `bright_mag`, and stars ≤ `max_stars`.
2. **Orientation:** for a single dot right of centre, ra < ra0. For one above centre,
   dec > dec0.
3. **Boundaries:** every boundary polyline has constant RA or constant Dec across its
   points (to 1e−4°).
4. **Counts:** with `fov` 40 and `limit_mag` 6.5, the field-star count is within ±30% of
   density·area.
5. **The user's image (`1.6.1.jpg`):**
   - 3–6 constellations and a few hundred field stars.
   - Time the cook with `hou.perfMon` or by timing `node.cook(force=True)`, at
     `analysis_res` 256 and 512, and report both.
   - Changing `star_size` must not recook `thin_end`: check `thin_end`'s cook count.
6. **Render:** render the flat chart to PNG in the scratchpad and look at it. The figures
   must be unmirrored, the lines must stop short of the stars, and the colours must range
   from blue-white to orange.
7. Check the Reload test from Step 8, diff the DialogScript and Help after the build, and
   run `codemap update --all`.
8. Report the changed files and how each step was checked.

## Files
- New: `otls/AX_constellation.hdalc`.
- No new Python modules or test files.
