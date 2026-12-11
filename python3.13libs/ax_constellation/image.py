"""Image to ink mask, shape labelling and skeleton thinning (numpy + PIL only).

Arrays are indexed [row, col]; row 0 is the top of the image.
"""
import os
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

# (path, mtime, res, threshold, invert, use_alpha, close_radius) -> (mask, (H, W))
_cache = {}


def clear_cache():
    """Drop all cached masks."""
    _cache.clear()


def _filter(mask, kind, size):
    """Run a PIL rank filter (Max = dilate, Min = erode) on a bool mask."""
    img = Image.fromarray(mask.astype(np.uint8) * 255, "L")
    flt = ImageFilter.MaxFilter(size) if kind == "dilate" else ImageFilter.MinFilter(size)
    return np.asarray(img.filter(flt)) > 127


def load_mask(path, res, threshold, invert, use_alpha, close_radius):
    """Load an image as a bool ink mask. Returns (mask, (H, W)).

    The longest side is resized to `res`. Ink is alpha > threshold when the image has real
    transparency and use_alpha is on, otherwise luminance < threshold. `invert` flips it.
    `close_radius` (pixels) is a morphological closing that fills chalk speckle.
    """
    if not path or not os.path.isfile(path):
        raise OSError("Image not found: %s" % path)
    key = (path, os.path.getmtime(path), res, threshold, invert, use_alpha, close_radius)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    try:
        img = Image.open(path)
        img.load()
    except Exception as ex:
        raise OSError("Could not read %s: %s" % (path, ex))
    scale = float(res) / max(img.size)
    size = (max(1, int(round(img.size[0] * scale))), max(1, int(round(img.size[1] * scale))))
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    rgba = img.convert("RGBA").resize(size, Image.LANCZOS)
    alpha = np.asarray(rgba.getchannel("A")).astype(np.float32) / 255.0
    if use_alpha and has_alpha and alpha.min() < 0.999:
        ink = alpha > threshold
    else:
        lum = np.asarray(rgba.convert("L")).astype(np.float32) / 255.0
        ink = (lum < threshold) & (alpha > 0.5)
    if invert:
        ink = ~ink
    radius = int(round(close_radius))
    if radius > 0:
        k = 2 * radius + 1
        ink = _filter(_filter(ink, "dilate", k), "erode", k)
    result = (ink, ink.shape)
    _cache[key] = result
    return result


def label_components(mask, connectivity=8):
    """Label connected regions. Returns (labels int32, count); background is 0."""
    h, w = mask.shape
    labels = np.zeros((h, w), np.int32)
    if connectivity == 8:
        steps = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    else:
        steps = [(-1, 0), (0, -1), (0, 1), (1, 0)]
    count = 0
    rows, cols = np.nonzero(mask)
    for r0, c0 in zip(rows.tolist(), cols.tolist()):
        if labels[r0, c0]:
            continue
        count += 1
        labels[r0, c0] = count
        queue = deque([(r0, c0)])
        while queue:
            r, c = queue.popleft()
            for dr, dc in steps:
                rr, cc = r + dr, c + dc
                if 0 <= rr < h and 0 <= cc < w and mask[rr, cc] and not labels[rr, cc]:
                    labels[rr, cc] = count
                    queue.append((rr, cc))
    return labels, count


def fill_holes(mask, max_hole_px):
    """Fill background regions that don't touch the border and have at most max_hole_px pixels."""
    labels, count = label_components(~mask, connectivity=4)
    if count == 0:
        return mask
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    border = set(labels[0, :].tolist()) | set(labels[-1, :].tolist()) | \
        set(labels[:, 0].tolist()) | set(labels[:, -1].tolist())
    fill = np.zeros(count + 1, bool)
    for lab in range(1, count + 1):
        if lab not in border and sizes[lab] <= max_hole_px:
            fill[lab] = True
    return mask | fill[labels]


def thickness(mask):
    """Cheap distance transform: how many 3x3 erosions each pixel survives."""
    dist = np.zeros(mask.shape, np.float32)
    cur = mask.copy()
    while cur.any():
        dist += cur
        cur = _filter(cur, "erode", 3)
    return dist


def thin(mask):
    """Zhang-Suen thinning, vectorised. Returns a bool skeleton the same shape as mask."""
    img = np.pad(mask.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            c = img[1:-1, 1:-1]
            p = [img[:-2, 1:-1].astype(np.int16), img[:-2, 2:].astype(np.int16),
                 img[1:-1, 2:].astype(np.int16), img[2:, 2:].astype(np.int16),
                 img[2:, 1:-1].astype(np.int16), img[2:, :-2].astype(np.int16),
                 img[1:-1, :-2].astype(np.int16), img[:-2, :-2].astype(np.int16)]
            b = sum(p)
            a = sum(((p[i] == 0) & (p[(i + 1) % 8] == 1)).astype(np.int16) for i in range(8))
            p2, p4, p6, p8 = p[0], p[2], p[4], p[6]
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            delete = (c == 1) & (b >= 2) & (b <= 6) & (a == 1) & cond
            if delete.any():
                img[1:-1, 1:-1][delete] = 0
                changed = True
        if not changed:
            break
    return img[1:-1, 1:-1] > 0
