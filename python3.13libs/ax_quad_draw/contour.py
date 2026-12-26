"""Contours mode of the AX Quad Draw state.

A line dragged across the reference slices it into a ring, which is bridged to the ring before
it, or to a border picked with a click. A QuadMesh has no bare edges, so a ring with nothing to
join waits here, unsaved.
"""
import hou
import numpy as np

from . import mesh as qm
from . import store
from .cut import CutTool

SAMPLES = 33       # rays cast along a stroke to find which slice it crosses
PHASES = 16        # rotations tried to line a new ring up with the one it joins
MAX_SEGMENTS = 200


class Ring:
    def __init__(self, line, closed):
        self.line = line      # the slice of the reference
        self.closed = closed
        self.turn = 0.0       # rotation added by the user, in segments
        self.mirrored = False  # drawn on the mirrored half


class Band:
    """The latest bridge, kept so its count and rotation can still change."""

    def __init__(self, base, ring, other=None, border=None):
        self.base = base      # mesh without the band
        self.ring = ring
        self.other = other    # the ring it was bridged to,
        self.border = border  # or the point ids of an existing border


class ContourTool:
    def __init__(self, state):
        self.state = state
        self.pending = None
        self.band = None
        self.count = 0  # segments of the pending ring or the latest band
        self.start_ray = None
        self.moved = False
        self.picked = None  # border edge the next ring is bridged to
        self.own = set()    # ids of the points made here, which later rings chain to

    def discard(self):
        """Forget the pending ring and picked border and stop adjusting the latest band."""
        if self.pending is not None or self.picked is not None:
            self.state.overlay.set_selection([], [], [])
        self.pending = self.band = self.picked = None
        self.drop_press()

    def reset(self):
        """Forget which points were made here, when the mode is left."""
        self.own = set()

    def drop_press(self):
        self.start_ray = None
        self.moved = False

    # ---- slicing ---------------------------------------------------------------------------

    def _slice(self, ray):
        """(ring or None, stroke line, mirrored) for a stroke from the press to `ray`."""
        state = self.state
        reference, symmetry, start = state.reference, state.symmetry, self.start_ray
        rays = []
        for i in range(SAMPLES):
            t = i / (SAMPLES - 1.0)
            rays.append((qm.lerp(start.origin, ray.origin, t),
                         qm.normalize(qm.lerp(start.direction, ray.direction, t))))
        hits = [hit[0] for hit in (reference.raycast(o, d) for o, d in rays) if hit]
        ends = [(start.origin, start.direction), (ray.origin, ray.direction)]
        mirrored = sum(map(symmetry.is_negative, hits)) * 2 > len(hits)
        if mirrored:
            ends = [(symmetry.reflect(o), symmetry.reflect_direction(d)) for o, d in ends]
        middle = reference.center()
        a, b = (CutTool._at_depth(o, d, middle) for o, d in ends)
        normal = qm.normalize(qm.cross(qm.sub(b, a), ends[0][1]))
        if not hits or not any(normal):
            return None, [a, b], mirrored
        pieces = reference.slice(a, normal)
        if symmetry.enabled:
            pieces = [part for line, closed in pieces for part in
                      qm.clip_line(line, closed, symmetry.axis, symmetry.origin)]
        if not pieces:
            return None, [a, b], mirrored
        hits = [symmetry.reflect(h) if symmetry.is_negative(h) else h for h in hits]
        votes = [0] * len(pieces)
        arrays = [np.array(line) for line, _ in pieces]
        for hit in hits:
            votes[min(range(len(pieces)),
                      key=lambda i: ((arrays[i] - hit) ** 2).sum(axis=1).min())] += 1
        ring = Ring(*pieces[votes.index(max(votes))])
        ring.mirrored = mirrored
        return ring, [a, b], mirrored

    # ---- building --------------------------------------------------------------------------

    def _default_count(self, closed):
        return max(int(self.state._value("contour_segments", 12)), 3 if closed else 1)

    def _settled(self, positions):
        return list(self.state._settle(dict(enumerate(positions))).values())

    def _points(self, ring, count):
        return self._settled(qm.resample(ring.line, ring.closed, count, ring.turn))

    def _build(self, band, count):
        """The mesh with the band on it, or None if the quads are refused."""
        mesh = band.base.copy()
        if band.border is not None:
            a = band.border
            a_pos = [mesh.points[p] for p in a]
        else:
            a_pos = self._points(band.other, count)
            a = [mesh.add_point(p) for p in a_pos]
        ring = band.ring
        phase = 0.0
        if ring.closed:
            phase = min((i / PHASES for i in range(PHASES)), key=lambda p: qm.match_rings(
                a_pos, qm.resample(ring.line, True, count, p), True)[1])
        b_pos = self._settled(qm.resample(ring.line, ring.closed, count, phase + ring.turn))
        order = qm.match_rings(a_pos, b_pos, ring.closed)[0]
        b = [mesh.add_point(b_pos[i]) for i in order]
        first = qm.mul(qm.add(qm.add(a_pos[0], a_pos[1]),
                              qm.add(b_pos[order[0]], b_pos[order[1]])), 0.25)
        if not mesh.bridge(a, b, ring.closed, self.state.reference.normal(first)):
            return None
        return mesh

    def _commit(self, band, count, label):
        state = self.state
        mesh = self._build(band, count)
        if mesh is None:
            state._message("Can't bridge these rings: the result would be non-manifold.")
            return False
        state.revision = store.save(state.node, mesh, label)
        state._set_mesh(mesh)  # discards this tool's rings
        self.own |= set(mesh.points) - set(band.base.points)
        self.band, self.count = band, count
        return True

    # ---- what a new ring joins -------------------------------------------------------------

    def _joins(self, ring, points):
        """True if a ring is close enough to a run of points to be bridged to it."""
        a, b = qm.centroid(points), qm.centroid(ring.line)
        gap = qm.length(qm.sub(b, a))
        if not ring.closed:
            return gap <= qm.line_length(ring.line)
        if gap < 1e-9:
            return True
        # The line between the centres leaves the surface when the rings are on separate limbs.
        hit = self.state.reference.raycast(a, qm.normalize(qm.sub(b, a)))
        return hit is None or qm.length(qm.sub(hit[0], a)) >= gap

    def _borders(self, closed):
        """Point ids of the mesh's border loops that are closed, or open runs."""
        state, mesh = self.state, self.state.mesh
        corner, skip = state._loop_limits(mesh)
        if closed:
            corner, skip = 180.0, None  # a ring of few segments turns sharply at every point
        seen = set()
        for edge in mesh.edges:
            if edge in seen or not mesh.is_border_edge(edge) or (skip and skip(edge)):
                continue
            loop, is_closed = mesh.edge_loop(edge, corner, skip)
            seen.update(qm.edge_key(*e) for e in loop)
            if is_closed == closed:
                ids = [loop[0][0]] + [b for _, b in loop]
                yield ids[:-1] if closed else ids

    def _picked_run(self, closed):
        """Point ids of the picked border as a closed loop or an open run, or None."""
        state, mesh = self.state, self.state.mesh
        corner, skip = state._loop_limits(mesh)
        if closed:
            corner, skip = 180.0, None
        loop, is_closed = mesh.edge_loop(self.picked, corner, skip)
        if is_closed != closed:
            return None
        ids = [loop[0][0]] + [b for _, b in loop]
        return ids[:-1] if closed else ids

    def _bridge_border(self, ring, ids):
        count = len(ids) if ring.closed else len(ids) - 1
        return self._commit(Band(self.state.mesh, ring, border=ids), count, "Add Contour")

    def _add(self, ring):
        """Bridge a new ring to the picked border, the pending ring or a border made here, or
        make it the pending one."""
        mesh = self.state.mesh
        if self.picked is not None:
            ids = self._picked_run(ring.closed)
            if ids is None or len(ids) < (3 if ring.closed else 2):
                self.state._message("This line makes %s, which can't join the picked border." % (
                    "a closed ring" if ring.closed else "an open strip"))
                return False
            return self._bridge_border(ring, ids)
        other = self.pending
        if other is not None and other.closed == ring.closed and self._joins(ring, other.line):
            return self._commit(Band(mesh, ring, other=other), self.count, "Add Contour")
        centre = qm.centroid(ring.line)
        near = []
        for ids in self._borders(ring.closed):
            points = [mesh.points[p] for p in ids]
            if (self.own.issuperset(ids) and len(ids) > (2 if ring.closed else 1)
                    and self._joins(ring, points)):
                near.append((qm.length(qm.sub(qm.centroid(points), centre)), ids))
        if near:
            return self._bridge_border(ring, min(near)[1])
        self.discard()
        self.pending, self.count = ring, self._default_count(ring.closed)
        return True

    # ---- input -----------------------------------------------------------------------------

    def _pick_border(self, cursor):
        """Pick the border edge under the cursor, or drop the pick."""
        state = self.state
        found = state._edge(cursor) if cursor is not None else None
        skip = state._loop_limits(state.mesh)[1]  # edges on the mirror plane stay closed
        if found and state.mesh.is_border_edge(found[0]) and not (skip and skip(found[0])):
            self.discard()
            self.picked = found[0]
        elif self.picked is not None:
            self.discard()

    def mouse(self, cursor, ray, left, click, released):
        """One mouse event. `click` is a press and release in one event."""
        from .state import DRAG_PIXELS, Hover
        state = self.state
        if self.start_ray is None:
            if click:
                self._pick_border(cursor)
            elif left:
                if state.reference is None:
                    state._message("Contours need a reference on the first input.")
                    state.cancelled = True
                    return
                self.start_ray = ray
            state._show(Hover(), None)
            self.show()
            return
        distance = max(abs(a - b) for a, b in zip(ray.screen, self.start_ray.screen))
        self.moved = self.moved or distance >= DRAG_PIXELS
        ring, line, mirrored = self._slice(ray) if self.moved else (None, [], False)
        if released:
            moved = self.moved
            self.drop_press()
            if ring is not None:
                self._add(ring)
            elif moved:
                state._message("The line doesn't cross the reference.")
            else:
                self._pick_border(cursor)
            state._show(Hover(), None)
            self.show()
            return
        lines = [(line, False)] if line else []
        if ring is not None:
            lines.append((ring.line, ring.closed))
        state._show(Hover("contour", lines=lines, warn=ring is None), None, mirrored=mirrored)

    def adjust_count(self, step):
        """Change the segments of the pending ring or the latest band."""
        ring = self.pending or (self.band and self.band.ring)
        if ring is None or self.start_ray is not None:
            return False
        if self.band is not None and self.band.border is not None:
            return False  # the count follows the border, so the wheel zooms
        lowest = 3 if ring.closed else 1
        count = min(max(self.count + step, lowest), MAX_SEGMENTS)
        self._update(count, count_changed=True)
        return True

    def rotate(self, step):
        """Turn the latest ring along its slice by quarters of a segment."""
        ring = self.pending or (self.band and self.band.ring)
        if ring is None or self.start_ray is not None:
            return False
        if not ring.closed:
            self.state._message("An open strip ends where its slice ends and can't rotate.")
            return True
        ring.turn += 0.25 * step
        self._update(self.count)
        return True

    def _update(self, count, count_changed=False):
        state = self.state
        if self.band is not None:
            if not self._commit(self.band, count, "Adjust Contour"):
                return
        else:
            self.count = count
            self.show()
        parm = state.node.parm("contour_segments")
        if count_changed and parm is not None:
            with hou.undos.disabler():
                parm.set(count)
        state._message("Contour segments: %d" % count)

    def show(self):
        """Draw the pending ring or the picked border."""
        if self.picked is not None:
            self._show_picked()
            return
        if self.pending is None:
            return
        points = self._points(self.pending, self.count)
        line = points + points[:1] if self.pending.closed else points
        if self.pending.mirrored:
            points = list(map(self.state.symmetry.reflect, points))
            line = list(map(self.state.symmetry.reflect, line))
        self.state.overlay.set_selection(points, [line], [])

    def _show_picked(self):
        state, mesh = self.state, self.state.mesh
        ids = self._picked_run(True) or self._picked_run(False) or list(self.picked)
        line = [mesh.points[p] for p in ids]
        if self._picked_run(True):
            line += line[:1]
        lines = [line]
        if state.symmetry.enabled:
            lines.append(list(map(state.symmetry.reflect, line)))
        state.overlay.set_selection([], lines, [])
