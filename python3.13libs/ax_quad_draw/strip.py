"""PolyStrips mode of the AX Quad Draw state.

A stroke dragged over the surface becomes a strip of quads. A stroke that starts or ends on a
border edge continues from that edge.
"""
import hou

from . import mesh as qm
from . import store

STEP_PIXELS = 4    # spacing of the recorded stroke
SMOOTHING = 3      # passes that take the hand shake out of a stroke
MAX_QUADS = 200
RADIUS_RANGE = (5, 500)


class Stroke:
    """What a strip is built from, kept so the latest one can still be adjusted."""

    def __init__(self, mesh, cursor, start_edge):
        self.base = mesh                # mesh without the strip
        self.line = [cursor.pos]
        self.normals = [cursor.normal]
        self.unit = cursor.unit         # scene size of a pixel where the stroke began
        self.mirrored = cursor.mirrored
        self.start_edge = start_edge    # border edges the ends continue from, or None
        self.end_edge = None
        self.count = 1
        self.width = 0.0                # ignored while an end sits on an edge


class StripTool:
    def __init__(self, state):
        self.state = state
        self.latest = None
        self.drop_press()

    def discard(self):
        """Stop adjusting the latest strip and drop any stroke in progress."""
        self.latest = None
        self.drop_press()

    def drop_press(self):
        self.stroke = None
        self.screen = None   # where the last recorded sample was
        self.moved = False
        self.stopped = False  # the stroke reached the mirror plane

    def radius(self):
        return int(self.state._value("strip_radius", 40))

    # ---- building --------------------------------------------------------------------------

    def _border_edge(self, cursor):
        found = self.state._edge(cursor)
        if found and self.state.mesh.is_border_edge(found[0]):
            return found[0]
        return None

    def _prepare(self, stroke):
        """The stroke's line, smoothed and run from and to the edges it continues, its width and
        the number of quads that keeps them square."""
        line = list(stroke.line)
        for _ in range(SMOOTHING):
            line[1:-1] = [qm.mul(qm.add(qm.add(a, qm.mul(b, 2.0)), c), 0.25)
                          for a, b, c in zip(line, line[1:], line[2:])]
        points = stroke.base.points
        widths = []
        for end, edge in ((0, stroke.start_edge), (-1, stroke.end_edge)):
            if edge is not None:
                a, b = (points[p] for p in edge)
                line[end] = qm.lerp(a, b, 0.5)
                widths.append(qm.length(qm.sub(b, a)))
        width = sum(widths) / len(widths) if widths else stroke.width
        return line, width

    def _default_count(self, stroke):
        line, width = self._prepare(stroke)
        return min(max(int(round(qm.line_length(line) / max(width, 1e-9))), 1), MAX_QUADS)

    def _build(self, stroke):
        """(mesh with the strip on it, or None if refused; left and right rail positions)."""
        line, width = self._prepare(stroke)
        left, right = qm.strip_rails(line, stroke.normals, width, stroke.count)
        count = len(left)
        settled = list(self.state._settle(dict(enumerate(left + right))).values())
        left, right = settled[:count], settled[count:]
        mesh = stroke.base.copy()
        ends = {}
        for end, edge in ((0, stroke.start_edge), (count - 1, stroke.end_edge)):
            if edge is None:
                continue
            a, b = edge
            if (qm.length(qm.sub(mesh.points[a], left[end]))
                    > qm.length(qm.sub(mesh.points[b], left[end]))):
                a, b = b, a
            ends[end] = a, b
            left[end], right[end] = mesh.points[a], mesh.points[b]
        ids = [ends[i] if i in ends else (mesh.add_point(left[i]), mesh.add_point(right[i]))
               for i in range(count)]
        if not mesh.bridge([a for a, _ in ids], [b for _, b in ids], False, stroke.normals[0]):
            mesh = None
        return mesh, (left, right)

    def _commit(self, stroke, label):
        state = self.state
        mesh = self._build(stroke)[0]
        if mesh is None:
            state._message("Can't build this strip: the result would be non-manifold.")
            return False
        state.revision = store.save(state.node, mesh, label)
        state._set_mesh(mesh)  # discards this tool's strip
        self.latest = stroke
        return True

    # ---- input -----------------------------------------------------------------------------

    def mouse(self, cursor, screen, left, click, released):
        """One mouse event. `click` is a press and release in one event."""
        from .state import DRAG_PIXELS
        state = self.state
        stroke = self.stroke
        if stroke is None:
            if left and not click and cursor is not None:
                self.stroke = Stroke(state.mesh, cursor, self._border_edge(cursor))
                self.stroke.width = 2.0 * self.radius() * cursor.unit
                self.screen = screen
            self.hover(cursor)
            return
        if cursor is not None and not self.stopped:
            distance = max(abs(a - b) for a, b in zip(screen, self.screen))
            if distance >= (STEP_PIXELS if self.moved else DRAG_PIXELS):
                self._extend(cursor)
                self.screen, self.moved = screen, True
        if not released:
            self._preview()
            return
        self.drop_press()
        if len(stroke.line) > 1:
            if cursor is not None and cursor.mirrored == stroke.mirrored:
                edge = self._border_edge(cursor)
                if edge is not None and (stroke.start_edge is None
                                         or not set(edge) & set(stroke.start_edge)):
                    stroke.end_edge = edge
            stroke.count = self._default_count(stroke)
            self._commit(stroke, "PolyStrip")
        self.hover(cursor)

    def _extend(self, cursor):
        stroke = self.stroke
        pos, normal = cursor.pos, cursor.normal
        if cursor.mirrored != stroke.mirrored:
            # Only the stored half is drawn on; the stroke ends where it meets the plane.
            pos = self.state.symmetry.flatten(pos)
            self.stopped = True
        stroke.line.append(pos)
        stroke.normals.append(normal)

    def _preview(self):
        from .state import Hover
        stroke = self.stroke
        lines, warn = [], False
        if len(stroke.line) > 1:
            stroke.count = self._default_count(stroke)
            mesh, (left, right) = self._build(stroke)
            warn = mesh is None
            lines = [(left, False), (right, False)] + [([a, b], False)
                                                       for a, b in zip(left, right)]
        self.state._show(Hover("strip", lines=lines, warn=warn), None, mirrored=stroke.mirrored)

    def hover(self, cursor):
        """Show the brush, which sets the width of the next strip."""
        from .state import Hover
        lines = []
        if cursor is not None:
            lines = [(self.state._ring(cursor, self.radius() * cursor.unit), True)]
        self.state._show(Hover("strip", lines=lines), cursor)

    def adjust_count(self, step):
        """Change the number of quads in the latest strip."""
        stroke = self.latest
        if stroke is None or self.stroke is not None:
            return False
        count = stroke.count
        stroke.count = min(max(count + step, 1), MAX_QUADS)
        if not self._commit(stroke, "Adjust PolyStrip"):
            stroke.count = count
        else:
            self.state._message("Strip quads: %d" % stroke.count)
        return True

    def adjust_width(self, step):
        """Scale the brush, and the latest strip with it."""
        if self.stroke is not None:
            return False
        factor = 1.1 if step > 0 else 1 / 1.1
        parm = self.state.node.parm("strip_radius")
        if parm is not None:
            with hou.undos.disabler():
                parm.set(int(min(max(round(self.radius() * factor), RADIUS_RANGE[0]),
                                 RADIUS_RANGE[1])))
        stroke = self.latest
        if stroke is not None:
            stroke.width *= factor
            if not self._commit(stroke, "Adjust PolyStrip"):
                stroke.width /= factor
                return True
        self.state._message("Strip radius: %d px" % self.radius())
        return True
