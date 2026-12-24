"""External Python module for AX_constellation_scene SOP HDA.

Generates astronomically and astrologically plausible constellations from each
prehistoric scene (reusing ax_constellation.{image, graph, astro} with numpy + PIL
only), supports saved SVG presets, per-star/link manual overrides, and outputs
bulk hou.Geometry in local SVG-centered space so downstream VEX wrangles handle
placement, Pogson scaling, blackbody color, end-gap trimming, halo rings, and
live viewport image preview.
"""

import heapq
import json
import math
import os
import hou
import numpy as np
from PIL import Image, ImageFilter

from ax_constellation import astro as ax_astro
from ax_constellation import graph as ax_graph
from ax_constellation import image as ax_img

DEFAULT_MANIFEST = (
    "C:/Users/Alex/Downloads/Prehistoric_Constellations_Illustrations/"
    "houdini/scenes_manifest.json"
)

_MANIFEST_CACHE = {}
_SCENE_CACHE = {}

_BAYER_ASCII_NAMES = (
    "alp", "bet", "gam", "del", "eps", "zet", "eta", "the",
    "iot", "kap", "lam", "mu",  "nu",  "xi",  "omi", "pi",
    "rho", "sig", "tau", "ups", "phi", "chi", "psi", "ome",
)
_BAYER_FULL_NAMES = (
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi",
    "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega",
)


# -----------------------------------------------------------------------------
# Parm helpers & caches
# -----------------------------------------------------------------------------

def _parm(node, name):
    """Return parm or None so older HDA instances keep working safely."""
    if node is None:
        return None
    return node.parm(name)


def _eval_parm(node, name, default=None):
    p = _parm(node, name)
    if p is None:
        return default
    return p.eval()


def _eval_str(node, name, default=""):
    p = _parm(node, name)
    if p is None:
        return default
    return p.evalAsString()


def clear_cache():
    """Clear module-level manifest and scene analysis caches."""
    _MANIFEST_CACHE.clear()
    _SCENE_CACHE.clear()
    ax_img.clear_cache()


def load_manifest(path, force_reload=False):
    """Load and cache scenes_manifest.json by normalized path and mtime."""
    if not path:
        path = DEFAULT_MANIFEST
    path = os.path.normpath(hou.text.expandString(path))
    if not os.path.isfile(path):
        raise hou.NodeError(f"Manifest file not found: {path}")

    mtime = os.path.getmtime(path)
    cached = _MANIFEST_CACHE.get(path)
    if (not force_reload) and cached and cached[0] == mtime:
        return cached[1]

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    _MANIFEST_CACHE[path] = (mtime, data)
    return data


def get_scene_menu(node):
    """Two-line menu script callback returning (token, label) pairs."""
    path = _eval_parm(node, "manifest_path", DEFAULT_MANIFEST)
    try:
        data = load_manifest(path)
    except Exception:
        return ["scene_01_camp", "01 Camp"]
    items = []
    for scene in data.get("scenes", []):
        items.append(scene["id"])
        items.append(scene.get("label", scene["id"]))
    return items or ["scene_01_camp", "01 Camp"]


def reload_scene(node):
    """Clear caches, refresh texture cache, and force the Python SOP to recook."""
    clear_cache()
    try:
        hou.hscript("texcache -c")
    except Exception:
        pass
    if node is None:
        return
    py_sop = node.node("build_scene_geo")
    if py_sop is not None:
        py_sop.cook(force=True)
    node.cook(force=True)


def clear_overrides(node):
    """Reset star_overrides, extra_stars, and link_overrides multiparms."""
    if node is None:
        return
    for name in ("star_overrides", "extra_stars", "link_overrides"):
        p = _parm(node, name)
        if p is not None:
            p.set(0)
    py_sop = node.node("build_scene_geo")
    if py_sop is not None:
        py_sop.cook(force=True)
    node.cook(force=True)


# -----------------------------------------------------------------------------
# Tier-1 image analysis cache (numpy + PIL only)
# -----------------------------------------------------------------------------

def _dilate_bool(mask, radius):
    out = mask
    for _ in range(radius):
        g = out.copy()
        g[1:, :] |= out[:-1, :]
        g[:-1, :] |= out[1:, :]
        out = g
    for _ in range(radius):
        g = out.copy()
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g
    return out


def _detect_starburst_peaks(comb_path, analysis_res, svg_size):
    """Detect starburst cores from the combined image using PIL filters only."""
    if not comb_path or not os.path.isfile(comb_path):
        return []
    img = Image.open(comb_path).convert("L").resize((analysis_res, analysis_res), Image.LANCZOS)
    lum = np.asarray(img, dtype=np.float32)

    s_core_img = img.filter(ImageFilter.GaussianBlur(radius=2))
    s_ring_img = img.filter(ImageFilter.GaussianBlur(radius=8))
    s_core = np.asarray(s_core_img, dtype=np.float32)
    s_ring = np.asarray(s_ring_img, dtype=np.float32)
    score = s_core - 0.45 * s_ring

    # Local max filter via PIL MaxFilter on normalized uint8 score
    lo = float(score.min())
    hi = float(score.max())
    if hi - lo < 1e-3:
        return []
    score_u8 = np.clip((score - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)
    nms = np.asarray(Image.fromarray(score_u8, "L").filter(ImageFilter.MaxFilter(19)))
    core_max = np.asarray(img.filter(ImageFilter.MaxFilter(5)))

    is_peak = (score_u8 == nms) & (core_max > 225) & (score > 110.0)
    ys, xs = np.nonzero(is_peak)
    if len(ys) == 0:
        return []
    vals = score[ys, xs]
    order = np.argsort(-vals)
    top_val = float(vals[order[0]])
    scale = float(svg_size) / float(analysis_res)
    peaks = []
    for i in order:
        v = float(vals[i])
        if v < max(110.0, top_val * 0.55):
            break
        peaks.append((float(xs[i] + 0.5) * scale, float(ys[i] + 0.5) * scale, v / top_val))
    return peaks


def _analyze_scene(scene, svg_size, analysis_res=512):
    """Cached Tier-1 analysis: skeleton graph, thickness, density, starbursts."""
    illus_path = os.path.normpath(scene.get("illustration_path", ""))
    comb_path = os.path.normpath(scene.get("combined_image_path", ""))
    illus_mt = os.path.getmtime(illus_path) if os.path.isfile(illus_path) else 0.0
    comb_mt = os.path.getmtime(comb_path) if os.path.isfile(comb_path) else 0.0
    key = (scene["id"], illus_mt, comb_mt, int(analysis_res))
    cached = _SCENE_CACHE.get(key)
    if cached is not None:
        return cached

    res = int(analysis_res)
    if not os.path.isfile(illus_path):
        raise hou.NodeError(f"Illustration image not found: {illus_path}")

    img_l = Image.open(illus_path).convert("L").resize((res, res), Image.LANCZOS)
    lum = np.asarray(img_l, dtype=np.float32) / 255.0

    # Binary ink mask + light close + fill tiny holes
    ink = lum > 0.12
    ink_img = Image.fromarray((ink * 255).astype(np.uint8), "L")
    ink_img = ink_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    ink = np.asarray(ink_img) > 127
    ink = ax_img.fill_holes(ink, 24)

    # Blurred ink density field for void-fraction edge scoring
    dens_img = img_l.filter(ImageFilter.GaussianBlur(radius=6))
    ink_density = np.asarray(dens_img, dtype=np.float32) / 255.0
    dmax = float(ink_density.max())
    if dmax > 1e-6:
        ink_density = ink_density / dmax

    # Component labels (for sub-figure diagnostics)
    comp_labels, n_comps = ax_img.label_components(_dilate_bool(ink, 6), connectivity=8)

    # Thickness & Zhang-Suen skeleton
    thick = ax_img.thickness(ink)
    skel = ax_img.thin(ink)
    # Remove isolated 0-neighbour pixels so ax_graph.skeleton_graph doesn't IndexError on single-pixel specks
    if skel.any():
        sp = np.pad(skel.astype(np.uint8), 1)
        nbr_sum = (
            sp[:-2, :-2] + sp[:-2, 1:-1] + sp[:-2, 2:]
            + sp[1:-1, :-2] + sp[1:-1, 2:]
            + sp[2:, :-2] + sp[2:, 1:-1] + sp[2:, 2:]
        )
        skel = skel & (nbr_sum > 0)
    nodes, skel_edges = ax_graph.skeleton_graph(skel)

    # Bounding diagonal of the artwork in analysis pixels
    ys, xs = np.nonzero(ink)
    if len(ys) > 0:
        fig_diag_px = float(math.hypot(int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)))
        fig_bbox = (
            float(xs.min()) * svg_size / res,
            float(ys.min()) * svg_size / res,
            float(xs.max()) * svg_size / res,
            float(ys.max()) * svg_size / res,
        )
    else:
        fig_diag_px = float(res)
        fig_bbox = (0.0, 0.0, float(svg_size), float(svg_size))

    starbursts = _detect_starburst_peaks(comb_path, res, svg_size)

    result = {
        "res": res,
        "svg_size": float(svg_size),
        "ink_density": ink_density,
        "comp_labels": comp_labels,
        "n_comps": int(n_comps),
        "thick": thick,
        "nodes": nodes,
        "skel_edges": skel_edges,
        "fig_diag_px": fig_diag_px,
        "fig_bbox": fig_bbox,
        "starbursts": starbursts,
    }
    _SCENE_CACHE[key] = result
    return result


# -----------------------------------------------------------------------------
# Geometry / Graph helpers
# -----------------------------------------------------------------------------

def _ccw(ax, ay, bx, by, cx, cy):
    return (cy - ay) * (bx - ax) > (by - ay) * (cx - ax)


def _segments_intersect(pts, i, j, u, v):
    if i == u or i == v or j == u or j == v:
        return False
    ax, ay = pts[i]
    bx, by = pts[j]
    cx, cy = pts[u]
    dx, dy = pts[v]
    # Fast bbox reject
    if max(ax, bx) < min(cx, dx) or max(cx, dx) < min(ax, bx):
        return False
    if max(ay, by) < min(cy, dy) or max(cy, dy) < min(ay, by):
        return False
    return (_ccw(ax, ay, cx, cy, dx, dy) != _ccw(bx, by, cx, cy, dx, dy)) and (
        _ccw(ax, ay, bx, by, cx, cy) != _ccw(ax, ay, bx, by, dx, dy)
    )


def _angle_deg(pts, center, a, b):
    cx, cy = pts[center]
    v1x, v1y = pts[a][0] - cx, pts[a][1] - cy
    v2x, v2y = pts[b][0] - cx, pts[b][1] - cy
    n1 = math.hypot(v1x, v1y)
    n2 = math.hypot(v2x, v2y)
    if n1 < 1e-9 or n2 < 1e-9:
        return 180.0
    cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (n1 * n2)))
    return math.degrees(math.acos(cos_a))


def _angle_ok(pts, adj, i, j, min_angle_deg):
    for nb in adj[i]:
        if nb != j and _angle_deg(pts, i, j, nb) < min_angle_deg:
            return False
    for nb in adj[j]:
        if nb != i and _angle_deg(pts, j, i, nb) < min_angle_deg:
            return False
    return True


def _void_fraction(ink_density, p0, p1, svg_size, samples=16):
    h, w = ink_density.shape
    sx = (w - 1) / svg_size
    sy = (h - 1) / svg_size
    x0, y0 = p0
    x1, y1 = p1
    void_count = 0
    for k in range(samples):
        t = (k + 0.5) / float(samples)
        px = int(round(max(0.0, min(w - 1.0, (x0 + (x1 - x0) * t) * sx))))
        py = int(round(max(0.0, min(h - 1.0, (y0 + (y1 - y0) * t) * sy))))
        if ink_density[py, px] < 0.08:
            void_count += 1
    return float(void_count) / float(samples)


def _poly_area_perimeter(pts, cycle):
    m = len(cycle)
    area2 = 0.0
    perim = 0.0
    for k in range(m):
        x0, y0 = pts[cycle[k]]
        x1, y1 = pts[cycle[(k + 1) % m]]
        area2 += x0 * y1 - x1 * y0
        perim += math.hypot(x1 - x0, y1 - y0)
    return 0.5 * abs(area2), perim


def _shortest_path(adj, start, goal, max_hops=5):
    """BFS shortest path returning list of vertex indices or None."""
    if start == goal:
        return [start]
    prev = {start: None}
    frontier = [start]
    for _ in range(max_hops):
        nxt = []
        for u in frontier:
            for v in adj[u]:
                if v in prev:
                    continue
                prev[v] = u
                if v == goal:
                    path = [v]
                    cur = u
                    while cur is not None:
                        path.append(cur)
                        cur = prev[cur]
                    path.reverse()
                    return path
                nxt.append(v)
        frontier = nxt
        if not frontier:
            break
    return None


def _bayer_ascii(letter):
    if not letter:
        return ""
    if letter in ax_astro.GREEK:
        idx = ax_astro.GREEK.index(letter)
        return _BAYER_ASCII_NAMES[idx] if idx < len(_BAYER_ASCII_NAMES) else letter
    return letter


def _match_star_target(target_str, stars):
    """Match 1-based index ('1', 's1'), Greek Bayer ('α'), or ASCII name ('alpha', 'alp')."""
    t = (target_str or "").strip()
    if not t:
        return None
    tl = t.lower()
    # Direct star name match
    for i, st in enumerate(stars):
        if st["name"].lower() == tl:
            return i
    # 1-based integer index ('1' or 's1')
    num_str = tl[1:] if tl.startswith("s") and tl[1:].isdigit() else tl
    if num_str.isdigit():
        idx = int(num_str) - 1
        if 0 <= idx < len(stars):
            return idx
    # Greek glyph match
    for i, st in enumerate(stars):
        if st["bayer"] == t:
            return i
    # Full/short English Greek name match
    greek_char = None
    if tl in _BAYER_FULL_NAMES:
        greek_char = ax_astro.GREEK[_BAYER_FULL_NAMES.index(tl)]
    elif tl in _BAYER_ASCII_NAMES:
        greek_char = ax_astro.GREEK[_BAYER_ASCII_NAMES.index(tl)]
    if greek_char is not None:
        for i, st in enumerate(stars):
            if st["bayer"] == greek_char:
                return i
    # Single Latin Bayer letter match
    if len(t) == 1:
        for i, st in enumerate(stars):
            if st["bayer"].lower() == tl:
                return i
    return None


# -----------------------------------------------------------------------------
# Star extraction & topology builders
# -----------------------------------------------------------------------------

def _extract_procedural_stars(analysis, simplify, min_spacing, prune_spurs, max_stars):
    """Extract structural anchor stars from skeleton + fused starburst peaks."""
    res = analysis["res"]
    svg_size = analysis["svg_size"]
    to_svg = svg_size / float(res)
    diag_px = max(16.0, analysis["fig_diag_px"])
    thick = analysis["thick"]
    tmax = float(thick.max()) if thick.size and thick.max() > 0 else 1.0

    eps_px = max(1.0, simplify * diag_px)
    min_sp_px = max(2.0, min_spacing * diag_px)
    min_sp_svg = min_sp_px * to_svg
    spur_px = max(0.0, prune_spurs * diag_px)

    nodes, edges = ax_graph.prune_spurs(analysis["nodes"], analysis["skel_edges"], spur_px)
    candidates = []
    if edges:
        deg = [0] * len(nodes)
        for i, j, _ in edges:
            deg[i] += 1
            deg[j] += 1
        for n_idx in range(len(nodes)):
            if deg[n_idx] <= 0:
                continue
            r, c = nodes[n_idx]["rc"]
            role = 2 if deg[n_idx] >= 3 else (1 if deg[n_idx] == 1 else 0)
            norm_t = float(thick[r, c]) / tmax
            imp = (2.2 if role == 2 else (1.6 if role == 1 else 0.7)) + 1.5 * norm_t
            candidates.append({
                "cx": (float(c) + 0.5) * to_svg,
                "cy": (float(r) + 0.5) * to_svg,
                "role": role,
                "imp": imp,
                "boost": 0.0,
            })
        for _, _, path in edges:
            keep = ax_graph.rdp(path, eps_px)
            for k in keep[1:-1]:
                r, c = path[k]
                norm_t = float(thick[r, c]) / tmax
                candidates.append({
                    "cx": (float(c) + 0.5) * to_svg,
                    "cy": (float(r) + 0.5) * to_svg,
                    "role": 0,
                    "imp": 0.7 + 1.5 * norm_t,
                    "boost": 0.0,
                })

    # Fuse with detected starburst peaks (snap nearby + inject uncovered landmarks)
    snap_r = 0.6 * min_sp_svg
    for px, py, strength in analysis["starbursts"]:
        best_i = -1
        best_d = 1e9
        for i, cand in enumerate(candidates):
            d = math.hypot(cand["cx"] - px, cand["cy"] - py)
            if d < best_d:
                best_d = d
                best_i = i
        if best_i >= 0 and best_d <= snap_r:
            c = candidates[best_i]
            blend = 0.65 * strength
            c["cx"] = c["cx"] * (1.0 - blend) + px * blend
            c["cy"] = c["cy"] * (1.0 - blend) + py * blend
            c["boost"] = max(c["boost"], strength)
            c["imp"] += 1.2 * strength
        elif best_d > min_sp_svg:
            candidates.append({
                "cx": px,
                "cy": py,
                "role": 1,
                "imp": 1.6 + 1.2 * strength,
                "boost": strength,
            })

    if not candidates:
        return []

    # Greedy Poisson-disc merge keeping highest-importance star in each cluster
    order = sorted(range(len(candidates)), key=lambda i: -candidates[i]["imp"])
    kept = []
    for i in order:
        ci = candidates[i]
        too_close = False
        for kj in kept:
            if math.hypot(ci["cx"] - kj["cx"], ci["cy"] - kj["cy"]) < min_sp_svg:
                too_close = True
                break
        if not too_close:
            kept.append(ci)

    # Trim to max_stars: drop lowest-importance bends (role==0) first so ends & junctions survive
    if len(kept) > max_stars:
        kept.sort(key=lambda s: (0 if s["role"] == 0 else 1, s["imp"]))
        kept = kept[len(kept) - max_stars:]

    # Sort back by descending importance for stable naming
    kept.sort(key=lambda s: -s["imp"])
    stars = []
    for i, s in enumerate(kept, 1):
        stars.append({
            "name": f"s{i}",
            "cx": float(s["cx"]),
            "cy": float(s["cy"]),
            "r": 6.5,
            "role": int(s["role"]),
            "imp": float(s["imp"]),
        })
    return stars


def _build_astro_topology(
    stars,
    analysis,
    topo_mode,
    core_loops,
    void_penalty,
    max_branches,
    min_bend_angle,
    bridge_subfigures,
    max_link_dist,
    manifest_lines=None,
):
    """Build stick-figure edges matching sky-atlas conventions (0 crossings)."""
    n = len(stars)
    if n < 2:
        return []
    pts = [(s["cx"], s["cy"]) for s in stars]
    svg_size = analysis["svg_size"]
    ink_density = analysis["ink_density"]
    fig_diag = max(
        64.0,
        math.hypot(
            max(p[0] for p in pts) - min(p[0] for p in pts),
            max(p[1] for p in pts) - min(p[1] for p in pts),
        ),
    )

    # Mode 3: Saved SVG Edges (when matched to stars)
    if topo_mode == 3 and manifest_lines:
        edges = []
        seen = set()
        for ln in manifest_lines:
            p0 = (float(ln["x1"]), float(ln["y1"]))
            p1 = (float(ln["x2"]), float(ln["y2"]))
            a = min(range(n), key=lambda k: math.hypot(pts[k][0] - p0[0], pts[k][1] - p0[1]))
            b = min(range(n), key=lambda k: math.hypot(pts[k][0] - p1[0], pts[k][1] - p1[1]))
            key = (min(a, b), max(a, b))
            if a != b and key not in seen:
                seen.add(key)
                edges.append((
                    key[0], key[1],
                    float(ln.get("stroke_width", 2.0)),
                    float(ln.get("stroke_opacity", 0.7)),
                    ln.get("name", f"e{len(edges) + 1}"),
                ))
        return edges

    # Precompute candidate pairs
    max_dist_px = max_link_dist * fig_diag
    pair_info = []
    pair_void = {}
    pair_dist = {}
    for i in range(n):
        for j in range(i + 1, n):
            d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
            v = _void_fraction(ink_density, pts[i], pts[j], svg_size)
            pair_void[(i, j)] = v
            pair_dist[(i, j)] = d
            cost = d * (1.0 + void_penalty * (v * v))
            pair_info.append((cost, d, v, i, j))
    pair_info.sort(key=lambda t: t[0])

    # Mode 2: Proximity Web
    if topo_mode == 2:
        accepted = []
        for _, d, _, i, j in pair_info:
            if d > max_dist_px:
                continue
            if any(_segments_intersect(pts, i, j, u, v) for u, v in accepted):
                continue
            accepted.append((i, j))
        return [(a, b, 2.0, 0.7, f"e{k + 1}") for k, (a, b) in enumerate(accepted)]

    # Mode 0 (Astrological: Core Loops + Limbs) or Mode 1 (Pure Tree)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    adj = [set() for _ in range(n)]
    accepted = []
    accepted_set = set()

    def can_add(i, j, enforce_deg_angle=True, min_ang=None):
        if (min(i, j), max(i, j)) in accepted_set:
            return False
        if enforce_deg_angle:
            if len(adj[i]) >= max_branches or len(adj[j]) >= max_branches:
                return False
            ang_lim = min_bend_angle if min_ang is None else min_ang
            if not _angle_ok(pts, adj, i, j, ang_lim):
                return False
        if any(_segments_intersect(pts, i, j, u, v) for u, v in accepted):
            return False
        return True

    def add_edge(i, j):
        key = (min(i, j), max(i, j))
        accepted.append(key)
        accepted_set.add(key)
        adj[i].add(j)
        adj[j].add(i)
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj

    # Pass 1: Ink-guided planar degree-capped backbone
    for _, d, v, i, j in pair_info:
        if find(i) == find(j):
            continue
        if (not bridge_subfigures) and d > max_dist_px and v > 0.65:
            continue
        if can_add(i, j, enforce_deg_angle=True):
            add_edge(i, j)

    # Pass 2: If bridge_subfigures is ON, relax degree/angle caps to join remaining components
    if bridge_subfigures:
        for _, d, v, i, j in pair_info:
            if find(i) == find(j):
                continue
            if can_add(i, j, enforce_deg_angle=False):
                add_edge(i, j)

    # Pass 3: Core loops (closed 3..6-edge polygons over dense figure mass)
    num_loops = max(0, int(core_loops)) if topo_mode == 0 else 0
    if num_loops > 0:
        loop_candidates = []
        ang_loop = max(32.0, min_bend_angle)
        for _, d, v, i, j in pair_info:
            if v >= 0.45:
                continue
            if (min(i, j), max(i, j)) in accepted_set:
                continue
            if find(i) != find(j):
                continue
            if not can_add(i, j, enforce_deg_angle=True, min_ang=ang_loop):
                continue
            path = _shortest_path(adj, i, j, max_hops=5)
            if path is None or len(path) < 3 or len(path) > 6:
                continue
            area, perim = _poly_area_perimeter(pts, path)
            if perim < 1e-6:
                continue
            roundness = (area / (perim * perim)) * (1.0 - v)
            if roundness < 0.015:
                continue
            loop_edges = {(min(path[k], path[(k + 1) % len(path)]),
                           max(path[k], path[(k + 1) % len(path)]))
                          for k in range(len(path))}
            loop_candidates.append((roundness, i, j, loop_edges))

        loop_candidates.sort(key=lambda t: -t[0])
        used_loop_edges = set()
        added_loops = 0
        for _, i, j, loop_edges in loop_candidates:
            if added_loops >= num_loops:
                break
            if loop_edges & used_loop_edges:
                continue
            if not can_add(i, j, enforce_deg_angle=True, min_ang=ang_loop):
                continue
            add_edge(i, j)
            used_loop_edges |= loop_edges
            added_loops += 1

    return [(a, b, 2.0, 0.7, f"e{k + 1}") for k, (a, b) in enumerate(accepted)]


def _point_to_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


# -----------------------------------------------------------------------------
# Main Python SOP cook
# -----------------------------------------------------------------------------

def cook_scene_sop(sop_node):
    """Build local-space constellation geometry inside the build_scene_geo Python SOP."""
    geo = sop_node.geometry()
    geo.clear()

    hda = sop_node.parent()
    manifest_path = _eval_parm(hda, "manifest_path", DEFAULT_MANIFEST)
    scene_id = _eval_str(hda, "scene", "scene_01_camp")
    star_mode = int(_eval_parm(hda, "star_mode", 0))  # 0=Procedural, 1=Saved SVG
    world_scale = float(_eval_parm(hda, "world_scale", 10.0))

    # Structural / astrological parms
    analysis_res = 512
    max_stars = max(3, int(_eval_parm(hda, "max_stars", 14)))
    min_spacing = float(_eval_parm(hda, "min_spacing", 0.065))
    simplify = float(_eval_parm(hda, "simplify", 0.035))
    prune_spurs = float(_eval_parm(hda, "prune_spurs", 0.05))
    sky_drift = float(_eval_parm(hda, "sky_drift", 0.03))
    radial_spread = float(_eval_parm(hda, "radial_spread", 1.0))
    seed = int(_eval_parm(hda, "seed", 0))

    topo_mode = int(_eval_parm(hda, "topo_mode", 0))
    core_loops = int(_eval_parm(hda, "core_loops", 1))
    void_penalty = float(_eval_parm(hda, "void_penalty", 3.5))
    max_branches = max(1, int(_eval_parm(hda, "max_branches", 3)))
    min_bend_angle = float(_eval_parm(hda, "min_bend_angle", 28.0))
    bridge_subfigures = bool(_eval_parm(hda, "bridge_subfigures", 0))
    max_link_dist = float(_eval_parm(hda, "max_link_dist", 0.45))

    bright_mag = float(_eval_parm(hda, "bright_mag", 0.5))
    faint_mag = max(bright_mag + 0.1, float(_eval_parm(hda, "faint_mag", 4.2)))
    bv_mean = float(_eval_parm(hda, "bv_mean", 0.45))
    bv_spread = max(0.0, float(_eval_parm(hda, "bv_spread", 0.5)))

    show_field = bool(_eval_parm(hda, "show_field_stars", 0))
    field_density = max(0.0, float(_eval_parm(hda, "field_density", 1.0)))
    limit_mag = max(faint_mag, float(_eval_parm(hda, "limit_mag", 6.0)))

    data = load_manifest(manifest_path)
    canvas_size = float(data.get("canvas_size", 4400.0))
    svg_size = float(data.get("svg_size", 2048.0))
    unit_base = max(1e-6, world_scale / canvas_size)

    scene = None
    for s in data.get("scenes", []):
        if s["id"] == scene_id:
            scene = s
            break
    if scene is None:
        if hda is not None:
            hda.addWarning(f"Scene '{scene_id}' not found in manifest; falling back to first scene.")
        scenes = data.get("scenes", [])
        if not scenes:
            raise hou.NodeError("Manifest contains no scenes.")
        scene = scenes[0]

    placement = scene["placement"]
    crop_cx = float(placement["crop_cx"])
    crop_cy = float(placement["crop_cy"])
    scene_idx = int(scene.get("index", 1))
    rng = np.random.default_rng(seed + scene_idx * 997)

    # Always prepare Tier-1 analysis (fast cached) so ink-guided topology works in both modes
    analysis = _analyze_scene(scene, svg_size, analysis_res=analysis_res)

    # 1. Build base figure stars
    if star_mode == 1:
        # Saved SVG preset
        stars = []
        for i, st in enumerate(scene.get("stars", []), 1):
            r = float(st.get("r", 6.0))
            stars.append({
                "name": st.get("name", f"s{i}"),
                "cx": float(st["cx"]),
                "cy": float(st["cy"]),
                "r": r,
                "role": 2 if i == 1 else 1,
                "imp": r,
            })
    else:
        stars = _extract_procedural_stars(analysis, simplify, min_spacing, prune_spurs, max_stars)
        if not stars:
            if hda is not None:
                hda.addWarning(f"No stars extracted procedurally for '{scene['id']}'; falling back to SVG stars.")
            for i, st in enumerate(scene.get("stars", []), 1):
                r = float(st.get("r", 6.0))
                stars.append({
                    "name": st.get("name", f"s{i}"),
                    "cx": float(st["cx"]),
                    "cy": float(st["cy"]),
                    "r": r,
                    "role": 1,
                    "imp": r,
                })

    # Apply sky drift & radial spread (procedural drift only in Procedural mode unless sky_drift > 0)
    if stars:
        if star_mode == 0 and sky_drift > 0.0:
            offsets = rng.normal(0.0, sky_drift * 45.0, size=(len(stars), 2))
            for st, (ox, oy) in zip(stars, offsets):
                st["cx"] = max(8.0, min(svg_size - 8.0, st["cx"] + float(ox)))
                st["cy"] = max(8.0, min(svg_size - 8.0, st["cy"] + float(oy)))
        if abs(radial_spread - 1.0) > 1e-6:
            for st in stars:
                st["cx"] = crop_cx + (st["cx"] - crop_cx) * radial_spread
                st["cy"] = crop_cy + (st["cy"] - crop_cy) * radial_spread

    # Initial Pogson magnitudes, B-V, and Bayer designations
    if stars:
        imps = np.array([s["imp"] for s in stars], dtype=float)
        mags = ax_astro.figure_mags(rng, imps, bright_mag, faint_mag)
        bvs = ax_astro.sample_bv(rng, len(stars), bv_mean, bv_spread)
        bayers = ax_astro.bayer_letters(mags)
        for i, st in enumerate(stars):
            st["mag"] = float(mags[i])
            st["bv"] = float(bvs[i])
            st["bayer"] = bayers[i]
            st["muted"] = False

    # 2. Extra Stars multiparm
    n_extra = int(_eval_parm(hda, "extra_stars", 0))
    for k in range(1, n_extra + 1):
        px_h = float(_eval_parm(hda, f"extra_pos{k}x", 0.0))
        py_h = float(_eval_parm(hda, f"extra_pos{k}y", 0.0))
        emag = float(_eval_parm(hda, f"extra_mag{k}", 2.0))
        ecx = crop_cx + px_h / unit_base
        ecy = crop_cy - py_h / unit_base
        stars.append({
            "name": f"extra_{k}",
            "cx": ecx,
            "cy": ecy,
            "r": 6.5,
            "role": 1,
            "imp": max(0.1, 5.0 - emag),
            "mag": emag,
            "bv": float(ax_astro.sample_bv(rng, 1, bv_mean, bv_spread)[0]),
            "bayer": "",
            "muted": False,
        })

    # Recompute preliminary Bayer letters so overrides can target newly added stars too
    if stars:
        bayers = ax_astro.bayer_letters([s["mag"] for s in stars])
        for st, bl in zip(stars, bayers):
            st["bayer"] = bl

    # 3. Star Overrides multiparm (nudge, mag delta, mute)
    n_ov = int(_eval_parm(hda, "star_overrides", 0))
    for k in range(1, n_ov + 1):
        target = _eval_str(hda, f"ov_target{k}", "")
        idx = _match_star_target(target, stars)
        if idx is None:
            if target.strip() and hda is not None:
                hda.addWarning(f"Star override target '{target}' did not match any star.")
            continue
        dx_h = float(_eval_parm(hda, f"ov_offset{k}x", 0.0))
        dy_h = float(_eval_parm(hda, f"ov_offset{k}y", 0.0))
        dm = float(_eval_parm(hda, f"ov_mag_delta{k}", 0.0))
        muted = bool(_eval_parm(hda, f"ov_mute{k}", 0))
        stars[idx]["cx"] += dx_h / unit_base
        stars[idx]["cy"] -= dy_h / unit_base
        stars[idx]["mag"] += dm
        if muted:
            stars[idx]["muted"] = True

    # Drop muted stars and finalize Bayer letters & brightness rank
    stars = [s for s in stars if not s["muted"]]
    if stars:
        mags_arr = np.array([s["mag"] for s in stars], dtype=float)
        bayers = ax_astro.bayer_letters(mags_arr)
        order_mag = np.argsort(mags_arr, kind="stable")
        ranks = np.empty(len(stars), dtype=int)
        for rk, si in enumerate(order_mag):
            ranks[si] = rk
        for i, st in enumerate(stars):
            st["bayer"] = bayers[i]
            st["bayer_ascii"] = _bayer_ascii(bayers[i])
            st["rank"] = int(ranks[i])
            st["kind"] = 1
            st["star_idx"] = i + 1

    # 4. Build constellation edges
    eff_topo = topo_mode
    if eff_topo == 3 and star_mode != 1:
        eff_topo = 0
    edges = _build_astro_topology(
        stars,
        analysis,
        eff_topo,
        core_loops,
        void_penalty,
        max_branches,
        min_bend_angle,
        bridge_subfigures,
        max_link_dist,
        manifest_lines=scene.get("lines", []) if star_mode == 1 else None,
    )

    # 5. Apply Link Overrides multiparm (Force / Break)
    n_lo = int(_eval_parm(hda, "link_overrides", 0))
    if n_lo > 0 and stars:
        edge_map = {(min(e[0], e[1]), max(e[0], e[1])): e for e in edges}
        for k in range(1, n_lo + 1):
            ta = _eval_str(hda, f"link_a{k}", "")
            tb = _eval_str(hda, f"link_b{k}", "")
            mode = int(_eval_parm(hda, f"link_mode{k}", 0))  # 0=Force, 1=Break
            ia = _match_star_target(ta, stars)
            ib = _match_star_target(tb, stars)
            if ia is None or ib is None or ia == ib:
                if (ta.strip() or tb.strip()) and hda is not None:
                    hda.addWarning(f"Link override '{ta}' - '{tb}' could not match two distinct stars.")
                continue
            key = (min(ia, ib), max(ia, ib))
            if mode == 1:
                edge_map.pop(key, None)
            elif key not in edge_map:
                edge_map[key] = (key[0], key[1], 2.0, 0.7, f"override_{k}")
        edges = list(edge_map.values())

    # 6. Optional faint background field stars
    field_stars = []
    if show_field and field_density > 0.0:
        bx0, by0, bx1, by1 = analysis["fig_bbox"]
        margin = 180.0
        fx0, fy0 = max(0.0, bx0 - margin), max(0.0, by0 - margin)
        fx1, fy1 = min(svg_size, bx1 + margin), min(svg_size, by1 + margin)
        area_frac = max(0.05, ((fx1 - fx0) * (fy1 - fy0)) / (svg_size * svg_size))
        n_target = int(round(45.0 * field_density * area_frac))
        avoid_r = max(32.0, 0.045 * svg_size)
        attempts = 0
        while len(field_stars) < n_target and attempts < n_target * 6:
            attempts += 1
            fx = float(rng.uniform(fx0, fx1))
            fy = float(rng.uniform(fy0, fy1))
            too_near = False
            for st in stars:
                if math.hypot(fx - st["cx"], fy - st["cy"]) < avoid_r:
                    too_near = True
                    break
            if too_near:
                continue
            for a, b, *_ in edges:
                if _point_to_seg_dist(fx, fy, stars[a]["cx"], stars[a]["cy"],
                                      stars[b]["cx"], stars[b]["cy"]) < avoid_r * 0.55:
                    too_near = True
                    break
            if too_near:
                continue
            fmag = float(ax_astro.sample_mags(rng, 1, faint_mag, limit_mag)[0])
            fbv = float(ax_astro.sample_bv(rng, 1, bv_mean, bv_spread)[0])
            field_stars.append({
                "name": f"field_{len(field_stars) + 1}",
                "cx": fx,
                "cy": fy,
                "r": 3.5,
                "role": 0,
                "imp": 0.0,
                "mag": fmag,
                "bv": fbv,
                "bayer": "",
                "bayer_ascii": "",
                "rank": 999,
                "kind": 0,
                "star_idx": 0,
            })

    # 7. Manifest halo rings (for scenes like scene_13)
    manifest_rings = scene.get("rings", []) if star_mode == 1 else []

    # 8. Bulk geometry assembly in local SVG-centered Y-up coordinates
    all_stars = stars + field_stars
    n_s = len(all_stars)
    n_r = len(manifest_rings)
    n_l = len(edges)

    pos_list = []
    mag_list = []
    bv_list = []
    imp_list = []
    svg_r_list = []
    ring_op_list = []
    ring_w_list = []
    role_list = []
    kind_list = []
    rank_list = []
    sidx_list = []
    sname_list = []
    bayer_list = []
    bascii_list = []
    sid_pt_list = []
    sid = scene["id"]

    for st in all_stars:
        pos_list.append((st["cx"] - crop_cx, -(st["cy"] - crop_cy), 0.0))
        mag_list.append(st["mag"])
        bv_list.append(st["bv"])
        imp_list.append(st["imp"])
        svg_r_list.append(st["r"])
        ring_op_list.append(0.0)
        ring_w_list.append(0.0)
        role_list.append(st["role"])
        kind_list.append(st["kind"])
        rank_list.append(st["rank"])
        sidx_list.append(st["star_idx"])
        sname_list.append(st["name"])
        bayer_list.append(st["bayer"])
        bascii_list.append(st["bayer_ascii"])
        sid_pt_list.append(sid)

    ring_start = n_s
    for ir, rg in enumerate(manifest_rings, 1):
        pos_list.append((float(rg["cx"]) - crop_cx, -(float(rg["cy"]) - crop_cy), 0.0))
        mag_list.append(bright_mag)
        bv_list.append(0.0)
        imp_list.append(0.0)
        svg_r_list.append(float(rg["r"]))
        ring_op_list.append(float(rg.get("stroke_opacity", 0.45)))
        ring_w_list.append(float(rg.get("stroke_width", 1.2)))
        role_list.append(0)
        kind_list.append(2)
        rank_list.append(999)
        sidx_list.append(0)
        sname_list.append(f"ring_{ir}")
        bayer_list.append("")
        bascii_list.append("")
        sid_pt_list.append(sid)

    line_start = n_s + n_r
    for a, b, ew, eo, en in edges:
        sa, sb = stars[a], stars[b]
        for st in (sa, sb):
            pos_list.append((st["cx"] - crop_cx, -(st["cy"] - crop_cy), 0.0))
            mag_list.append(st["mag"])
            bv_list.append(st["bv"])
            imp_list.append(st["imp"])
            svg_r_list.append(st["r"])
            ring_op_list.append(0.0)
            ring_w_list.append(0.0)
            role_list.append(st["role"])
            kind_list.append(3)
            rank_list.append(st["rank"])
            sidx_list.append(st["star_idx"])
            sname_list.append(st["name"])
            bayer_list.append(st["bayer"])
            bascii_list.append(st["bayer_ascii"])
            sid_pt_list.append(sid)

    pts = geo.createPoints(pos_list) if pos_list else ()

    # Bulk point attributes
    for aname, vals in (
        ("mag", mag_list),
        ("bv", bv_list),
        ("importance", imp_list),
        ("svg_r", svg_r_list),
        ("ring_opacity", ring_op_list),
        ("ring_width", ring_w_list),
    ):
        geo.addAttrib(hou.attribType.Point, aname, 0.0)
        if pts:
            geo.setPointFloatAttribValues(aname, vals)

    for aname, vals in (
        ("role", role_list),
        ("kind", kind_list),
        ("rank", rank_list),
        ("star_idx", sidx_list),
    ):
        geo.addAttrib(hou.attribType.Point, aname, 0)
        if pts:
            geo.setPointIntAttribValues(aname, vals)

    for aname, vals in (
        ("star_name", sname_list),
        ("bayer", bayer_list),
        ("bayer_ascii", bascii_list),
        ("scene_id", sid_pt_list),
    ):
        geo.addAttrib(hou.attribType.Point, aname, "")
        if pts:
            geo.setPointStringAttribValues(aname, vals)

    # Point groups
    grp_stars = geo.createPointGroup("stars")
    grp_fig = geo.createPointGroup("figure_stars")
    grp_field = geo.createPointGroup("field_stars")
    grp_mrings = geo.createPointGroup("manifest_rings")
    if n_s:
        grp_stars.add(pts[:n_s])
        grp_fig.add(pts[:len(stars)])
        if field_stars:
            grp_field.add(pts[len(stars):n_s])
    if n_r:
        grp_mrings.add(pts[ring_start:ring_start + n_r])

    # Line primitives
    geo.addAttrib(hou.attribType.Prim, "edge_name", "")
    geo.addAttrib(hou.attribType.Prim, "scene_id", "")
    geo.addAttrib(hou.attribType.Prim, "edge_width", 2.0)
    geo.addAttrib(hou.attribType.Prim, "edge_opacity", 0.7)
    grp_lines = geo.createPrimGroup("lines")
    if n_l:
        polys = geo.createPolygons(
            [(line_start + 2 * k, line_start + 2 * k + 1) for k in range(n_l)],
            False,
        )
        geo.setPrimStringAttribValues("edge_name", [e[4] for e in edges])
        geo.setPrimStringAttribValues("scene_id", [sid] * n_l)
        geo.setPrimFloatAttribValues("edge_width", [e[2] for e in edges])
        geo.setPrimFloatAttribValues("edge_opacity", [e[3] for e in edges])
        grp_lines.add(polys)

    # Detail placement & scene metadata for pure-VEX downstream nodes
    eff_bright = min((s["mag"] for s in stars), default=bright_mag)
    detail_floats = {
        "crop_cx": crop_cx,
        "crop_cy": crop_cy,
        "place_scale": float(placement["scale"]),
        "place_rot": float(placement["place_rot"]),
        "mx": float(placement["mx"]),
        "my": float(placement["my"]),
        "canvas_size": canvas_size,
        "svg_size": svg_size,
        "bright_mag": float(eff_bright),
    }
    for aname, val in detail_floats.items():
        geo.addAttrib(hou.attribType.Global, aname, 0.0)
        geo.setGlobalAttribValue(aname, val)

    for aname, val in (
        ("scene_id", sid),
        ("illustration_path", os.path.normpath(scene.get("illustration_path", "")).replace("\\", "/")),
        ("combined_image_path", os.path.normpath(scene.get("combined_image_path", "")).replace("\\", "/")),
    ):
        geo.addAttrib(hou.attribType.Global, aname, "")
        geo.setGlobalAttribValue(aname, val)

    geo.addAttrib(hou.attribType.Global, "star_count", 0)
    geo.setGlobalAttribValue("star_count", len(stars))
    geo.addAttrib(hou.attribType.Global, "field_star_count", 0)
    geo.setGlobalAttribValue("field_star_count", len(field_stars))
    geo.addAttrib(hou.attribType.Global, "line_count", 0)
    geo.setGlobalAttribValue("line_count", n_l)
