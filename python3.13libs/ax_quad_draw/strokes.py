"""Strokes, drawn with Ctrl-drag in Quad Draw mode.

A stroke beside a border grows a grid of quads from that border to the stroke. With no border in
reach the stroke waits, and the next one is joined to it. Closed strokes work the same way with
rings.
"""
from . import mesh as qm
from . import store

STEP_PIXELS = 4    # spacing of the recorded stroke
SMOOTHING = 3      # passes that take the hand shake out of a stroke

CLOSE_PIXELS = 20  # a stroke that ends this close to its start is closed
PHASES = 16        # rotations tried to line a ring up with the one it joins
MAX_ROWS = 100


def smooth(line):
    """A copy of a polyline without the hand shake. The ends stay put."""
    line = list(line)
    for _ in range(SMOOTHING):
        line[1:-1] = [qm.mul(qm.add(qm.add(a, qm.mul(b, 2.0)), c), 0.25)
                      for a, b, c in zip(line, line[1:], line[2:])]
    return line


class Stroke:
    """The line being drawn."""

    def __init__(self, cursor):
        self.line = [cursor.pos]
        self.normals = [cursor.normal]
        self.unit = cursor.unit  # scene size of a pixel where the stroke began
        self.mirrored = cursor.mirrored


class Grid:
    """What a grid is built from, kept so the latest one can still be adjusted."""

    def __init__(self, base, near, far, closed, samples, border=None):
        self.base = base      # mesh without the grid
        self.near = near      # positions of the first row
        self.far = far        # positions of the last row, paired with `near`
        self.closed = closed
        self.samples = samples  # (position, normal facing the viewer) along the strokes
        self.border = border  # point ids of the first row if it is an existing border
        self.rows = 1


class StrokeTool:
    def __init__(self, state):
        self.state = state
        self.pending = None  # (line, closed, mirrored, samples) of a stroke waiting for another
        self.latest = None
        self.drop_press()

    def discard(self):
        """Drop the waiting stroke and stop adjusting the latest grid."""
        if self.pending is not None:
            self.state.overlay.set_selection([], [], [])
        self.pending = self.latest = None
        self.drop_press()

    def drop_press(self):
        self.stroke = None
        self.screen = self.start_screen = None
        self.moved = False
        self.stopped = False  # the stroke reached the mirror plane

    def _spacing(self, stroke):
        """Edge length for grids that don't start from a border."""
        return max(self.state._value("stroke_spacing", 60), 5) * stroke.unit

    # ---- what a stroke joins ---------------------------------------------------------------

    def _loops(self):
        """(point ids, closed) of the mesh's borders, not split at corners."""
        state, mesh = self.state, self.state.mesh
        skip = state._loop_limits(mesh)[1]
        seen = set()
        for edge in mesh.edges:
            if edge in seen or not mesh.is_border_edge(edge) or (skip and skip(edge)):
                continue
            loop, closed = mesh.edge_loop(edge, 180.0, skip)
            seen.update(qm.edge_key(*e) for e in loop)
            ids = [loop[0][0]] + [b for _, b in loop]
            yield (ids[:-1] if closed else ids), closed

    def _run_beside(self, line):
        """Point ids of the stretch of border a stroke runs along, or None."""
        points = self.state.mesh.points
        reach = 0.75 * qm.line_length(line)
        best = None
        for ids, closed in self._loops():
            ends = []
            for end in (line[0], line[-1]):
                ends.append(min((qm.length(qm.sub(points[p], end)), i)
                                for i, p in enumerate(ids)))
            (d0, i), (d1, j) = ends
            if i == j or max(d0, d1) > reach or (best and d0 + d1 >= best[0]):
                continue
            if closed:  # the shorter way round
                ways = [[ids[(i + step * k) % len(ids)]
                         for k in range((step * (j - i)) % len(ids) + 1)] for step in (1, -1)]
                run = min(ways, key=lambda way: qm.line_length([points[p] for p in way]))
            else:
                run = ids[i:j + 1] if i < j else ids[j:i + 1][::-1]
            best = d0 + d1, run
        return best and best[1]

    def _ring_near(self, line):
        """Point ids of the closed border a closed stroke surrounds or sits beside, or None."""
        points = self.state.mesh.points
        centre, reach = qm.centroid(line), qm.line_length(line, True) * 0.5
        near = []
        for ids, closed in self._loops():
            if closed:
                gap = qm.length(qm.sub(qm.centroid([points[p] for p in ids]), centre))
                if gap <= reach:
                    near.append((gap, ids))
        return min(near)[1] if near else None

    @staticmethod
    def _aligned(near, line, count):
        """A closed stroke as `count` points, ordered to match a ring."""
        rings = [qm.resample(line, True, count, p / PHASES) for p in range(PHASES)]
        order, ring = min(((qm.match_rings(near, r, True), r) for r in rings),
                          key=lambda found: found[0][1])
        return [ring[i] for i in order[0]]

    def _rows(self, near, far, size):
        gap = sum(qm.length(qm.sub(b, a)) for a, b in zip(near, far)) / len(near)
        return min(max(int(round(gap / max(size, 1e-9))), 1), MAX_ROWS)

    def _plan(self, stroke, line, closed):
        """The grid a finished stroke makes, or None if it has to wait for another."""
        mesh = self.state.mesh
        samples = list(zip(stroke.line, stroke.normals))
        spacing = self._spacing(stroke)
        pending = self.pending if self.pending and self.pending[1] == closed else None
        border = None
        if pending is None:
            border = self._ring_near(line) if closed else self._run_beside(line)
        if border is not None:
            near = [mesh.points[p] for p in border]
            far = (self._aligned(near, line, len(near)) if closed
                   else qm.resample(line, False, len(near) - 1))
            size = qm.line_length(near, closed) / (len(near) if closed else len(near) - 1)
        elif pending is not None:
            first = pending[0]
            samples += pending[3]
            count = max(int(round(qm.line_length(first, closed) / spacing)), 3 if closed else 1)
            near = qm.resample(first, closed, count)
            if closed:
                far = self._aligned(near, line, count)
            else:
                far = qm.resample(line, False, count)
                if (qm.length(qm.sub(near[0], far[-1])) + qm.length(qm.sub(near[-1], far[0]))
                        < qm.length(qm.sub(near[0], far[0])) + qm.length(qm.sub(near[-1], far[-1]))):
                    far = far[::-1]
            size = spacing
        else:
            return None
        grid = Grid(mesh, near, far, closed, samples, border)
        grid.rows = self._rows(near, far, size)
        return grid

    # ---- building --------------------------------------------------------------------------

    def _settled(self, positions):
        return list(self.state._settle(dict(enumerate(positions))).values())

    def _build(self, grid):
        """The mesh with the grid on it, or None if the quads are refused."""
        state = self.state
        mesh = grid.base.copy()
        # New points that land on a border weld to it, which closes corners and sides.
        borders = {p for edge in mesh.edges if mesh.is_border_edge(edge) for p in edge}
        borders -= set(grid.border or ())
        weld = state._value("weld_radius", 12) * self.unit
        used = set()

        def point(pos):
            for p in borders - used:
                if qm.length(qm.sub(mesh.points[p], pos)) <= weld:
                    used.add(p)
                    return p
            return mesh.add_point(pos)

        if grid.border is not None:
            rows = [list(grid.border)]
        else:
            rows = [[point(p) for p in self._settled(grid.near)]]
        for j in range(1, grid.rows + 1):
            between = self._settled([qm.lerp(a, b, j / float(grid.rows))
                                     for a, b in zip(grid.near, grid.far)])
            rows.append([point(p) for p in between])
        # A grid that touches no other face faces the way the surface under it was seen.
        first = qm.centroid([mesh.points[p] for row in rows[:2] for p in row[:2]])
        normal = min(grid.samples, key=lambda s: qm.length(qm.sub(s[0], first)))[1]
        for a, b in zip(rows, rows[1:]):
            if not mesh.bridge(a, b, grid.closed, normal):
                return None
        return mesh

    def _commit(self, grid, label):
        state = self.state
        mesh = self._build(grid)
        if mesh is None:
            state._message("Can't build these quads: the result would be non-manifold.")
            return False
        state.revision = store.save(state.node, mesh, label)
        state._set_mesh(mesh)  # discards this tool's strokes
        self.latest = grid
        return True

    # ---- input -----------------------------------------------------------------------------

    def mouse(self, cursor, screen, left, click, released):
        """One mouse event. `click` is a press and release in one event."""
        from .state import DRAG_PIXELS, Hover
        stroke = self.stroke
        if stroke is None:
            if left and not click and cursor is not None:
                self.stroke = Stroke(cursor)
                self.screen = self.start_screen = screen
            self.show()
            return
        if cursor is not None and not self.stopped:
            distance = max(abs(a - b) for a, b in zip(screen, self.screen))
            if distance >= (STEP_PIXELS if self.moved else DRAG_PIXELS):
                self._extend(cursor)
                self.screen, self.moved = screen, True
        if not released:
            self._preview()
            return
        start = self.start_screen
        self.drop_press()
        if len(stroke.line) > 1:
            closed = max(abs(a - b) for a, b in zip(screen, start)) <= CLOSE_PIXELS
            self._release(stroke, closed)
        self.state._show(Hover(), None)
        self.show()

    def _extend(self, cursor):
        stroke = self.stroke
        pos = cursor.pos
        if cursor.mirrored != stroke.mirrored:
            # Only the stored half is drawn on; the stroke ends where it meets the plane.
            pos = self.state.symmetry.flatten(pos)
            self.stopped = True
        stroke.line.append(pos)
        stroke.normals.append(cursor.normal)

    def _release(self, stroke, returned):
        """Build from a finished stroke. `returned` is True if it ends where it started."""
        line = smooth(stroke.line)
        closed = returned and len(line) > 3
        self.unit = stroke.unit
        grid = self._plan(stroke, line, closed)
        if grid is not None:
            self._commit(grid, "Strokes")
            return
        self.discard()
        self.pending = line, closed, stroke.mirrored, list(zip(stroke.line, stroke.normals))
        self.show()

    def _preview(self):
        from .state import Hover
        stroke = self.stroke
        # A press that hasn't moved yet has no line to draw.
        lines = [(list(stroke.line), False)] if len(stroke.line) > 1 else []
        self.state._show(Hover("stroke", lines=lines), None, mirrored=stroke.mirrored)

    def show(self):
        """Draw the stroke that is waiting for a second one."""
        if self.pending is None:
            return
        line, closed, mirrored = self.pending[:3]
        if mirrored:
            line = list(map(self.state.symmetry.reflect, line))
        line = line + line[:1] if closed else line
        self.state.overlay.set_selection([], [line], [])

    def adjust_count(self, step):
        """Change the number of rows in the latest grid."""
        grid = self.latest
        if grid is None or self.stroke is not None:
            return False
        rows = grid.rows
        grid.rows = min(max(rows + step, 1), MAX_ROWS)
        if not self._commit(grid, "Adjust Strokes"):
            grid.rows = rows
        else:
            self.state._message("Rows: %d" % grid.rows)
        return True
