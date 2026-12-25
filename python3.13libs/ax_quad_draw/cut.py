"""Multi-Cut mode of the AX Quad Draw state.

Clicks collect anchors on the mesh. Nothing is written to the node until the cut is applied.
"""
from . import mesh as qm
from . import store


class Ray:
    def __init__(self, origin, direction, screen):
        self.origin = origin
        self.direction = direction
        self.screen = screen


class CutTool:
    def __init__(self, state):
        self.state = state
        self.cursor = None  # last cursor on the surface; decides which half shows previews
        self.discard()

    def discard(self):
        """Forget the pending cut."""
        self.anchors = []  # what the user clicked
        self.paths = []    # traced chain between consecutive anchors
        self.drop_press()

    def drop_press(self):
        """Forget the button press in progress but keep the pending cut."""
        self.pressed = None  # "anchor" or "slice"
        self.candidate = None
        self.start_ray = None
        self.moved = False

    # ---- picking ---------------------------------------------------------------------------

    def _anchor_at(self, cursor, shift):
        state = self.state
        point = state._point(cursor)
        if point is not None:
            return "point", point
        found = state._edge(cursor)
        if found:
            return self._on_edge(found[0], found[1], shift)
        face = state.picker.face(cursor.pos, cursor.direction)
        return ("face", face, cursor.pos) if face is not None else None

    def _on_edge(self, edge, t, shift):
        t = self.state.snap_parameter(t, shift)
        if t <= 0.0 or t >= 1.0:
            return "point", edge[0] if t <= 0.0 else edge[1]
        return "edge", edge, t

    def _closes(self, cursor):
        """True if the cursor is on the first anchor of a cut that can be closed."""
        if len(self.anchors) < 3 or self.anchors[0][0] == "face":
            return False
        offset = qm.sub(self.state.mesh.anchor_position(self.anchors[0]), cursor.pos)
        offset = qm.sub(offset, qm.mul(cursor.direction, qm.dot(offset, cursor.direction)))
        return qm.length(offset) <= self.state._value("pick_radius", 12) * cursor.unit

    def _aim(self, cursor, shift):
        """Set the anchor a click would add."""
        closing = self._closes(cursor)
        self.candidate = self.anchors[0] if closing else self._anchor_at(cursor, shift)

    def _path(self, cursor):
        """Chain from the last anchor to the candidate, or None if there is none."""
        if not self.anchors or self.candidate == self.anchors[-1]:
            return None
        return self.state.mesh.trace_cut(self.anchors[-1], self.candidate, cursor.direction)

    # ---- mouse -----------------------------------------------------------------------------

    def mouse(self, cursor, ray, shift, left, middle, click, released):
        """One mouse event. `click` is a press and release in one event."""
        if cursor is not None:
            self.cursor = cursor
        if self.pressed == "slice":
            self._drag_slice(ray, released)
        elif self.pressed == "anchor":
            self._drag_anchor(cursor, ray, shift, released)
        elif middle:
            self.state.cancelled = not click  # ignore the button until it comes up
            self.apply()
        elif left or click:
            self.start_ray, self.moved = ray, False
            self.candidate = None
            if cursor is not None:
                self._aim(cursor, shift)
            if self.candidate is not None:
                self.pressed = "anchor"
                if click:
                    self._add(cursor)
                else:
                    self.show()
            elif not self.anchors and not click:
                self.pressed = "slice"
        else:
            self.candidate = None
            if cursor is not None:
                self._aim(cursor, shift)
            self.show()

    def _is_drag(self, ray):
        from .state import DRAG_PIXELS
        distance = max(abs(a - b) for a, b in zip(ray.screen, self.start_ray.screen))
        self.moved = self.moved or distance >= DRAG_PIXELS
        return self.moved

    def _drag_anchor(self, cursor, ray, shift, released):
        if cursor is not None and self._is_drag(ray):
            if self.candidate is not None and self.candidate[0] == "edge":
                edge = self.candidate[1]
                t = self.state.picker.edge_parameter(edge, cursor.pos, cursor.direction)
                # Stay on the edge while dragging, so it can slide back from an end.
                self.candidate = "edge", edge, min(max(
                    self.state.snap_parameter(t, shift), 0.001), 0.999)
            else:
                self._aim(cursor, shift)
        if released:
            self._add(self.cursor)
        else:
            self.show()

    def _add(self, cursor):
        """Add the candidate to the cut. Closing the cut applies it."""
        candidate = self.candidate
        path = self._path(cursor) if candidate is not None else None
        closing = len(self.anchors) > 2 and candidate == self.anchors[0]
        if candidate is not None and not self.anchors:
            self.anchors.append(candidate)
        elif path is not None:
            self.anchors.append(candidate)
            self.paths.append(path)
        elif candidate is not None and candidate != self.anchors[-1]:
            self.state._message("The mesh doesn't connect these points along that line.")
        self.drop_press()
        if closing and path is not None:
            self.apply()
        else:
            self.show()

    def remove_last(self):
        if self.anchors:
            self.anchors.pop()
            if self.paths:
                self.paths.pop()
        self.drop_press()
        self.show()

    # ---- slice -----------------------------------------------------------------------------

    def _slice_chains(self, ray):
        """Cuts under the line from the start ray to `ray`, and the line itself."""
        state, mesh = self.state, self.state.mesh
        if not mesh.faces:
            return [], []
        o1, d1, o2, d2 = (self.start_ray.origin, self.start_ray.direction,
                          ray.origin, ray.direction)
        centers = [mesh.face_center(f) for f in mesh.faces]
        middle = qm.mul(tuple(sum(c) for c in zip(*centers)), 1.0 / len(centers))
        if state.symmetry.is_negative(self._at_depth(o1, d1, middle)):
            flip, turn = state.symmetry.reflect, state.symmetry.reflect_direction
            o1, d1, o2, d2 = flip(o1), turn(d1), flip(o2), turn(d2)
        start, end = self._at_depth(o1, d1, middle), self._at_depth(o2, d2, middle)
        normal = qm.normalize(qm.cross(qm.sub(end, start), d1))
        if not any(normal):
            return [], [start, end]
        # In-plane normals of the two rays; the cut lies between them.
        side1, side2 = qm.cross(normal, d1), qm.cross(normal, d2)
        if qm.dot(qm.sub(end, o1), side1) < 0:
            side1 = qm.mul(side1, -1.0)
        if qm.dot(qm.sub(start, o2), side2) < 0:
            side2 = qm.mul(side2, -1.0)
        parallel = qm.length(qm.sub(d1, d2)) < 1e-6

        def inside(pos):
            return qm.dot(qm.sub(pos, o1), side1) >= 0 and qm.dot(qm.sub(pos, o2), side2) >= 0

        def visible(fid):
            center = mesh.face_center(fid)
            if state.symmetry.is_negative(center):
                return False
            eye = o1
            if parallel:
                eye = qm.sub(center, qm.mul(d1, qm.dot(qm.sub(center, o1), d1)))
            if qm.dot(mesh.face_normal(fid), qm.sub(center, eye)) >= 0:
                return False
            # A flat face sinks below a curved reference, so allow for part of its size.
            size = max(qm.length(qm.sub(mesh.points[p], center)) for p in mesh.faces[fid])
            return state.reference is None or not state.reference.hides(eye, center, size * 0.5)

        return mesh.slice_cuts(o1, normal, inside, visible), [start, end]

    @staticmethod
    def _at_depth(origin, direction, target):
        return qm.add(origin, qm.mul(direction, qm.dot(qm.sub(target, origin), direction)))

    def _drag_slice(self, ray, released):
        chains, line = self._slice_chains(ray) if self._is_drag(ray) else ([], [])
        if released:
            self.drop_press()
            if chains:
                self._write(chains)
            self.show()
            return
        from .state import Hover
        position = self.state.mesh.anchor_position
        lines = [([position(a) for a in chain], False) for chain in chains]
        if line:
            lines.append((line, False))
        flip = bool(line) and self.state.symmetry.is_negative(
            self._at_depth(self.start_ray.origin, self.start_ray.direction, line[0]))
        self.state._show(Hover("slice", lines=lines, warn=not chains), None, mirrored=flip)

    # ---- result ----------------------------------------------------------------------------

    def _write(self, chains):
        state = self.state
        mesh = state.mesh.copy()
        new = mesh.apply_cut(chains)
        if new is None:
            state._message("This cut doesn't split any face, or it crosses itself.")
            return False
        mesh.move(state._settle({p: mesh.points[p] for p in new}))
        state.revision = store.save(state.node, mesh, "Multi-Cut")
        state._set_mesh(mesh)
        return True

    def apply(self):
        """Apply the pending cut. If it is refused it stays pending, so it can be corrected."""
        self.drop_press()
        if self.paths:
            chain = [self.anchors[0]]
            for path in self.paths:
                chain += path[1:]
            if self._write([chain]):
                self.discard()
        elif self.anchors:
            self.discard()
        self.show()

    def show(self):
        """Preview the pending cut and what a click would add."""
        from .state import Hover
        position = self.state.mesh.anchor_position
        lines = [([position(a) for a in path], False) for path in self.paths]
        points = [position(a) for a in self.anchors]
        warn = False
        if self.candidate is not None:
            points.append(position(self.candidate))
            if self.anchors and self.candidate != self.anchors[-1]:
                path = self._path(self.cursor)
                warn = path is None
                ends = path or [self.anchors[-1], self.candidate]
                lines.append(([position(a) for a in ends], False))
        self.state._show(Hover("cut", points=points, lines=lines, warn=warn), self.cursor)
