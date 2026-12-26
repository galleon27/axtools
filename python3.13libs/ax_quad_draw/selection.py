"""Selection in Quad Draw mode, and the actions that work on a selection."""
from time import monotonic

from . import mesh as qm
from . import store

DOUBLE_CLICK = 0.5  # seconds; Houdini only reports double-clicks of the left button

ACTIONS = {
    "collapse": "Collapse",
    "circle": "Make Circle",
    "space": "Space Evenly",
    "straighten": "Straighten",
    "delete": "Delete Selected",
}


class SelectTool:
    def __init__(self, state):
        self.state = state
        self.last_middle = None  # time and screen position of the last middle click
        self.drawn = None  # what the overlay shows, to redraw it only after a change
        self.clear()

    def clear(self):
        self.points, self.edges, self.faces = set(), set(), set()
        self.anchor = None     # last clicked edge or face, where a loop section starts
        self.chain = None      # button of the last click in this hold of A: "L" or "M"
        self.last_click = None  # what the last click picked and how
        self.before_click = None  # selection before it, for a double-click
        self.drop_press()
        self._draw()

    def drop_press(self):
        """Forget the button press in progress but keep the selection."""
        self.start_ray = None
        self.moved = False
        self.shift = self.ctrl = False

    def __bool__(self):
        return bool(self.points or self.edges or self.faces)

    # ---- picking ---------------------------------------------------------------------------

    def pick(self, cursor):
        """(points, edges, faces) sets holding the element under the cursor."""
        state = self.state
        point = state._point(cursor)
        if point is not None:
            return {point}, set(), set()
        found = state._edge(cursor)
        if found:
            return set(), {qm.edge_key(*found[0])}, set()
        face = state.picker.face(cursor.pos, cursor.direction)
        return set(), set(), {face} if face is not None else set()

    def under(self, cursor):
        """True if there is a point, edge or face under the cursor."""
        return any(self.pick(cursor))

    def click(self, cursor, toggle):
        """Select the element under the cursor, or toggle it."""
        self.shift = self.ctrl = toggle
        self.moved = False
        self._release(cursor, None)
        self.show(cursor)

    def moved_to(self, ray):
        """True once the press in progress has turned into a drag."""
        from .state import DRAG_PIXELS
        if self.start_ray is not None:
            distance = max(abs(a - b) for a, b in zip(ray.screen, self.start_ray.screen))
            self.moved = self.moved or distance >= DRAG_PIXELS
        return self.moved

    def _change(self, picked, shift, ctrl):
        points, edges, faces = picked
        if ctrl and shift:  # toggle: remove what is all selected, add anything else
            ctrl = (points <= self.points and edges <= self.edges and faces <= self.faces)
        if ctrl:
            self.points -= points
            self.edges -= edges
            self.faces -= faces
        elif shift:
            self.points |= points
            self.edges |= edges
            self.faces |= faces
        else:
            self.points, self.edges, self.faces = set(points), set(edges), set(faces)

    def mouse(self, cursor, ray, shift, ctrl, left, click, released):
        """One mouse event. `click` is a press and release in one event."""
        if self.start_ray is None:
            if left or click:
                self.start_ray, self.moved = ray, False
                self.shift, self.ctrl = shift, ctrl
                if click:
                    self._release(cursor, ray)
            self.show(cursor)
            return
        self.moved_to(ray)
        if released:
            self._release(cursor, ray)
            self.show(cursor)
        elif self.moved:
            from .state import Hover
            self.state._show(Hover("box", lines=[(self._rectangle(ray), True)]), None)

    def _release(self, cursor, ray):
        if self.moved:
            picked = self._in_box(ray)
            self.last_click = self.anchor = None
        else:
            picked = self.pick(cursor) if cursor is not None else (set(), set(), set())
            click = picked, self.shift, self.ctrl
            if click != self.last_click:  # else it may be the second half of a double-click
                self.last_click = click
                self.before_click = set(self.points), set(self.edges), set(self.faces)
            self.anchor = next(iter(picked[1] or picked[2]), None)
        self._change(picked, self.shift, self.ctrl)
        self.drop_press()

    def select_loop(self, cursor, shift, ctrl):
        """Select the edge loop under the cursor, for a double-click. On a face, select the row
        of faces that leaves it over the side nearest to the cursor."""
        self.drop_press()
        state = self.state
        found = state._edge(cursor) if cursor is not None else None
        face = None
        if cursor is not None and not found and state._point(cursor) is None:
            face = state.picker.face(cursor.pos, cursor.direction)
        if found or face is not None:
            if self.last_click:
                # Take back what the first click of the double-click did.
                self.points, self.edges, self.faces = self.before_click
                self.last_click = None
            if found:
                loop, _ = state.mesh.edge_loop(found[0], None)
                picked = set(), {qm.edge_key(*e) for e in loop}, set()
            else:
                picked = set(), set(), set(state.mesh.face_row(face, cursor.pos))
            self._change(picked, shift, ctrl)
        self.show(cursor)

    def middle_click(self, cursor, screen, shift, ctrl):
        """Clear the selection, or select a row of parallel edges with a double-click."""
        now, last = monotonic(), self.last_middle
        self.last_middle = now, screen
        self.last_click = None
        double = last and now - last[0] <= DOUBLE_CLICK and max(
            abs(a - b) for a, b in zip(screen, last[1])) <= 8
        found = self.state._edge(cursor) if double and cursor is not None else None
        if found:
            self.last_middle = None
            ring = self.state.mesh.edge_ring(found[0])[0]
            self._change((set(), {qm.edge_key(*e) for e in ring}, set()), shift, ctrl)
        elif not (shift or ctrl):
            self.clear()
        self.show(cursor)

    def _loop_target(self, cursor):
        """Edge (a tuple) or face id a click with A held would use, or None. Once a section is
        started, only elements of its kind count."""
        if cursor is None:
            return None
        started = self.chain and self.anchor is not None
        if not started or isinstance(self.anchor, tuple):
            found = self.state._edge(cursor)
            if found or started:
                return found[0] if found else None
        return self.state.picker.face(cursor.pos, cursor.direction)

    def _span(self, target, full):
        """Edges or faces a click on `target` would select. None if it can't be reached."""
        mesh, anchor = self.state.mesh, self.anchor
        if isinstance(target, tuple):
            anchor = anchor if isinstance(anchor, tuple) else None
            if full:
                return mesh.full_span(anchor if anchor and self.chain else target, target)
            return mesh.edge_span(anchor, target) if anchor else [qm.edge_key(*target)]
        if anchor is None or isinstance(anchor, tuple):
            return [target]
        if full:
            # A face alone has no direction, so without a shared row this starts a new pair.
            return mesh.full_face_span(anchor, target) or [target]
        return mesh.face_span(anchor, target)

    def loop_mouse(self, cursor, shift, ctrl, pressed, full):
        """Mouse event while A is held. Each click selects from the last clicked edge or face to
        this one, also if that was clicked before A went down; `full` selects the whole loop or
        row."""
        target = self._loop_target(cursor)
        span = [] if target is None else self._span(target, full)
        on_edge = isinstance(target, tuple)
        if pressed and target is not None:
            if span:
                same = self.anchor is not None and isinstance(self.anchor, tuple) == on_edge
                extends = self.chain or (same and not full)
                picked = (set(), set(span), set()) if on_edge else (set(), set(), set(span))
                self._change(picked, shift or (extends and not ctrl), ctrl)
                self.anchor = target
                self.chain = "M" if full and (on_edge or len(span) > 1) else "L"
                if self.chain == "M" and not on_edge:
                    self.anchor = None  # the next row needs two faces of its own
            else:
                self.state._message("These %s are not connected." % (
                    "edges" if on_edge else "faces"))
            self.last_click = None
            span = []
        self._draw()
        from .state import Hover
        line = self.state._line
        lines = [line(e) for e in span or ()] if on_edge else []
        faces = [] if on_edge else [line(self.state.mesh.faces[f])[0] for f in span or ()]
        self.state._show(Hover("select", lines=lines, faces=faces), cursor)

    def loop_released(self):
        """A came up. A section can go on from the last click, but not from a full loop."""
        if self.chain == "M":
            self.anchor = None
        self.chain = None

    # ---- box -------------------------------------------------------------------------------

    def _corners(self, ray):
        """Screen positions of the box corners, in the units of `to_screen`."""
        return [self.state.to_screen(qm.add(r.origin, r.direction))
                for r in (self.start_ray, ray)]

    def _rectangle(self, ray):
        """The box as four positions at the depth of the mesh."""
        state = self.state
        (x1, y1), (x2, y2) = self._corners(ray)
        points = state.mesh.points.values()
        middle = qm.mul(tuple(sum(c) for c in zip(*points)), 1.0 / len(points)) if points else (
            qm.add(ray.origin, ray.direction))
        out = []
        for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            origin, direction = state.screen_ray(x, y)
            depth = qm.dot(qm.sub(middle, origin), direction)
            out.append(qm.add(origin, qm.mul(direction, max(depth, 1e-3))))
        return out

    def _in_box(self, ray):
        """Visible elements inside the box: faces, or edges if there are none, or points.
        Removing with Ctrl takes all three kinds."""
        state, mesh = self.state, self.state.mesh
        corners = self._corners(ray)
        low = [min(c) for c in zip(*corners)]
        high = [max(c) for c in zip(*corners)]
        points, edges, faces = set(), set(), set()
        for flip in ((None, state.symmetry.reflect) if state.symmetry.enabled else (None,)):
            inside = set()
            for p, pos in mesh.points.items():
                pos = flip(pos) if flip else pos
                x, y = state.to_screen(pos)
                if low[0] <= x <= high[0] and low[1] <= y <= high[1] and self._visible(pos, ray):
                    inside.add(p)
            points |= inside
            edges |= {e for e in mesh.edges if inside.issuperset(e)}
            faces |= {f for f, face in mesh.faces.items() if inside.issuperset(face)}
        if not self.ctrl:
            if faces:
                points, edges = set(), set()
            elif edges:
                points = set()
        return points, edges, faces

    def _visible(self, pos, ray):
        state = self.state
        if state.reference is None:
            return True
        eye, direction = ray.origin, ray.direction
        if qm.length(qm.sub(direction, self.start_ray.direction)) < 1e-6:  # orthographic
            eye = qm.sub(pos, qm.mul(direction, qm.dot(qm.sub(pos, eye), direction)))
        unit = state._pixel_size(pos, direction)
        slack = 6.0 * unit + abs(state._value("surface_offset", 0.0))
        return not state.reference.hides(eye, pos, slack)

    # ---- actions ---------------------------------------------------------------------------

    def run(self, action):
        """Run one of ACTIONS on the selection and store it as one undo step."""
        if not self:
            self.state._message("Select points, edges or faces first.")
            return
        getattr(self, "_" + action)()
        self.show(None)

    def collapse_under(self, cursor):
        """Collapse the edge or face under the cursor, without a selection."""
        state = self.state
        found = state._edge(cursor) if cursor is not None else None
        face = None
        if cursor is not None and not found:
            face = state.picker.face(cursor.pos, cursor.direction)
        if not found and face is None:
            state._message("Point at an edge or a face to collapse it.")
            return
        self.edges = {qm.edge_key(*found[0])} if found else set()
        self.faces = {face} if face is not None else set()
        self._collapse()
        self.clear()

    def _store(self, mesh, changed, action):
        """Settle the changed points and save. Clears the selection."""
        state = self.state
        mesh.move(state._settle({p: mesh.points[p] for p in changed}))
        state.revision = store.save(state.node, mesh, ACTIONS[action])
        state._set_mesh(mesh)

    def _collapse(self):
        state = self.state
        mesh = state.mesh.copy()
        groups = mesh.linked_groups(self.edges, self.faces)
        single = self.points - set().union(*groups)
        if len(single) > 1:
            groups.append(single)
        if not groups:
            state._message("Select at least two points to collapse them.")
            return
        # In the order collapse() returns the points.
        seam = [any(state.symmetry.on_plane(mesh.points[p]) for p in g) for g in groups]
        kept = mesh.collapse(groups)
        if kept is None:
            state._message("Can't collapse this selection: the result would be non-manifold.")
            return
        mesh.move({p: state.symmetry.flatten(mesh.points[p])
                   for p, on_plane in zip(kept, seam) if on_plane})
        self._store(mesh, kept, "collapse")
        self.points = set(kept)

    def _reshape(self, action, positions):
        """Store moved points and keep the selection."""
        mesh = self.state.mesh.copy()
        mesh.move(positions)
        selected = self.points, self.edges, self.faces
        self._store(mesh, positions, action)
        self.points, self.edges, self.faces = selected

    def _runs(self, wanted, usable):
        """Runs of selected edges for which `usable(path, closed)` holds."""
        paths = self.state.mesh.edge_paths(self.edges)
        runs = [(path, closed) for path, closed in paths if usable(path, closed)]
        if not runs:
            self.state._message(wanted)
        return runs

    def _space(self):
        positions = {}
        for path, closed in self._runs("Select a run of two or more edges to space evenly.",
                                       lambda path, closed: len(path) > 2):
            positions.update(self.state.mesh.space(path, closed))
        if positions:
            self._reshape("space", positions)

    def _straighten(self):
        positions = {}
        for path, _ in self._runs("Select a run of two or more edges that isn't a closed loop.",
                                  lambda path, closed: len(path) > 2 and not closed):
            positions.update(self.state.mesh.straighten(path))
        if positions:
            self._reshape("straighten", positions)

    def _circle(self):
        state, mesh = self.state, self.state.mesh
        symmetry = state.symmetry

        def on_plane(p):
            return symmetry.on_plane(mesh.points[p])

        edges = mesh.face_outline(self.faces) if self.faces else self.edges
        # The seam is inside the full shape, not part of its outline.
        edges = [e for e in edges if not (on_plane(e[0]) and on_plane(e[1]))]
        positions = {}
        for path, closed in mesh.edge_paths(edges):
            if closed:
                positions.update(mesh.circle(path))
            elif len(path) > 2 and on_plane(path[0]) and on_plane(path[-1]):
                positions.update(mesh.circle(path, symmetry.reflect))
        if positions:
            self._reshape("circle", positions)
        else:
            state._message("Select faces or a closed edge loop to make a circle.")

    def _delete(self):
        state = self.state
        mesh = state.mesh.copy()
        skipped = False
        changed = bool(self.faces)
        for face in self.faces:
            mesh.delete_face(face)
        inner = [e for e in self.edges if len(mesh.edges.get(e, ())) == 2]
        skipped = any(len(mesh.edges.get(e, ())) == 1 for e in self.edges)
        if inner:
            if mesh.dissolve_edges(inner):
                changed = True
            else:
                skipped = True
        for p in self.points & set(mesh.points):
            if mesh.delete_point(p):
                changed = True
            else:
                skipped = True
        if changed:
            self._store(mesh, (), "delete")
        if skipped:
            state._message("Skipped border edges, points in use, or edges that can't be merged.")

    # ---- display ---------------------------------------------------------------------------

    def _draw(self):
        """Show the selection, on both halves when symmetry is on."""
        state, mesh = self.state, self.state.mesh
        mirror = bool(self) and state.symmetry.enabled
        current = mesh, mirror, set(self.points), set(self.edges), set(self.faces)
        if self.drawn is not None and self.drawn[0] is mesh and self.drawn[1:] == current[1:]:
            return
        self.drawn = current
        points = [mesh.points[p] for p in self.points]
        lines = [[mesh.points[p] for p in e] for e in self.edges]
        faces = [[mesh.points[p] for p in mesh.faces[f]] for f in self.faces]
        if mirror:
            flip = state.symmetry.reflect
            points += [flip(p) for p in points]
            lines += [[flip(p) for p in line] for line in lines]
            faces += [[flip(p) for p in face] for face in faces]
        state.overlay.set_selection(points, lines, faces)

    def show(self, cursor):
        """Show the selection and highlight what a click would pick."""
        from .state import Hover
        self._draw()
        hover = Hover()
        if cursor is not None:
            mesh = self.state.mesh
            points, edges, faces = self.pick(cursor)
            hover = Hover("select", points=[mesh.points[p] for p in points],
                          lines=[self.state._line(e) for e in edges],
                          faces=[self.state._line(mesh.faces[f])[0] for f in faces])
        self.state._show(hover, cursor)
