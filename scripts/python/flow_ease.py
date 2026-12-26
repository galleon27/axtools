"""
Flow Ease - cubic-bezier easing presets for Houdini keyframes.

Select keyframes (or curve segments) in the Animation Editor, then pick a
preset or shape the curve in the editor and press Apply. Every segment
between consecutive selected keys on a channel gets the curve. If only one
key is selected on a channel, only that key's own handles are eased (in
handle from the curve's end, out handle from its start); neighbour keys are
left alone. Keys selected in the timeline are used when nothing is selected
in an Animation Editor.

Curves use CSS-style cubic-bezier(x1, y1, x2, y2) on a normalised 0..1
segment, the same notation Flow uses in After Effects.

The Dynamic presets (Bounce, Elastic, Settle) can't be drawn with one cubic,
so they add keys inside each selected segment, replacing any keys already
between the two selected ones. Amplitude and Count shape them; the Ease side
option doesn't apply. With one key selected, Out presets and Settle use the
segment coming into the key, so the motion lands on it; In and In Out use
the segment leaving it. If that neighbour is missing, the other one is used.
Applying any preset over a Dynamic one replaces it, with one key selected or
two, and selecting one of its in-between keys selects the whole segment.
"""

import json
import math
import os

import hou

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:  # pragma: no cover - older Houdini builds
    from PySide2 import QtCore, QtGui, QtWidgets


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------

# (category, name, (x1, y1, x2, y2)). Values from easings.net / CSS spec.
BUILTIN_PRESETS = [
    ("Basic", "Linear", (1.0 / 3, 1.0 / 3, 2.0 / 3, 2.0 / 3)),
    ("Basic", "Ease", (0.25, 0.1, 0.25, 1.0)),
    ("In", "Ease In", (0.42, 0.0, 1.0, 1.0)),
    ("Out", "Ease Out", (0.0, 0.0, 0.58, 1.0)),
    ("InOut", "Ease In Out", (0.42, 0.0, 0.58, 1.0)),

    ("In", "Sine In", (0.12, 0.0, 0.39, 0.0)),
    ("Out", "Sine Out", (0.61, 1.0, 0.88, 1.0)),
    ("InOut", "Sine In Out", (0.37, 0.0, 0.63, 1.0)),

    ("In", "Quad In", (0.11, 0.0, 0.5, 0.0)),
    ("Out", "Quad Out", (0.5, 1.0, 0.89, 1.0)),
    ("InOut", "Quad In Out", (0.45, 0.0, 0.55, 1.0)),

    ("In", "Cubic In", (0.32, 0.0, 0.67, 0.0)),
    ("Out", "Cubic Out", (0.33, 1.0, 0.68, 1.0)),
    ("InOut", "Cubic In Out", (0.65, 0.0, 0.35, 1.0)),

    ("In", "Quart In", (0.5, 0.0, 0.75, 0.0)),
    ("Out", "Quart Out", (0.25, 1.0, 0.5, 1.0)),
    ("InOut", "Quart In Out", (0.76, 0.0, 0.24, 1.0)),

    ("In", "Quint In", (0.64, 0.0, 0.78, 0.0)),
    ("Out", "Quint Out", (0.22, 1.0, 0.36, 1.0)),
    ("InOut", "Quint In Out", (0.83, 0.0, 0.17, 1.0)),

    ("In", "Expo In", (0.7, 0.0, 0.84, 0.0)),
    ("Out", "Expo Out", (0.16, 1.0, 0.3, 1.0)),
    ("InOut", "Expo In Out", (0.87, 0.0, 0.13, 1.0)),

    ("In", "Circ In", (0.55, 0.0, 1.0, 0.45)),
    ("Out", "Circ Out", (0.0, 0.55, 0.45, 1.0)),
    ("InOut", "Circ In Out", (0.85, 0.0, 0.15, 1.0)),

    ("In", "Back In", (0.36, 0.0, 0.66, -0.56)),
    ("Out", "Back Out", (0.34, 1.56, 0.64, 1.0)),
    ("InOut", "Back In Out", (0.68, -0.6, 0.32, 1.6)),

    # Logistic 1 / (1 + e^(-10(t - 0.5))): mid slope 1 / (1 - x1) ~= 2.5.
    ("InOut", "Sigmoid", (0.6, 0.0, 0.4, 1.0)),

    ("Out", "Overshoot Soft", (0.34, 1.3, 0.64, 1.0)),
    ("Out", "Overshoot Strong", (0.3, 2.0, 0.6, 1.0)),
    ("InOut", "Anticipate", (0.5, -0.5, 0.7, 1.0)),
    ("Out", "Snap", (0.05, 0.7, 0.1, 1.0)),
    ("InOut", "Swift Out", (0.55, 0.0, 0.1, 1.0)),
]

# (category, name, (kind, mode, amplitude, count)). These add keys inside the
# segment: one cubic can't bounce or oscillate.
MULTI_PRESETS = [
    ("Dynamic", "Bounce In", ("bounce", "in", 0.25, 3)),
    ("Dynamic", "Bounce Out", ("bounce", "out", 0.25, 3)),
    ("Dynamic", "Bounce In Out", ("bounce", "inout", 0.25, 3)),
    ("Dynamic", "Elastic In", ("elastic", "in", 0.35, 3)),
    ("Dynamic", "Elastic Out", ("elastic", "out", 0.35, 3)),
    ("Dynamic", "Elastic In Out", ("elastic", "inout", 0.35, 3)),
    ("Dynamic", "Settle", ("elastic", "out", 0.2, 1)),
]
MULTI_KINDS = ("bounce", "elastic")
MULTI_MODES = ("in", "out", "inout")
MULTI_AMP_RANGE = (0.01, 0.9)
MULTI_COUNT_RANGE = (1, 8)

CATEGORIES = ["All", "Basic", "In", "Out", "InOut", "Dynamic", "Custom"]

SIDE_BOTH = "Both"
SIDE_START = "Start key only"
SIDE_END = "End key only"

# Keep handles off the exact segment ends: x == 0 or 1 means infinite slope.
_X_EPS = 0.005
_FRAME_TOL = 1e-4
_RESTORE_DELAY_MS = 100


def _presets_path():
    pref_dir = hou.text.expandString("$HOUDINI_USER_PREF_DIR")
    return os.path.join(pref_dir, "flow_ease_presets.json")


def _parse_user_preset(item):
    """(name, spec) from a JSON entry, or None if it's malformed."""
    try:
        if "multi" in item:
            m = item["multi"]
            if m["kind"] not in MULTI_KINDS or m["mode"] not in MULTI_MODES:
                return None
            amp, count = _clamp_multi(m["amplitude"], m["count"])
            return item["name"], (m["kind"], m["mode"], amp, count)
        bez = tuple(float(v) for v in item["bezier"])
        return (item["name"], bez) if len(bez) == 4 else None
    except (KeyError, TypeError, ValueError):
        return None


def load_user_presets():
    """Return a list of (name, spec) saved by the user.

    spec is (x1, y1, x2, y2) or a multi-key (kind, mode, amplitude, count).
    """
    path = _presets_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [p for p in map(_parse_user_preset, data) if p is not None]
    except (OSError, ValueError, TypeError):
        return []


def save_user_presets(presets):
    data = []
    for name, spec in presets:
        if is_multi(spec):
            kind, mode, amp, count = spec
            data.append({"name": name, "multi": {
                "kind": kind, "mode": mode, "amplitude": amp, "count": count}})
        else:
            data.append({"name": name, "bezier": list(spec)})
    with open(_presets_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------
# Bezier <-> Houdini tangent conversion
# ---------------------------------------------------------------------------
#
# Houdini's bezier() segment uses, per side, a slope (value/second) and an
# accel, where accel is the 2D length of the tangent handle measured in
# (seconds, value) space. So a handle with time extent w and slope s has
# accel = w * sqrt(1 + s^2). (Verified against hython evaluation.)

def clamp_bezier(bez):
    x1, y1, x2, y2 = bez
    x1 = min(max(x1, _X_EPS), 1.0 - _X_EPS)
    x2 = min(max(x2, _X_EPS), 1.0 - _X_EPS)
    return x1, y1, x2, y2


def bezier_to_tangents(bez, dt, dv):
    """Map a normalised cubic-bezier onto a segment of dt seconds / dv units.

    Returns ((out_slope, out_accel), (in_slope, in_accel)) where "out" is the
    start key's outgoing tangent and "in" is the end key's incoming tangent.
    """
    x1, y1, x2, y2 = clamp_bezier(bez)
    w_out = x1 * dt
    w_in = (1.0 - x2) * dt
    s_out = (y1 * dv) / w_out
    s_in = ((1.0 - y2) * dv) / w_in
    a_out = w_out * math.sqrt(1.0 + s_out * s_out)
    a_in = w_in * math.sqrt(1.0 + s_in * s_in)
    return (s_out, a_out), (s_in, a_in)


def tangents_to_bezier(out_tan, in_tan, dt, dv):
    """Inverse of bezier_to_tangents. Returns (x1, y1, x2, y2)."""
    s_out, a_out = out_tan
    s_in, a_in = in_tan
    w_out = a_out / math.sqrt(1.0 + s_out * s_out)
    w_in = a_in / math.sqrt(1.0 + s_in * s_in)
    x1 = w_out / dt
    x2 = 1.0 - w_in / dt
    if abs(dv) < 1e-12:
        # Flat segment: the value axis carries no information.
        y1, y2 = 0.0, 1.0
    else:
        y1 = s_out * w_out / dv
        y2 = 1.0 - s_in * w_in / dv
    return x1, y1, x2, y2


def bezier_point(bez, s):
    x1, y1, x2, y2 = bez
    u = 1.0 - s
    x = 3 * u * u * s * x1 + 3 * u * s * s * x2 + s ** 3
    y = 3 * u * u * s * y1 + 3 * u * s * s * y2 + s ** 3
    return x, y


# ---------------------------------------------------------------------------
# Multi-key curves (bounce, elastic)
# ---------------------------------------------------------------------------
#
# A multi-key curve is a list of (t, v, slope_in, slope_out) points on the
# normalised 0..1 segment. Between two points the curve is a cubic Hermite,
# which is a bezier with handles at 1/3 of the sub-interval, so it maps 1:1
# onto Houdini bezier() keys. A Hermite with matching end slopes reproduces a
# parabola exactly, so bounces are exact; elastic is a close fit.

def is_multi(spec):
    """True if a preset spec is a multi-key spec (kind, mode, amp, count)."""
    return isinstance(spec[0], str)


def _clamp_multi(amp, count):
    return min(max(float(amp), MULTI_AMP_RANGE[0]), MULTI_AMP_RANGE[1]), \
        min(max(int(count), MULTI_COUNT_RANGE[0]), MULTI_COUNT_RANGE[1])


def _bounce_out_points(amp, count):
    """Fall from 0 onto a floor at 1, then `count` bounces of height amp**k."""
    heights = [amp ** k for k in range(1, count + 1)]
    halves = [1.0] + [math.sqrt(h) for h in heights]   # half-arc durations
    scale = 1.0 / (halves[0] + 2.0 * sum(halves[1:]))

    points = [(0.0, 0.0, 0.0, 0.0)]
    t = halves[0] * scale
    impact_in = 2.0 / (halves[0] * scale)              # 2h/d, h=1
    for h, d in zip(heights, halves[1:]):
        speed = 2.0 * h / (d * scale)
        points.append((t, 1.0, impact_in, -speed))
        t += d * scale
        points.append((t, 1.0 - h, 0.0, 0.0))
        t += d * scale
        impact_in = speed
    points.append((1.0, 1.0, impact_in, 0.0))
    return points


def _elastic_out_points(amp, count):
    """f(t) = 1 - e^(-kt) cos(wt): `count` overshoots, first one about amp.

    Keys sit at every crossing of 1 and every extremum. w = (count + 0.5)pi
    puts the last crossing exactly on t = 1.
    """
    w = (count + 0.5) * math.pi
    k = -math.log(amp) * w / math.pi

    def f(t):
        return 1.0 - math.exp(-k * t) * math.cos(w * t)

    def df(t):
        return math.exp(-k * t) * (k * math.cos(w * t) + w * math.sin(w * t))

    times = [0.0]
    phase = math.atan(k / w)
    for j in range(1, count + 1):
        times.append((j - 0.5) * math.pi / w)          # crossing
        times.append((j * math.pi - phase) / w)        # extremum
    times.append(1.0)
    points = []
    for t in times:
        s = df(t)
        points.append((t, f(t), s, s))
    points[-1] = (1.0, 1.0, points[-1][2], 0.0)
    return points


def multikey_points(kind, mode, amp, count):
    """Points for a multi-key preset. kind: bounce/elastic; mode: in/out/inout."""
    amp, count = _clamp_multi(amp, count)
    out = (_bounce_out_points if kind == "bounce" else _elastic_out_points)(amp, count)
    if mode == "out":
        return out
    mirrored = [(1.0 - t, 1.0 - v, so, si) for t, v, si, so in reversed(out)]
    if mode == "in":
        return mirrored
    first = [(t * 0.5, v * 0.5, si, so) for t, v, si, so in mirrored]
    second = [(0.5 + t * 0.5, 0.5 + v * 0.5, si, so) for t, v, si, so in out]
    mid = (0.5, 0.5, first[-1][2], second[0][3])
    return first[:-1] + [mid] + second[1:]


def eval_multikey(points, t):
    """Evaluate the Hermite curve through points at t in 0..1."""
    for (t0, v0, _, m0), (t1, v1, m1, _) in zip(points, points[1:]):
        if t <= t1 or t1 >= 1.0:
            h = t1 - t0
            if h <= 0:
                return v1
            u = min(max((t - t0) / h, 0.0), 1.0)
            u2, u3 = u * u, u * u * u
            return ((2 * u3 - 3 * u2 + 1) * v0 + (u3 - 2 * u2 + u) * h * m0
                    + (-2 * u3 + 3 * u2) * v1 + (u3 - u2) * h * m1)
    return points[-1][1]


def sample_spec(spec, steps=64):
    """(x, y) samples of a bezier or multi-key spec, for drawing."""
    if is_multi(spec):
        points = multikey_points(*spec)
        return [(i / float(steps), eval_multikey(points, i / float(steps)))
                for i in range(steps + 1)]
    return [bezier_point(spec, i / float(steps)) for i in range(steps + 1)]


# ---------------------------------------------------------------------------
# Keyframe access
# ---------------------------------------------------------------------------

def _out_tangent(key):
    """(slope, accel) leaving the key, or None if the key doesn't store one."""
    try:
        return key.slope(), key.accel()
    except hou.KeyframeValueNotSet:
        return None


def _in_tangent(key):
    """(slope, accel) entering the key, or None if the key doesn't store one."""
    try:
        slope = key.slope() if key.isSlopeTied() else key.inSlope()
        accel = key.accel() if key.isAccelTied() else key.inAccel()
        return slope, accel
    except hou.KeyframeValueNotSet:
        return None


def _in_value(key):
    return key.value() if key.isValueTied() else key.inValue()


# Keys made in the UI default to auto slope, which makes Houdini recompute the
# tangents and ignore any slope/accel we set. Turn it off per side first.

def _set_out(key, slope, accel):
    key.setSlopeAuto(False)
    key.setSlope(slope)
    key.setAccel(accel)


def _set_in(key, slope, accel):
    key.setInSlopeAuto(False)
    key.setInSlope(slope)
    key.setInAccel(accel)


def _animation_editors():
    """All Animation Editor (channel editor) pane tabs, docked or floating."""
    if not hou.isUIAvailable():
        return []
    tabs = list(hou.ui.paneTabs())
    for panel in hou.ui.floatingPanels():
        tabs.extend(panel.paneTabs())
    editors, seen = [], set()
    for tab in tabs:
        if tab.type() != hou.paneTabType.ChannelEditor or tab.name() in seen:
            continue
        seen.add(tab.name())
        editors.append(tab)
    return editors


def _editor_selection():
    """Selected keys and segments from every Animation Editor.

    Returns ({parm: set_of_key_frames}, {parm: set_of_(f0, f1)_segments}).
    """
    keys, segments = {}, {}
    for editor in _animation_editors():
        try:
            graph = editor.graph()
        except hou.Error:
            continue

        for parm, sel_keys in graph.selectedKeyframes().items():
            keys.setdefault(parm, set()).update(round(k.frame(), 6) for k in sel_keys)

        # Segments clicked directly on the curve (no keys selected).
        try:
            selection = graph.selection()
        except hou.Error:
            selection = ()
        for sel in selection:
            try:
                parm = sel.parm() or hou.parm(sel.path())
                flags = sel.segments()
            except (hou.Error, AttributeError):
                continue
            if parm is None or not any(flags):
                continue
            frames = [k.frame() for k in sel.keyframes()]
            for i, flag in enumerate(flags[:len(frames) - 1]):
                if flag:
                    segments.setdefault(parm, set()).add(
                        (round(frames[i], 6), round(frames[i + 1], 6)))
    return keys, segments


def _selected_segments():
    """Yield (parm, [(start_frame, end_frame), ...], single_key_frame).

    single_key_frame is the frame of the only selected key on a channel with
    no selected segments (spans is then empty), else None. Uses the Animation
    Editor selection; falls back to keys selected in the timeline when
    nothing is selected in an Animation Editor.
    """
    keys, segments = _editor_selection()
    if not keys and not segments:
        try:
            keys = {parm: {round(k.frame(), 6) for k in sel_keys}
                    for parm, sel_keys in hou.playbar.selectedKeyframes().items()}
        except (AttributeError, hou.Error):
            keys = {}

    for parm in set(keys) | set(segments):
        spans = set(segments.get(parm, ()))
        frames = sorted(keys.get(parm, ()))
        if len(frames) == 1 and not spans:
            yield parm, [], frames[0]
            continue
        spans.update(zip(frames[:-1], frames[1:]))
        if spans:
            yield parm, sorted(spans), None


def _save_selection():
    """[(graph, {parm_path: [selected key frames]})] per Animation Editor."""
    saved = []
    for editor in _animation_editors():
        try:
            graph = editor.graph()
            channels = {parm.path(): [k.frame() for k in keys]
                        for parm, keys in graph.selectedKeyframes().items()
                        if keys}
        except hou.Error:
            continue
        if channels:
            saved.append((graph, channels))
    return saved


def _restore_selection(saved):
    """Reselect the keys _save_selection recorded, matching them by frame.

    Adding or deleting keys drops the selection, so it's rebuilt from scratch.
    A selected key that no longer exists passes its selection to the ends of
    the segment it was in.
    """
    for graph, channels in saved:
        try:
            selection = []
            for path, wanted in channels.items():
                parm = hou.parm(path)
                if parm is None:
                    continue
                frames = [k.frame() for k in parm.keyframes()]
                generated = _generated_interior(parm)
                ends = [i for i, f in enumerate(frames)
                        if not any(_near(f, g) for g in generated)]
                indices = set()
                for frame in wanted:
                    hits = [i for i, f in enumerate(frames) if _near(f, frame)]
                    if not hits:
                        hits = [i for i in ends if frames[i] < frame][-1:] \
                            + [i for i in ends if frames[i] > frame][:1]
                    indices.update(hits)
                # Starts empty; selectValues takes key indices, not flags.
                # (The flag accessors of graph.selection() entries read empty.)
                sel = hou.ChannelGraphSelection(path, [0] * len(frames))
                sel.selectValues(sorted(indices))
                selection.append(sel)
            graph.setSelection(selection)
        except hou.Error:
            continue


def _restore_selection_later(saved):
    """Restore after the editor has refreshed its channels.

    That happens on a later UI update (about 15 ms in testing) and drops the
    selection, so restoring straight away doesn't stick.
    """
    if saved:
        QtCore.QTimer.singleShot(_RESTORE_DELAY_MS, lambda: _restore_selection(saved))


# ---------------------------------------------------------------------------
# Generated keys
# ---------------------------------------------------------------------------
#
# Keys added by a multi-key preset are recorded in the node's user data as
# {parm_name: [[f0, f1, [interior frames]], ...]}. A record counts only while
# the keys strictly between f0 and f1 are exactly its interior frames, so
# moved, added or deleted keys simply switch it off. Records are kept (capped)
# rather than pruned, so an undo that brings old keys back revives its record.

_GEN_KEY = "flow_ease_generated"
_GEN_MAX = 32


def _near(a, b):
    return abs(a - b) < _FRAME_TOL


def _gen_data(node):
    try:
        data = json.loads(node.userData(_GEN_KEY) or "{}")
    except (ValueError, TypeError, hou.Error):
        return {}
    return data if isinstance(data, dict) else {}


def _generated_spans(parm):
    """[(f0, f1, interior_frames)] for parm's generated segments still intact."""
    records = _gen_data(parm.node()).get(parm.name(), [])
    frames = sorted(k.frame() for k in parm.keyframes())
    spans = []
    for rec in records:
        try:
            f0, f1 = float(rec[0]), float(rec[1])
            interior = sorted(float(f) for f in rec[2])
        except (TypeError, ValueError, IndexError):
            continue
        if not interior or not any(_near(f, f0) for f in frames) \
                or not any(_near(f, f1) for f in frames):
            continue
        between = [f for f in frames if f0 + _FRAME_TOL < f < f1 - _FRAME_TOL]
        if len(between) == len(interior) and all(map(_near, between, interior)):
            spans.append((f0, f1, between))
    return spans


def _record_generated(parm, f0, f1, interior):
    node = parm.node()
    data = _gen_data(node)
    records = [r for r in data.get(parm.name(), [])
               if not (isinstance(r, list) and len(r) == 3
                       and r[0] == f0 and r[1] == f1 and r[2] == interior)]
    records.append([f0, f1, interior])
    data[parm.name()] = records[-_GEN_MAX:]
    try:
        node.setUserData(_GEN_KEY, json.dumps(data))
    except hou.Error:
        pass   # e.g. locked node: re-applying then needs both keys selected


def _generated_interior(parm):
    return [f for _, _, interior in _generated_spans(parm) for f in interior]


def _clear_generated(parm, f0, f1):
    """Delete the in-between keys of generated segments inside [f0, f1]."""
    for g0, g1, interior in _generated_spans(parm):
        if g0 >= f0 - _FRAME_TOL and g1 <= f1 + _FRAME_TOL:
            for f in interior:
                parm.deleteKeyframeAtFrame(f)


def _resolve_generated(parm, spans, single):
    """Map a selection touching generated keys onto whole generated segments.

    A selected in-between key stands for its whole segment, and span ends that
    fall on in-between keys are moved to the segment's ends. Returns
    (spans, single) in the form _selected_segments yields.
    """
    records = _generated_spans(parm)
    if not records:
        return spans, single

    def owner(f):
        return next((r for r in records if any(_near(f, x) for x in r[2])), None)

    if single is not None:
        rec = owner(single)
        return ([(rec[0], rec[1])], None) if rec else ([], single)
    out = set()
    for a, b in spans:
        ra, rb = owner(a), owner(b)
        if ra:
            out.add((ra[0], ra[1]))
            a = ra[0] if b <= ra[1] + _FRAME_TOL else ra[1]
        if rb:
            out.add((rb[0], rb[1]))
            b = rb[1] if a >= rb[0] - _FRAME_TOL else rb[0]
        if b - a > _FRAME_TOL:
            out.add((a, b))
    return sorted(out), None


def _neighbour_keys(parm, frame):
    """(prev, key, next) around frame, skipping generated in-between keys."""
    skip = _generated_interior(parm)
    keys = sorted((k for k in parm.keyframes()
                   if not any(_near(k.frame(), f) for f in skip)),
                  key=lambda k: k.frame())
    idx = next((i for i, k in enumerate(keys) if _near(k.frame(), frame)), None)
    if idx is None:
        return None, None, None
    return (keys[idx - 1] if idx > 0 else None, keys[idx],
            keys[idx + 1] if idx + 1 < len(keys) else None)


def apply_easing_to_segments(segments, bez, side=SIDE_BOTH):
    """Apply a bezier to explicit segments.

    Generated in-between keys inside a segment are removed first.
    segments: iterable of (parm, [(start_frame, end_frame), ...]).
    Returns (segments_done, list_of_error_strings).
    """
    done = 0
    errors = []

    for parm, spans in segments:
        for f0, f1 in spans:
            _clear_generated(parm, f0, f1)
        keys = {round(k.frame(), 6): k for k in parm.keyframes()}

        def find(frame):
            for f, k in keys.items():
                if abs(f - frame) < _FRAME_TOL:
                    return k
            return None

        touched = {}
        for f0, f1 in spans:
            k0 = touched.get(f0) or find(f0)
            k1 = touched.get(f1) or find(f1)
            if k0 is None or k1 is None:
                continue
            dt = k1.time() - k0.time()
            if dt <= 0:
                continue
            dv = _in_value(k1) - k0.value()
            (s_out, a_out), (s_in, a_in) = bezier_to_tangents(bez, dt, dv)

            if side in (SIDE_BOTH, SIDE_START):
                # Pin the incoming side first so a tied tangent doesn't
                # drag the previous segment along with the new out tangent.
                in_tan = _in_tangent(k0)
                if in_tan is not None:
                    _set_in(k0, *in_tan)
                _set_out(k0, s_out, a_out)
            k0.setExpression("bezier()", hou.exprLanguage.Hscript)

            if side in (SIDE_BOTH, SIDE_END):
                out_tan = _out_tangent(k1)
                if out_tan is not None:
                    _set_out(k1, *out_tan)
                _set_in(k1, s_in, a_in)

            touched[f0] = k0
            touched[f1] = k1
            done += 1

        for key in touched.values():
            try:
                parm.setKeyframe(key)
            except hou.Error as e:
                errors.append("%s: %s" % (parm.path(), e.instanceMessage()))

    return done, errors


def apply_easing_to_key(parm, frame, bez, side=SIDE_BOTH):
    """Ease only the handles of the key at frame; neighbour keys are kept.

    The out handle takes the bezier's start handle over the key's outgoing
    segment, the in handle takes its end handle over the incoming segment.
    "Start key only" sets just the out handle, "End key only" just the in.
    A neighbouring segment made by a multi-key preset is replaced whole by
    the bezier, since its other end still has a bounce/elastic handle.
    Returns True if anything was set.
    """
    prev, key, nxt = _neighbour_keys(parm, frame)
    if key is None:
        return False

    generated = {(g0, g1) for g0, g1, _ in _generated_spans(parm)}

    def gen_span(a, b):
        return next((s for s in generated
                     if _near(s[0], a.frame()) and _near(s[1], b.frame())), None)

    whole = []
    if side in (SIDE_BOTH, SIDE_START) and nxt is not None:
        span = gen_span(key, nxt)
        if span:
            whole.append(span)
            nxt = None
    if side in (SIDE_BOTH, SIDE_END) and prev is not None:
        span = gen_span(prev, key)
        if span:
            whole.append(span)
            prev = None
    if whole:
        apply_easing_to_segments([(parm, whole)], bez, SIDE_BOTH)
        _, key, _ = _neighbour_keys(parm, frame)   # re-read the updated key

    # Pin both sides first so a tied tangent can't drag the other side.
    in_tan, out_tan = _in_tangent(key), _out_tangent(key)
    if in_tan is not None:
        _set_in(key, *in_tan)
    if out_tan is not None:
        _set_out(key, *out_tan)

    changed = False
    if side in (SIDE_BOTH, SIDE_START) and nxt is not None:
        dt = nxt.time() - key.time()
        if dt > 0:
            (s_out, a_out), _ = bezier_to_tangents(
                bez, dt, _in_value(nxt) - key.value())
            _set_out(key, s_out, a_out)
            key.setExpression("bezier()", hou.exprLanguage.Hscript)
            changed = True
    if side in (SIDE_BOTH, SIDE_END) and prev is not None:
        dt = key.time() - prev.time()
        if dt > 0:
            _, (s_in, a_in) = bezier_to_tangents(
                bez, dt, _in_value(key) - prev.value())
            _set_in(key, s_in, a_in)
            if prev.expression() != "bezier()":
                prev.setExpression("bezier()", hou.exprLanguage.Hscript)
                parm.setKeyframe(prev)
            changed = True

    if changed:
        parm.setKeyframe(key)
    return changed or bool(whole)


def _handle(slope, width):
    """(slope, accel) for a handle `width` seconds long."""
    return slope, width * math.sqrt(1.0 + slope * slope)


def apply_multikey_to_segments(segments, points):
    """Replace each segment with the multi-key curve `points`.

    Keys strictly inside a segment are deleted, then one key is added per
    interior point. segments: iterable of (parm, [(start_frame, end_frame)]).
    Returns (segments_done, list_of_error_strings).
    """
    done = 0
    errors = []
    for parm, spans in segments:
        # Last span first: a span only touches keys inside it and its ends.
        for f0, f1 in sorted(spans, reverse=True):
            try:
                keys = parm.keyframes()
                k0 = next((k for k in keys if abs(k.frame() - f0) < _FRAME_TOL), None)
                k1 = next((k for k in keys if abs(k.frame() - f1) < _FRAME_TOL), None)
                if k0 is None or k1 is None:
                    continue
                dt = k1.time() - k0.time()
                if dt <= 0:
                    continue
                dv = _in_value(k1) - k0.value()
                rate = dv / dt

                for k in keys:
                    if k0.frame() + _FRAME_TOL < k.frame() < k1.frame() - _FRAME_TOL:
                        parm.deleteKeyframeAtFrame(k.frame())

                last = len(points) - 1
                interior = []
                for i, (t, v, s_in, s_out) in enumerate(points):
                    w_in = (t - points[i - 1][0]) * dt / 3.0 if i > 0 else 0.0
                    w_out = (points[i + 1][0] - t) * dt / 3.0 if i < last else 0.0
                    if i == 0:
                        key = k0
                        in_tan = _in_tangent(key)
                        if in_tan is not None:
                            _set_in(key, *in_tan)
                        _set_out(key, *_handle(s_out * rate, w_out))
                        key.setExpression("bezier()", hou.exprLanguage.Hscript)
                    elif i == last:
                        key = k1
                        out_tan = _out_tangent(key)
                        if out_tan is not None:
                            _set_out(key, *out_tan)
                        _set_in(key, *_handle(s_in * rate, w_in))
                    else:
                        key = hou.Keyframe()
                        key.setFrame(k0.frame() + t * (k1.frame() - k0.frame()))
                        key.setValue(k0.value() + v * dv)
                        key.setExpression("bezier()", hou.exprLanguage.Hscript)
                        _set_out(key, *_handle(s_out * rate, w_out))
                        _set_in(key, *_handle(s_in * rate, w_in))
                        interior.append(key.frame())
                    parm.setKeyframe(key)
                # Read frames back: Houdini may round them when storing.
                stored = [k.frame() for k in parm.keyframes()
                          if any(_near(k.frame(), f) for f in interior)]
                _record_generated(parm, k0.frame(), k1.frame(), sorted(stored))
                done += 1
            except hou.Error as e:
                errors.append("%s: %s" % (parm.path(), e.instanceMessage()))
    return done, errors


def _single_key_span(parm, frame, mode):
    """Segment a multi-key preset uses when only the key at frame is selected.

    Out presets land on the key (incoming segment); In and In Out leave it
    (outgoing segment). Falls back to the other side; None if neither exists.
    Generated in-between keys are skipped, so re-applying replaces them.
    """
    prev, key, nxt = _neighbour_keys(parm, frame)
    if key is None:
        return None
    f = key.frame()
    incoming = (prev.frame(), f) if prev is not None else None
    outgoing = (f, nxt.frame()) if nxt is not None else None
    if mode == "out":
        return incoming or outgoing
    return outgoing or incoming


def apply_easing(bez, side=SIDE_BOTH, multi=None):
    """Apply a bezier to the selected keyframes as one undo step.

    multi: optional (kind, mode, amplitude, count); applies that multi-key
    curve instead of bez, ignoring side.
    Returns (segments_done, keys_done, list_of_error_strings).
    """
    selection = list(_selected_segments())
    if not selection:
        return 0, 0, ["Select keys or segments in the Animation Editor."]
    selection = [(parm,) + _resolve_generated(parm, s, single)
                 for parm, s, single in selection]
    spans = [(parm, s) for parm, s, single in selection if s]
    singles = [(parm, single) for parm, _, single in selection
               if single is not None]
    keys_done = 0
    errors = []
    saved = _save_selection()
    if multi is not None:
        for parm, frame in singles:
            span = _single_key_span(parm, frame, multi[1])
            if span is None:
                errors.append("%s: no neighbouring key to ease towards." % parm.path())
            else:
                spans.append((parm, [span]))
        with hou.undos.group("Flow Ease"):
            done, more = apply_multikey_to_segments(spans, multikey_points(*multi))
        _restore_selection_later(saved)
        return done, 0, errors + more
    with hou.undos.group("Flow Ease"):
        done, errors = apply_easing_to_segments(spans, bez, side)
        for parm, frame in singles:
            try:
                keys_done += apply_easing_to_key(parm, frame, bez, side)
            except hou.Error as e:
                errors.append("%s: %s" % (parm.path(), e.instanceMessage()))
    _restore_selection_later(saved)
    return done, keys_done, errors


def read_easing_from_selection():
    """Return the bezier of the first selected segment, or None.

    For a single selected key, reads the segment leaving it (or entering it,
    if it's the last key).
    """
    for parm, spans, single in _selected_segments():
        keys = parm.keyframes()
        if single is not None:
            frames = sorted(k.frame() for k in keys)
            later = [f for f in frames if f > single + _FRAME_TOL]
            earlier = [f for f in frames if f < single - _FRAME_TOL]
            if later:
                spans = [(single, later[0])]
            elif earlier:
                spans = [(earlier[-1], single)]
        for f0, f1 in spans:
            k0 = next((k for k in keys if abs(k.frame() - f0) < _FRAME_TOL), None)
            k1 = next((k for k in keys if abs(k.frame() - f1) < _FRAME_TOL), None)
            if k0 is None or k1 is None:
                continue
            out_tan, in_tan = _out_tangent(k0), _in_tangent(k1)
            if out_tan is None or in_tan is None:
                continue
            try:
                return tangents_to_bezier(
                    out_tan, in_tan,
                    k1.time() - k0.time(), _in_value(k1) - k0.value())
            except ZeroDivisionError:
                continue
    return None


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def _curve_path(samples, to_screen):
    path = QtGui.QPainterPath()
    path.moveTo(to_screen(*samples[0]))
    for x, y in samples[1:]:
        path.lineTo(to_screen(x, y))
    return path


def make_thumbnail(spec, size=56):
    """Thumbnail of a bezier or multi-key spec."""
    samples = sample_spec(spec, 48)
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtGui.QColor(38, 38, 38))
    lo = min(0.0, min(y for _, y in samples))
    hi = max(1.0, max(y for _, y in samples))
    pad = 7

    def to_screen(x, y):
        sx = pad + x * (size - 2 * pad)
        sy = size - pad - (y - lo) / (hi - lo) * (size - 2 * pad)
        return QtCore.QPointF(sx, sy)

    p = QtGui.QPainter(pixmap)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(QtGui.QPen(QtGui.QColor(70, 70, 70), 1))
    p.drawLine(to_screen(0, 0), to_screen(1, 0))
    p.drawLine(to_screen(0, 1), to_screen(1, 1))
    p.setPen(QtGui.QPen(QtGui.QColor(255, 170, 60), 2))
    p.drawPath(_curve_path(samples, to_screen))
    p.end()
    return pixmap


class CurveEditor(QtWidgets.QWidget):
    """Draggable cubic-bezier editor."""

    changed = QtCore.Signal(tuple)

    HANDLE_R = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bez = (0.65, 0.0, 0.35, 1.0)
        self._preview = None   # multi-key samples; shown instead of the bezier
        self._drag = None
        self._lo, self._hi = -0.25, 1.25
        self.setMinimumSize(180, 180)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def bezier(self):
        return self._bez

    def set_bezier(self, bez, emit=False):
        self._bez = tuple(float(v) for v in bez)
        if self._drag is None:
            self._fit_range()
        self.update()
        if emit:
            self.changed.emit(self._bez)

    def set_preview(self, spec):
        """Show a multi-key spec (read-only), or None to edit the bezier again."""
        self._preview = sample_spec(spec, 200) if spec is not None else None
        self._drag = None
        self._fit_range()
        self.update()

    def _fit_range(self):
        if self._preview is not None:
            ys = [y for _, y in self._preview]
        else:
            ys = [self._bez[1], self._bez[3]]
        self._lo = min(-0.25, min(ys) - 0.15)
        self._hi = max(1.25, max(ys) + 0.15)

    def _frame(self):
        m = 14
        r = self.rect().adjusted(m, m, -m, -m)
        # Keep the unit square roughly square.
        span = self._hi - self._lo
        w = min(r.width(), r.height() / span)
        h = w * span
        left = r.left() + (r.width() - w) / 2.0
        top = r.top() + (r.height() - h) / 2.0
        return QtCore.QRectF(left, top, w, h)

    def _to_screen(self, x, y):
        f = self._frame()
        return QtCore.QPointF(f.left() + x * f.width(),
                              f.bottom() - (y - self._lo) / (self._hi - self._lo) * f.height())

    def _from_screen(self, pt):
        f = self._frame()
        x = (pt.x() - f.left()) / f.width()
        y = self._lo + (f.bottom() - pt.y()) / f.height() * (self._hi - self._lo)
        return x, y

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(32, 32, 32))

        grid = QtGui.QPen(QtGui.QColor(55, 55, 55), 1)
        p.setPen(grid)
        for i in range(5):
            t = i / 4.0
            p.drawLine(self._to_screen(t, self._lo), self._to_screen(t, self._hi))
            p.drawLine(self._to_screen(0, t), self._to_screen(1, t))
        p.setPen(QtGui.QPen(QtGui.QColor(95, 95, 95), 1))
        p.drawLine(self._to_screen(0, 0), self._to_screen(1, 0))
        p.drawLine(self._to_screen(0, 1), self._to_screen(1, 1))

        x1, y1, x2, y2 = self._bez
        p0, p1 = self._to_screen(0, 0), self._to_screen(x1, y1)
        p2, p3 = self._to_screen(x2, y2), self._to_screen(1, 1)

        if self._preview is not None:
            p.setPen(QtGui.QPen(QtGui.QColor(255, 170, 60), 2.5))
            p.drawPath(_curve_path(self._preview, self._to_screen))
            p.setPen(QtCore.Qt.NoPen)
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(140, 140, 140), 1, QtCore.Qt.DashLine))
            p.drawLine(p0, p1)
            p.drawLine(p3, p2)

            p.setPen(QtGui.QPen(QtGui.QColor(255, 170, 60), 2.5))
            p.drawPath(_curve_path(sample_spec(self._bez), self._to_screen))

            p.setPen(QtCore.Qt.NoPen)
            for pt, color in ((p1, QtGui.QColor(90, 180, 255)),
                              (p2, QtGui.QColor(255, 110, 140))):
                p.setBrush(color)
                p.drawEllipse(pt, self.HANDLE_R, self.HANDLE_R)
        p.setBrush(QtGui.QColor(220, 220, 220))
        for pt in (p0, p3):
            p.drawEllipse(pt, 3.5, 3.5)
        p.end()

    def _hit(self, pos):
        if self._preview is not None:
            return None
        x1, y1, x2, y2 = self._bez
        best, best_d = None, (self.HANDLE_R + 6) ** 2
        for idx, (x, y) in enumerate(((x1, y1), (x2, y2))):
            sp = self._to_screen(x, y)
            d = (sp.x() - pos.x()) ** 2 + (sp.y() - pos.y()) ** 2
            if d < best_d:
                best, best_d = idx, d
        return best

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._drag = self._hit(event.position())

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._drag is None:
            self.setCursor(QtCore.Qt.PointingHandCursor if self._hit(pos) is not None
                           else QtCore.Qt.ArrowCursor)
            return
        x, y = self._from_screen(pos)
        x = min(max(x, 0.0), 1.0)
        y = min(max(y, self._lo), self._hi)
        if event.modifiers() & QtCore.Qt.ShiftModifier:
            x, y = round(x * 20) / 20.0, round(y * 20) / 20.0
        b = list(self._bez)
        b[self._drag * 2] = round(x, 3)
        b[self._drag * 2 + 1] = round(y, 3)
        self.set_bezier(b, emit=True)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            self._drag = None
            self._fit_range()
            self.update()


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

_ROLE_BEZ = QtCore.Qt.UserRole
_ROLE_CUSTOM = QtCore.Qt.UserRole + 1


class FlowPanel(QtWidgets.QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._user_presets = load_user_presets()

        self.editor = CurveEditor()
        self.editor.changed.connect(self._on_editor_changed)

        self.spins = []
        spin_row = QtWidgets.QHBoxLayout()
        for label in ("x1", "y1", "x2", "y2"):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setSingleStep(0.01)
            if label.startswith("x"):
                spin.setRange(0.0, 1.0)
            else:
                spin.setRange(-3.0, 4.0)
            spin.valueChanged.connect(self._on_spin_changed)
            spin_row.addWidget(QtWidgets.QLabel(label))
            spin_row.addWidget(spin, 1)
            self.spins.append(spin)

        # Parameters of the current multi-key preset (bounce/elastic).
        self._multi = None   # (kind, mode) while a multi-key preset is loaded
        self.amp_spin = QtWidgets.QDoubleSpinBox()
        self.amp_spin.setDecimals(2)
        self.amp_spin.setSingleStep(0.05)
        self.amp_spin.setRange(*MULTI_AMP_RANGE)
        self.amp_spin.setToolTip(
            "Bounce: height of the first bounce, as a fraction of the move.\n"
            "Each later bounce is this fraction of the one before.\n"
            "Elastic: damping. Higher values make larger overshoots that "
            "die out more slowly.")
        self.count_spin = QtWidgets.QSpinBox()
        self.count_spin.setRange(*MULTI_COUNT_RANGE)
        self.count_spin.setToolTip("Number of bounces or overshoots.")
        self.amp_spin.valueChanged.connect(self._on_multi_changed)
        self.count_spin.valueChanged.connect(self._on_multi_changed)
        self.multi_row = QtWidgets.QWidget()
        multi_layout = QtWidgets.QHBoxLayout(self.multi_row)
        multi_layout.setContentsMargins(0, 0, 0, 0)
        multi_layout.addWidget(QtWidgets.QLabel("Amplitude"))
        multi_layout.addWidget(self.amp_spin, 1)
        multi_layout.addWidget(QtWidgets.QLabel("Count"))
        multi_layout.addWidget(self.count_spin, 1)
        self.multi_row.setVisible(False)

        self.category = QtWidgets.QComboBox()
        self.category.addItems(CATEGORIES)
        self.category.currentTextChanged.connect(self._populate)

        self.apply_on_click = QtWidgets.QCheckBox("Auto Apply")
        self.apply_on_click.setChecked(True)
        self.apply_on_click.setToolTip(
            "Apply a preset to the selected keys as soon as it's clicked.\n"
            "Off: click loads the preset, double-click applies.")

        filter_row = QtWidgets.QHBoxLayout()
        filter_row.addWidget(QtWidgets.QLabel("Presets"))
        filter_row.addWidget(self.category, 1)
        filter_row.addWidget(self.apply_on_click)

        self.preset_list = QtWidgets.QListWidget()
        self.preset_list.setViewMode(QtWidgets.QListView.IconMode)
        self.preset_list.setIconSize(QtCore.QSize(56, 56))
        self.preset_list.setGridSize(QtCore.QSize(84, 86))
        self.preset_list.setResizeMode(QtWidgets.QListView.Adjust)
        self.preset_list.setMovement(QtWidgets.QListView.Static)
        self.preset_list.setWordWrap(True)
        self.preset_list.setMinimumHeight(120)
        self.preset_list.itemClicked.connect(self._on_preset_clicked)
        self.preset_list.itemDoubleClicked.connect(self._on_preset_double_clicked)

        self.side = QtWidgets.QComboBox()
        self.side.addItems([SIDE_BOTH, SIDE_START, SIDE_END])
        self.side.setToolTip("Which side of each segment to ease.\n"
                             "Start key only = only the outgoing handle of the first key.\n"
                             "End key only = only the incoming handle of the second key.\n"
                             "With a single key selected: Start = its out handle, "
                             "End = its in handle.")

        apply_btn = QtWidgets.QPushButton("Apply")
        apply_btn.setMinimumHeight(30)
        apply_btn.clicked.connect(self._apply_current)
        read_btn = QtWidgets.QPushButton("Read Keys")
        read_btn.setToolTip("Load the curve of the first selected segment into the editor.")
        read_btn.clicked.connect(self._read_selection)
        save_btn = QtWidgets.QPushButton("Save Preset")
        save_btn.clicked.connect(self._save_preset)
        self.delete_btn = QtWidgets.QPushButton("Delete Preset")
        self.delete_btn.clicked.connect(self._delete_preset)

        action_row = QtWidgets.QHBoxLayout()
        action_row.addWidget(QtWidgets.QLabel("Ease"))
        action_row.addWidget(self.side)
        action_row.addWidget(apply_btn, 1)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.addWidget(read_btn)
        preset_row.addWidget(save_btn)
        preset_row.addWidget(self.delete_btn)

        self.status = QtWidgets.QLabel("")
        self.status.setStyleSheet("color: #999;")

        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        top = QtWidgets.QWidget()
        top_layout = QtWidgets.QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addWidget(self.editor, 1)
        top_layout.addLayout(spin_row)
        top_layout.addWidget(self.multi_row)
        bottom = QtWidgets.QWidget()
        bottom_layout = QtWidgets.QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.addLayout(filter_row)
        bottom_layout.addWidget(self.preset_list, 1)
        splitter.addWidget(top)
        splitter.addWidget(bottom)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(splitter, 1)
        layout.addLayout(action_row)
        layout.addLayout(preset_row)
        layout.addWidget(self.status)

        self._sync_spins(self.editor.bezier())
        self._populate()

    # -- presets ------------------------------------------------------------

    def _populate(self, *_):
        cat = self.category.currentText()
        self.preset_list.clear()
        entries = []
        if cat != "Custom":
            entries += [(n, b, False) for c, n, b in BUILTIN_PRESETS + MULTI_PRESETS
                        if cat == "All" or c == cat]
        if cat in ("All", "Custom"):
            entries += [(n, b, True) for n, b in self._user_presets]
        for name, spec, custom in entries:
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(make_thumbnail(spec)), name)
            item.setData(_ROLE_BEZ, list(spec))
            item.setData(_ROLE_CUSTOM, custom)
            if is_multi(spec):
                tip = ("%s\n%s %s, amplitude %g, count %d\n"
                       "Adds keys inside the segment and replaces any keys "
                       "already there." % ((name,) + tuple(spec)))
            else:
                tip = "%s\ncubic-bezier(%s)" % (name, ", ".join("%g" % v for v in spec))
            item.setToolTip(tip)
            self.preset_list.addItem(item)

    def _on_preset_clicked(self, item):
        spec = tuple(item.data(_ROLE_BEZ))
        if is_multi(spec):
            self._load_multi(spec)
        else:
            self._load(spec)
        if self.apply_on_click.isChecked():
            self._apply_current(label=item.text())

    def _on_preset_double_clicked(self, item):
        if not self.apply_on_click.isChecked():
            self._apply_current(label=item.text())

    def _save_preset(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "Save Preset", "Preset name:")
        name = name.strip()
        if not ok or not name:
            return
        spec = self._current_multi()
        if spec is not None:
            spec = spec[:2] + (round(spec[2], 4), spec[3])
        else:
            spec = tuple(round(v, 4) for v in self.editor.bezier())
        self._user_presets = [(n, b) for n, b in self._user_presets if n != name]
        self._user_presets.append((name, spec))
        try:
            save_user_presets(self._user_presets)
        except OSError as e:
            self._set_status("Could not save presets: %s" % e, error=True)
            return
        self._populate()
        self._set_status("Saved preset '%s'." % name)

    def _delete_preset(self):
        item = self.preset_list.currentItem()
        if item is None or not item.data(_ROLE_CUSTOM):
            self._set_status("Select a custom preset to delete.", error=True)
            return
        name = item.text()
        self._user_presets = [(n, b) for n, b in self._user_presets if n != name]
        try:
            save_user_presets(self._user_presets)
        except OSError as e:
            self._set_status("Could not save presets: %s" % e, error=True)
            return
        self._populate()
        self._set_status("Deleted preset '%s'." % name)

    # -- editor <-> spins ---------------------------------------------------

    def _load(self, bez):
        self._set_multi_mode(None)
        self.editor.set_bezier(bez)
        self._sync_spins(bez)

    def _load_multi(self, spec):
        kind, mode, amp, count = spec
        for spin, value in ((self.amp_spin, amp), (self.count_spin, count)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._set_multi_mode((kind, mode))

    def _set_multi_mode(self, kind_mode):
        """Enter multi-key mode with (kind, mode), or leave it with None."""
        self._multi = kind_mode
        on = kind_mode is not None
        self.multi_row.setVisible(on)
        for spin in self.spins:
            spin.setEnabled(not on)
        self.side.setEnabled(not on)
        self.editor.set_preview(self._current_multi())

    def _current_multi(self):
        if self._multi is None:
            return None
        return self._multi + (self.amp_spin.value(), self.count_spin.value())

    def _on_multi_changed(self, *_):
        self.editor.set_preview(self._current_multi())

    def _sync_spins(self, bez):
        for spin, v in zip(self.spins, bez):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)

    def _on_editor_changed(self, bez):
        self._sync_spins(bez)

    def _on_spin_changed(self, *_):
        self.editor.set_bezier(tuple(s.value() for s in self.spins))

    # -- actions ------------------------------------------------------------

    def _apply_current(self, *_, label=None):
        bez = self.editor.bezier()
        try:
            done, keys_done, errors = apply_easing(
                bez, self.side.currentText(), multi=self._current_multi())
        except hou.Error as e:
            self._set_status(e.instanceMessage(), error=True)
            return
        if errors and not done and not keys_done:
            self._set_status(errors[0], error=True)
            return
        parts = []
        if done or not keys_done:
            parts.append("%d segment%s" % (done, "" if done == 1 else "s"))
        if keys_done:
            parts.append("%d key%s" % (keys_done, "" if keys_done == 1 else "s"))
        msg = "Applied %s to %s." % (label or "curve", " and ".join(parts))
        if errors:
            msg += " %d error(s): %s" % (len(errors), errors[0])
        self._set_status(msg, error=bool(errors))

    def _read_selection(self):
        bez = read_easing_from_selection()
        if bez is None:
            self._set_status("Select at least one keyframe segment.", error=True)
            return
        x1, y1, x2, y2 = bez
        bez = (min(max(x1, 0.0), 1.0), y1, min(max(x2, 0.0), 1.0), y2)
        self._load(tuple(round(v, 4) for v in bez))
        self._set_status("Read curve from keys.")

    def _set_status(self, text, error=False):
        self.status.setStyleSheet("color: %s;" % ("#e87d6a" if error else "#999"))
        self.status.setText(text)


def onCreateInterface():
    return FlowPanel()
