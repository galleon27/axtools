"""Sky maths for AX Constellation (numpy only).

Directions are unit vectors in the equatorial frame:
    d = (cos dec cos ra, cos dec sin ra, sin dec)
The chart is a gnomonic (tangent plane) projection around (ra0, dec0) seen from inside the
sky: north is up, east is left, so image +x is west and image +y is north.
"""
import math

import numpy as np

GREEK = "αβγδεζηθικλμνξοπρστυφχψω"
LATIN = "abcdefghijklmnopqrstuvwxyz"
K_COUNTS = 0.48       # log10 N(<m) grows by 0.48 per magnitude
FULL_SKY_DEG2 = 41252.96


def radec_to_vec(ra_deg, dec_deg):
    ra, dec = np.radians(ra_deg), np.radians(dec_deg)
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec) + 0 * ra], axis=-1)


def vec_to_radec(v):
    """Unit vectors to (ra in [0, 360) degrees, dec in degrees)."""
    v = np.asarray(v, float)
    ra = np.degrees(np.arctan2(v[..., 1], v[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(v[..., 2], -1.0, 1.0)))
    return ra, dec


def tangent_frame(ra0_deg, dec0_deg):
    """(centre, east, north) unit vectors at (ra0, dec0)."""
    a, d = math.radians(ra0_deg), math.radians(dec0_deg)
    c = np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
    e = np.array([-math.sin(a), math.cos(a), 0.0])
    n = np.array([-math.sin(d) * math.cos(a), -math.sin(d) * math.sin(a), math.cos(d)])
    return c, e, n


def _scale(fov_deg):
    return 2.0 * math.tan(math.radians(min(max(fov_deg, 1.0), 120.0)) / 2.0)


def image_to_vec(x, y, fov_deg, frame):
    """Image coordinates (units of the longest side, y up, centre 0) to unit vectors."""
    c, e, n = frame
    s = _scale(fov_deg)
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = c - (x * s)[..., None] * e + (y * s)[..., None] * n
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def vec_to_image(d, fov_deg, frame):
    """Inverse of image_to_vec. Returns (x, y), NaN for directions behind the centre."""
    c, e, n = frame
    d = np.asarray(d, float)
    dc = d @ c
    s = _scale(fov_deg)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = d / dc[..., None]
        x = -(t @ e) / s
        y = (t @ n) / s
    behind = dc <= 1e-9
    x, y = np.where(behind, np.nan, x), np.where(behind, np.nan, y)
    return x, y


def sample_mags(rng, count, m_lo, m_hi, k=K_COUNTS):
    """Magnitudes with density ~ 10^(k m) on [m_lo, m_hi] (many faint stars, few bright)."""
    r = rng.random(count)
    a, b = 10.0 ** (k * m_lo), 10.0 ** (k * m_hi)
    return np.log10(a + r * (b - a)) / k


def sky_density(limit_mag):
    """Stars per square degree brighter than limit_mag (whole-sky N = 10^(0.48 m + 0.84))."""
    return 10.0 ** (K_COUNTS * limit_mag + 0.84) / FULL_SKY_DEG2


def sample_bv(rng, count, mean, spread):
    return np.clip(rng.normal(mean, spread, count), -0.33, 2.0)


def figure_mags(rng, importances, bright, faint):
    """Magnitudes for a figure: most important star = brightest, which is exactly `bright`."""
    count = len(importances)
    mags = np.sort(sample_mags(rng, count, bright, faint))
    if count:
        mags[0] = bright
    out = np.empty(count)
    order = np.argsort(-np.asarray(importances, float), kind="stable")
    out[order] = mags
    return out


def bayer_letters(mags):
    """Greek letters in order of brightness, then a-z, then empty strings."""
    names = list(GREEK) + list(LATIN)
    letters = [""] * len(mags)
    for rank, idx in enumerate(np.argsort(np.asarray(mags, float), kind="stable")):
        if rank < len(names):
            letters[idx] = names[rank]
    return letters


def _half_extent(aspect_wh):
    """Half the width and height of the image rectangle in units of the longest side."""
    w, h = aspect_wh
    longest = max(w, h)
    return 0.5 * w / longest, 0.5 * h / longest


def field_stars(rng, frame, fov_deg, aspect_wh, limit_mag, density_scale, avoid_dirs, avoid_deg):
    """Random stars inside the image rectangle. Returns (dirs (N, 3), mags (N,))."""
    c, e, n = frame
    hx, hy = _half_extent(aspect_wh)
    s = _scale(fov_deg)
    theta = math.atan(s * math.hypot(hx, hy))          # cap that covers the rectangle corners
    area = 2.0 * math.pi * (1.0 - math.cos(theta)) * (180.0 / math.pi) ** 2
    count = int(rng.poisson(sky_density(limit_mag) * density_scale * area))
    if count == 0:
        return np.zeros((0, 3)), np.zeros(0)
    z = rng.uniform(math.cos(theta), 1.0, count)
    phi = rng.uniform(0.0, 2.0 * math.pi, count)
    r = np.sqrt(1.0 - z * z)
    dirs = (z[:, None] * c) + (r * np.cos(phi))[:, None] * e + (r * np.sin(phi))[:, None] * n
    x, y = vec_to_image(dirs, fov_deg, frame)
    ok = (np.abs(x) <= hx) & (np.abs(y) <= hy)
    avoid = np.asarray(avoid_dirs, float).reshape(-1, 3)
    if len(avoid) and ok.any():
        cos_lim = math.cos(math.radians(avoid_deg))
        near = (dirs @ avoid.T).max(axis=1) > cos_lim
        ok &= ~near
    dirs = dirs[ok]
    return dirs, sample_mags(rng, len(dirs), -1.5, limit_mag)


def iau_boundaries(frame, fov_deg, aspect_wh, ra0_deg, dec0_deg, const_dirs, const_ids,
                   cell_deg, margin_cells, smooth, outer=True):
    """Constellation regions on an RA/Dec cell grid, like the IAU boundaries (Delporte 1930).

    Every cell belongs to the constellation owning its nearest figure star, so region edges
    only ever run along constant RA or constant Dec.
    Returns (edges, grid). edges: [(points (K, 3) unit vectors, label_a, label_b)] with label
    -1 for the outside of the chart. grid: dict with the cell labels and the geometry needed
    by grid_label().
    """
    c = frame[0]
    hx, hy = _half_extent(aspect_wh)
    t = np.linspace(-1.0, 1.0, 16)
    ex = np.concatenate([t * hx, t * hx, np.full(16, -hx), np.full(16, hx)])
    ey = np.concatenate([np.full(16, -hy), np.full(16, hy), t * hy, t * hy])
    ra_b, dec_b = vec_to_radec(image_to_vec(ex, ey, fov_deg, frame))
    d_ra = (ra_b - ra0_deg + 180.0) % 360.0 - 180.0
    cos_dec0 = max(math.cos(math.radians(dec0_deg)), 0.1)
    step_dec = float(cell_deg)
    step_ra = min(cell_deg / cos_dec0, 30.0)
    m = int(margin_cells)
    ra_lo = math.floor(d_ra.min() / step_ra) - m
    ra_hi = math.ceil(d_ra.max() / step_ra) + m
    dec_lo = math.floor(dec_b.min() / step_dec) - m
    dec_hi = math.ceil(dec_b.max() / step_dec) + m
    n_ra, n_dec = ra_hi - ra_lo, dec_hi - dec_lo
    grid_ra0 = ra0_deg + ra_lo * step_ra
    grid_dec0 = dec_lo * step_dec

    ra_c = ra0_deg + (ra_lo + np.arange(n_ra) + 0.5) * step_ra
    dec_c = (dec_lo + np.arange(n_dec) + 0.5) * step_dec
    rr, dd = np.meshgrid(ra_c, dec_c)                         # [dec, ra]
    cells = radec_to_vec(rr, np.clip(dd, -89.999, 89.999))
    cx, cy = vec_to_image(cells, fov_deg, frame)
    inside = (np.abs(cx) <= hx + 1e-9) & (np.abs(cy) <= hy + 1e-9)
    labels = np.full((n_dec, n_ra), -1, int)
    cdirs = np.asarray(const_dirs, float).reshape(-1, 3)
    cids = np.asarray(const_ids, int)
    if len(cdirs):
        sim = cells.reshape(-1, 3) @ cdirs.T
        labels = np.where(inside.ravel(), cids[np.argmax(sim, axis=1)], -1).reshape(n_dec, n_ra)
    if smooth:
        labels = _majority(labels)

    edges = []
    pad = np.pad(labels, 1, constant_values=-1)
    # Edges between RA neighbours run along a meridian (constant RA).
    for j in range(n_dec):
        for i in range(n_ra + 1):
            a, b = pad[j + 1, i], pad[j + 1, i + 1]
            if a != b and _wanted(a, b, outer):
                ra = grid_ra0 + i * step_ra
                decs = _samples(grid_dec0 + j * step_dec, grid_dec0 + (j + 1) * step_dec)
                edges.append((radec_to_vec(np.full_like(decs, ra), decs), int(a), int(b)))
    # Edges between Dec neighbours run along a parallel (constant Dec).
    for j in range(n_dec + 1):
        for i in range(n_ra):
            a, b = pad[j, i + 1], pad[j + 1, i + 1]
            if a != b and _wanted(a, b, outer):
                dec = grid_dec0 + j * step_dec
                ras = _samples(grid_ra0 + i * step_ra, grid_ra0 + (i + 1) * step_ra)
                edges.append((radec_to_vec(ras, np.full_like(ras, dec)), int(a), int(b)))
    grid = {"labels": labels, "ra0": grid_ra0, "dec0": grid_dec0, "step_ra": step_ra,
            "step_dec": step_dec, "n_ra": n_ra, "n_dec": n_dec}
    return edges, grid


def _wanted(a, b, outer):
    if a < 0 and b < 0:
        return False
    return outer or (a >= 0 and b >= 0)


def _samples(lo, hi, max_step=0.25):
    count = max(2, int(math.ceil(abs(hi - lo) / max_step)) + 1)
    return np.linspace(lo, hi, count)


def _majority(labels):
    """One 3x3 majority pass over labels >= 0 (outside cells stay -1)."""
    out = labels.copy()
    h, w = labels.shape
    pad = np.pad(labels, 1, constant_values=-1)
    for j in range(h):
        for i in range(w):
            if labels[j, i] < 0:
                continue
            win = pad[j:j + 3, i:i + 3].ravel()
            win = win[win >= 0]
            vals, counts = np.unique(win, return_counts=True)
            out[j, i] = vals[np.argmax(counts)]
    return out


def grid_label(grid, dirs):
    """Constellation label for directions, looked up in the boundary cell grid (-1 outside)."""
    ra, dec = vec_to_radec(np.asarray(dirs, float).reshape(-1, 3))
    i = np.floor(((ra - grid["ra0"]) % 360.0) / grid["step_ra"]).astype(int)
    j =np.floor((dec - grid["dec0"]) / grid["step_dec"]).astype(int)
    ok = (i >= 0) & (i < grid["n_ra"]) & (j >= 0) & (j < grid["n_dec"])
    out = np.full(len(i), -1, int)
    out[ok] = grid["labels"][j[ok], i[ok]]
    return out
