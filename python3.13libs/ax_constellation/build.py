"""Catalog generation and geometry building for the AX_constellation HDA.

generate() is plain numpy; to_geometry() and rebuild() are the only parts that use hou.
"""
import os

import numpy as np

from . import astro, graph, image

# Reload-time settings and their defaults. Older HDA instances without a parm use the default.
DEFAULTS = {
    "analysis_res": 512, "threshold": 0.5, "invert": 0, "use_alpha": 1, "close_radius": 2.0,
    "min_area": 0.002, "group_mode": 0, "group_distance": 0.03,
    "simplify": 0.04, "min_spacing": 0.06, "prune_spurs": 0.06, "max_stars": 18,
    "bright_mag": 0.5, "faint_mag": 4.5, "seed": 0,
    "ra_center": 5.5, "dec_center": 10.0, "fov": 40.0, "limit_mag": 6.5, "density_scale": 1.0,
    "bv_mean": 0.65, "bv_spread": 0.45, "bayer_limit": 5.0,
    "boundary_cell": 2.0, "boundary_margin": 1, "boundary_smooth": 1,
}
ART_DIVS = 32            # the art grid has (ART_DIVS + 1)^2 points
FIELD_AVOID_DEG = 0.4    # no field stars this close to a figure star


# -----------------------------------------------------------------------------
# Parms and warnings
# -----------------------------------------------------------------------------

def _parm(node, name, default=None):
    """Evaluate a parm, or return the default if this HDA instance doesn't have it."""
    parm = node.parm(name)
    return default if parm is None else parm.eval()


def _read_settings(node):
    import hou
    settings = {key: _parm(node, key, default) for key, default in DEFAULTS.items()}
    path = _parm(node, "image", "") or ""
    settings["image_path"] = os.path.normpath(hou.text.expandString(path)) if path else ""
    return settings


def _report_warnings(node, warnings):
    """Show each unique soft problem once.

    node.addWarning() only works while a node cooks, and Reload runs from a button, so the
    messages go to one dialog (or stdout without a UI).
    """
    import hou
    unique = list(dict.fromkeys(warnings))
    if not unique:
        return
    text = "%s:\n%s" % (node.path(), "\n".join(unique))
    if hou.isUIAvailable():
        hou.ui.displayMessage(text, severity=hou.severityType.Warning)
    else:
        print("Warning: " + text)


# -----------------------------------------------------------------------------
# Catalog
# -----------------------------------------------------------------------------

def _dilate(mask, radius):
    """Square dilation of a bool mask by `radius` pixels."""
    out = mask
    for _ in range(radius):
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        out = grown
    for _ in range(radius):
        grown = out.copy()
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def _group_components(labels, comps, group_mode, gap):
    """Group component labels. Returns a list of lists of labels, in order of first label.

    By proximity: two shapes join when the empty space between them is at most `gap` pixels
    (measured between the shapes themselves, not their bounding boxes). Whole image: one group.
    """
    parent = {k: k for k in comps}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    if group_mode == 1:
        for k in comps[1:]:
            parent[find(k)] = find(comps[0])
    else:
        radius = max(int(round(gap)), 0)
        h, w = labels.shape
        for k in comps:
            ys, xs = np.nonzero(labels == k)
            r0, r1 = max(ys.min() - radius, 0), min(ys.max() + radius + 1, h)
            c0, c1 = max(xs.min() - radius, 0), min(xs.max() + radius + 1, w)
            window = labels[r0:r1, c0:c1]
            near = np.unique(window[_dilate(window == k, radius)])
            for other in near:
                if other > 0 and other != k and other in parent:
                    parent[find(other)] = find(k)
    groups = {}
    for k in comps:
        groups.setdefault(find(k), []).append(k)
    return [groups[r] for r in sorted(groups, key=lambda r: min(groups[r]))]


def generate(s):
    """Build the star catalog from settings. Raises ValueError/OSError with a clear message.

    Returns {"stars": {...arrays...}, "links", "bounds", "art", "detail", "warnings"}.
    """
    warnings = []
    mask, (h, w) = image.load_mask(s["image_path"], int(s["analysis_res"]), s["threshold"],
                                   bool(s["invert"]), bool(s["use_alpha"]), s["close_radius"])
    longest = float(max(h, w))
    min_px = s["min_area"] * h * w
    mask = image.fill_holes(mask, int(min_px))
    labels, count = image.label_components(mask)
    areas = np.bincount(labels.ravel(), minlength=count + 1)
    comps = [k for k in range(1, count + 1) if areas[k] >= max(min_px, 1)]
    if not comps:
        raise ValueError("No shapes found. Check Threshold, Invert and Min Area.")
    groups = _group_components(labels, comps, int(s["group_mode"]), s["group_distance"] * longest)

    ra0 = s["ra_center"] * 15.0
    dec0 = s["dec_center"]
    frame = astro.tangent_frame(ra0, dec0)
    rng = np.random.default_rng(int(s["seed"]))

    fig_dirs, fig_mag, fig_bv, fig_imp, fig_con = [], [], [], [], []
    links = []
    n_made = 0
    for members in groups:
        gmask = np.isin(labels, members)
        ys, xs = np.nonzero(gmask)
        r0, r1, c0, c1 = max(ys.min() - 1, 0), ys.max() + 2, max(xs.min() - 1, 0), xs.max() + 2
        crop = gmask[r0:r1, c0:c1]
        diag = float(np.hypot(ys.max() - ys.min() + 1, xs.max() - xs.min() + 1))
        stars, glinks, warns = graph.figure_from_skeleton(
            image.thin(crop), image.thickness(crop), s["simplify"] * diag,
            s["min_spacing"] * diag, s["prune_spurs"] * diag, int(s["max_stars"]))
        warnings.extend(warns)
        if not stars:
            continue
        con = n_made
        n_made += 1
        rc = np.array([st["rc"] for st in stars], float)
        x = (rc[:, 1] + c0 + 0.5 - w / 2.0) / longest
        y = (h / 2.0 - (rc[:, 0] + r0) - 0.5) / longest
        imp = np.array([st["importance"] for st in stars])
        base = len(fig_con)
        fig_dirs.append(astro.image_to_vec(x, y, s["fov"], frame))
        fig_mag.append(astro.figure_mags(rng, imp, s["bright_mag"], s["faint_mag"]))
        fig_bv.append(astro.sample_bv(rng, len(stars), s["bv_mean"], s["bv_spread"]))
        fig_imp.append(imp)
        fig_con.extend([con] * len(stars))
        links.extend((base + a, base + b) for a, b in glinks)
    if not fig_con:
        raise ValueError("No figure could be built from the shapes. Lower Prune Spurs or Min Area.")

    fdirs = np.concatenate(fig_dirs)
    fcon = np.array(fig_con, int)
    n_con = int(fcon.max()) + 1
    field_dirs, field_mag = astro.field_stars(rng, frame, s["fov"], (w, h), s["limit_mag"],
                                              s["density_scale"], fdirs, FIELD_AVOID_DEG)
    bounds, grid = astro.iau_boundaries(frame, s["fov"], (w, h), ra0, dec0, fdirs, fcon,
                                        s["boundary_cell"], int(s["boundary_margin"]),
                                        bool(s["boundary_smooth"]), True)
    field_con = astro.grid_label(grid, field_dirs) if len(field_dirs) else np.zeros(0, int)

    dirs = np.concatenate([fdirs, field_dirs])
    mag = np.concatenate([np.concatenate(fig_mag), field_mag])
    bv = np.concatenate([np.concatenate(fig_bv),
                         astro.sample_bv(rng, len(field_dirs), s["bv_mean"], s["bv_spread"])])
    kind = np.concatenate([np.ones(len(fdirs), int), np.zeros(len(field_dirs), int)])
    con = np.concatenate([fcon, field_con])
    imp = np.concatenate([np.concatenate(fig_imp), np.zeros(len(field_dirs))])

    bayer = [""] * len(dirs)
    for c in range(n_con):
        idx = np.nonzero((con == c) & (mag <= s["bayer_limit"]))[0]
        for i, letter in zip(idx, astro.bayer_letters(mag[idx])):
            bayer[i] = letter

    hx, hy = astro._half_extent((w, h))
    gx, gy = np.meshgrid(np.linspace(-hx, hx, ART_DIVS + 1), np.linspace(hy, -hy, ART_DIVS + 1))
    art = {"dirs": astro.image_to_vec(gx.ravel(), gy.ravel(), s["fov"], frame),
           "uv": np.stack([gx.ravel() / (2 * hx) + 0.5, gy.ravel() / (2 * hy) + 0.5], axis=1),
           "divs": ART_DIVS}

    ra, dec = astro.vec_to_radec(dirs)
    c, e, n = frame
    return {
        "stars": {"dir": dirs, "ra": ra / 15.0, "dec": dec, "mag": mag, "bv": bv, "kind": kind,
                  "constellation": con, "importance": imp, "bayer": bayer},
        "links": links, "bounds": bounds, "art": art, "warnings": warnings,
        "detail": {"ra0": ra0, "dec0": dec0, "fov": float(s["fov"]),
                   "bright_mag": float(s["bright_mag"]), "center_dir": tuple(c), "east": tuple(e),
                   "north": tuple(n), "image_path": s["image_path"], "constellation_count": n_con},
    }


# -----------------------------------------------------------------------------
# Geometry
# -----------------------------------------------------------------------------

KIND_FIELD, KIND_FIGURE, KIND_LINE, KIND_BOUNDARY, KIND_ART = range(5)


def to_geometry(cat):
    """Catalog to a hou.Geometry using bulk setters."""
    import hou
    st = cat["stars"]
    n_star = len(st["dir"])
    blocks = [{"dir": st["dir"], "ra": st["ra"], "dec": st["dec"], "mag": st["mag"], "bv": st["bv"],
               "kind": st["kind"], "constellation": st["constellation"],
               "importance": st["importance"], "bayer": st["bayer"]}]

    def block(dirs, kind, **extra):
        n = len(dirs)
        ra, dec = astro.vec_to_radec(dirs) if n else (np.zeros(0), np.zeros(0))
        b = {"dir": dirs, "ra": ra / 15.0, "dec": dec, "mag": np.zeros(n), "bv": np.zeros(n),
             "kind": np.full(n, kind), "constellation": np.full(n, -1),
             "importance": np.zeros(n), "bayer": [""] * n}
        b.update(extra)
        return b

    # Line points: each link gets its own two points (dir and mag copied from its stars).
    links = cat["links"]
    la = np.array([a for a, _ in links], int)
    lb = np.array([b for _, b in links], int)
    line_idx = np.empty(2 * len(links), int)
    line_idx[0::2], line_idx[1::2] = la, lb
    line_blk = block(st["dir"][line_idx], KIND_LINE, mag=st["mag"][line_idx],
                     constellation=st["constellation"][line_idx])
    blocks.append(line_blk)
    line_start = n_star

    bound_pts, bound_polys, bound_ab = [], [], []
    cursor = line_start + len(line_idx)
    for pts, a, b in cat["bounds"]:
        bound_polys.append(tuple(range(cursor, cursor + len(pts))))
        bound_ab.append((a, b))
        bound_pts.append(pts)
        cursor += len(pts)
    bpts = np.concatenate(bound_pts) if bound_pts else np.zeros((0, 3))
    blocks.append(block(bpts, KIND_BOUNDARY))
    art_start = cursor
    art = cat["art"]
    blocks.append(block(art["dirs"], KIND_ART))

    geo = hou.Geometry()
    dirs = np.concatenate([b["dir"] for b in blocks])
    pts = geo.createPoints(dirs.tolist())
    for name, size, default in (("dir", 3, (0.0, 0.0, 0.0)), ("ra", 1, 0.0), ("dec", 1, 0.0),
                                ("mag", 1, 0.0), ("bv", 1, 0.0), ("importance", 1, 0.0)):
        geo.addAttrib(hou.attribType.Point, name, default)
        values = np.concatenate([np.asarray(b[name], float).reshape(len(b["dir"]), -1) for b in blocks])
        geo.setPointFloatAttribValues(name, values.ravel().tolist())
    for name in ("kind", "constellation"):
        geo.addAttrib(hou.attribType.Point, name, 0)
        geo.setPointIntAttribValues(name, np.concatenate([np.asarray(b[name], int) for b in blocks]).tolist())
    geo.addAttrib(hou.attribType.Point, "bayer", "")
    geo.setPointStringAttribValues("bayer", [t for b in blocks for t in b["bayer"]])
    geo.addAttrib(hou.attribType.Point, "uv", (0.0, 0.0, 0.0))
    uv = np.zeros((len(pts), 3))
    uv[art_start:art_start + len(art["dirs"]), :2] = art["uv"]
    geo.setPointFloatAttribValues("uv", uv.ravel().tolist())

    kinds = np.concatenate([b["kind"] for b in blocks])
    stars_grp = geo.createPointGroup("stars")
    stars_grp.add([pts[i] for i in np.nonzero(kinds <= KIND_FIGURE)[0]])
    fig_grp = geo.createPointGroup("figure_stars")
    fig_grp.add([pts[i] for i in np.nonzero(kinds == KIND_FIGURE)[0]])

    geo.addAttrib(hou.attribType.Prim, "constellation", -1)
    line_prims = geo.createPolygons([(line_start + 2 * k, line_start + 2 * k + 1)
                                     for k in range(len(links))], False) if links else ()
    if line_prims:
        for k, prim in enumerate(line_prims):
            prim.setAttribValue("constellation", int(st["constellation"][la[k]]))
        geo.createPrimGroup("figure_lines").add(line_prims)

    geo.addAttrib(hou.attribType.Prim, "const_a", -1)
    geo.addAttrib(hou.attribType.Prim, "const_b", -1)
    if bound_polys:
        bprims = geo.createPolygons(bound_polys, False)
        for prim, (a, b) in zip(bprims, bound_ab):
            prim.setAttribValue("const_a", int(a))
            prim.setAttribValue("const_b", int(b))
        geo.createPrimGroup("boundaries").add(bprims)

    divs = art["divs"]
    quads = []
    for j in range(divs):
        for i in range(divs):
            p0 = art_start + j * (divs + 1) + i
            quads.append((p0, p0 + 1, p0 + divs + 2, p0 + divs + 1))
    geo.createPrimGroup("figure_art").add(geo.createPolygons(quads, True))

    detail = cat["detail"]
    for name, value in detail.items():
        if isinstance(value, tuple):
            geo.addAttrib(hou.attribType.Global, name, (0.0, 0.0, 0.0))
            geo.setGlobalAttribValue(name, tuple(float(v) for v in value))
        elif isinstance(value, str):
            geo.addAttrib(hou.attribType.Global, name, "")
            geo.setGlobalAttribValue(name, value)
        elif isinstance(value, int):
            geo.addAttrib(hou.attribType.Global, name, 0)
            geo.setGlobalAttribValue(name, value)
        else:
            geo.addAttrib(hou.attribType.Global, name, 0.0)
            geo.setGlobalAttribValue(name, float(value))
    return geo


# -----------------------------------------------------------------------------
# Entry points
# -----------------------------------------------------------------------------

def rebuild(node):
    """Reload button: read the image again, rebuild the catalog and store it in the Stash."""
    import hou
    image.clear_cache()
    try:
        cat = generate(_read_settings(node))
    except (ValueError, OSError) as ex:
        raise hou.NodeError(str(ex))
    stash = node.node("stash_catalog")
    if stash is None:
        raise hou.NodeError("stash_catalog node not found inside %s" % node.path())
    stash.parm("stash").set(to_geometry(cat))
    _report_warnings(node, cat["warnings"])


def clear_cache(node=None):
    """Clear button: drop the cached image masks."""
    image.clear_cache()
