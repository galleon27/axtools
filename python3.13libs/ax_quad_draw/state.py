"""Viewer state for AX Quad Draw.

`State` turns viewer events into gestures on a QuadMesh. All drawing goes through `Overlay`, so
tests can run the state without a viewport.
"""
from math import cos, pi, sin

import hou
import viewerstate.utils as su

from . import mesh as qm
from . import project, store
from .contour import ContourTool
from .cut import CutTool, Ray
from .pick import Picker
from .selection import ACTIONS, SelectTool
from .strokes import StrokeTool

DRAG_PIXELS = 4        # a press that moves less than this counts as a click
EXTEND_KEY = "b"  # Tab and D are taken by the node menu and Display Options
LOOP_KEY = "a"    # Houdini's own key for loop selection

MODES = ("draw", "cut", "contour")
MODE_LABELS = {"draw": "Quad Draw", "cut": "Multi-Cut", "contour": "Contours"}
KEPT_SELECTION = ("Move", "Slide Edge Loop", "Relax")  # edits that leave every id in place
MAX_LOOPS = 20
ACCEPT_HOTKEY = "h.pane.gview.accept"  # Enter, as in the Curve state

# Lines at the bottom of the viewport, in grey. The blue line below them is State._prompt().
HINTS = {
    "draw": "Click to select, drag from empty space to box select. Hold B to extend, A to select "
            "loops.\n"
            "Ctrl-drag to draw strokes. Press G for Multi-Cut or J for Contours.",
    "cut": "Hold Shift to snap along an edge, or Ctrl to insert edge loops.\n"
           "Press Backspace to remove the last cut point or Esc to discard the cut.",
    "contour": "Drag a line across the reference to ring it, then another to bridge them. Click a "
               "border to continue from it.\n"
               "Mouse wheel sets the segments, Shift + mouse wheel rotates the last ring.",
}

HUD = {
    "title": "AX Quad Draw",
    "icon": "custom_hda_icon",
    "rows": [
        {"id": "mode", "label": "Mode", "key": "F / G / J", "value": "Quad Draw"},
        {"id": "mode_g", "type": "choicegraph", "count": len(MODES), "value": 0},
        {"type": "divider"},
        # No "current" here: Houdini reads it before the rows exist. _update_hud sets the page.
        {"id": "mode_page", "type": "group", "rows": [
            {"id": "draw", "type": "group", "rows": [
                {"label": "Place dot or select, drag to move and weld", "key": "LMB"},
                {"label": "Box select (from empty space)", "key": "LMB drag"},
                {"label": "Select edge or face loop (double-click)", "key": "LMB"},
                {"label": "Slide edge loop", "key": "MMB"},
                {"label": "Fill quad, or add to or remove from selection", "key": "Shift LMB"},
                {"label": "Relax", "key": "Shift LMB drag"},
                {"label": "Relax brush size", "key": "Shift mouse_wheel"},
                {"label": "Insert edge loop", "key": "Ctrl LMB"},
                {"label": "Insert centred edge loop", "key": "Ctrl MMB"},
                {"label": "Draw a stroke (start off edges)", "key": "Ctrl LMB drag"},
                {"label": "Rows of the last stroke grid", "key": "Ctrl mouse_wheel"},
                {"id": "draw_loops", "label": "Number of loops", "key": "Ctrl mouse_wheel",
                 "value": "1"},
                {"label": "Delete", "key": "Ctrl Shift LMB"},
                {"label": "Extend edge (hold B)", "key": "B LMB"},
                {"label": "Extend border loop (hold B)", "key": "B MMB"},
                {"label": "Select up to this edge or face (hold A)", "key": "A LMB"},
                {"label": "Select full loop or row (hold A)", "key": "A MMB"},
                {"label": "Select row of edges (double-click)", "key": "MMB"},
                {"label": "Collapse", "key": "Shift X"},
                {"label": "Make circle", "key": "Shift C"},
                {"label": "Space evenly", "key": "Shift E"},
                {"label": "Straighten", "key": "Shift S"},
                {"label": "Delete selected", "key": "Del"},
                {"label": "Clear selection", "key": "MMB / Esc"},
            ]},
            {"id": "cut", "type": "group", "rows": [
                {"label": "Add cut point", "key": "LMB"},
                {"label": "Snap along edge", "key": "Shift"},
                {"label": "Slice (start off the mesh)", "key": "LMB drag"},
                {"label": "Insert edge loop", "key": "Ctrl LMB"},
                {"label": "Insert centred edge loop", "key": "Ctrl MMB"},
                {"id": "cut_loops", "label": "Number of loops", "key": "Ctrl mouse_wheel",
                 "value": "1"},
                {"label": "Apply cut", "key": "Enter / MMB"},
                {"label": "Remove last cut point", "key": "Backspace"},
                {"label": "Discard cut", "key": "Esc"},
            ]},
            {"id": "contour", "type": "group", "rows": [
                {"label": "Add ring across the surface", "key": "LMB drag"},
                {"label": "Continue from a border", "key": "LMB"},
                {"label": "Number of segments", "key": "mouse_wheel"},
                {"label": "Rotate last ring", "key": "Shift mouse_wheel"},
                {"label": "Discard unjoined ring or picked border", "key": "Esc"},
            ]},
        ]},
    ],
}


class Cursor:
    """Where the mouse meets the surface, on the stored half when symmetry is on."""

    def __init__(self, pos, normal, origin, direction, unit, mirrored):
        self.pos = pos
        self.normal = normal
        self.origin = origin
        self.direction = direction
        self.unit = unit          # scene size of one pixel at this depth
        self.mirrored = mirrored  # the mouse is over the mirrored half


class Hover:
    """What a click would act on, plus the shapes that preview it."""

    def __init__(self, action=None, target=None, points=(), lines=(), faces=(), warn=False):
        self.action = action
        self.target = target
        self.points = list(points)  # positions
        self.lines = list(lines)    # (positions, closed)
        self.faces = list(faces)    # position lists
        self.warn = warn


class Overlay:
    """The state's viewport drawables."""

    GREEN = (0.25, 1.0, 0.45, 1.0)
    RED = (1.0, 0.25, 0.2, 1.0)
    ORANGE = (1.0, 0.45, 0.05, 1.0)

    def __init__(self, viewer):
        self.viewer = viewer
        kinds = hou.drawableGeometryType

        def make(kind, name, **params):
            return hou.GeometryDrawable(viewer, kind, "ax_quad_draw_" + name, params=params)

        # A SimpleDrawable is lit like scene geometry, so the reference reads as a surface.
        self.reference = hou.SimpleDrawable(viewer, hou.Geometry(), "ax_quad_draw_reference")
        self.reference.setDisplayMode(hou.drawableDisplayMode.CurrentViewportMode)
        self.reference.enable(True)
        self.wire = make(kinds.Line, "wire", color1=(0.1, 0.75, 1.0, 1.0), line_width=1.5,
                         fade_factor=0.35)
        self.dots = make(kinds.Point, "dots", color1=(1.0, 0.8, 0.1, 1.0), radius=5,
                         fade_factor=0.35)
        self.face = make(kinds.Face, "face", color1=(0.25, 1.0, 0.45, 0.4), fade_factor=0.5)
        self.line = make(kinds.Line, "line", color1=self.GREEN, line_width=3, fade_factor=0.5)
        self.point = make(kinds.Point, "point", color1=self.GREEN, radius=8, fade_factor=0.5)
        self.picked_faces = make(kinds.Face, "picked_faces", color1=self.ORANGE[:3] + (0.4,),
                                 fade_factor=0.5)
        self.picked_lines = make(kinds.Line, "picked_lines", color1=self.ORANGE, line_width=3,
                                 fade_factor=0.5)
        self.picked_points = make(kinds.Point, "picked_points", color1=self.ORANGE, radius=8,
                                  fade_factor=0.5)
        self.all = (self.wire, self.dots, self.picked_faces, self.picked_lines,
                    self.picked_points, self.face, self.line, self.point)
        self._reference = None

    def show(self, visible):
        for drawable in self.all:
            drawable.show(visible)
        self.reference.show(visible and self._reference is not None)

    def set_reference(self, geometry):
        if geometry is not self._reference:
            self._reference = geometry
            if geometry is not None:
                self.reference.setGeometry(geometry)
            self.reference.show(geometry is not None)

    def set_mesh(self, mesh):
        geometry = store.to_geometry(mesh)
        self.wire.setGeometry(geometry)
        self.dots.setGeometry(geometry)

    @staticmethod
    def _shapes(points=(), polygons=()):
        """Geometry with loose points and (positions, closed) polygons."""
        geometry = hou.Geometry()
        geometry.createPoints([hou.Vector3(p) for p in points])
        for positions, closed in polygons:
            created = geometry.createPoints([hou.Vector3(p) for p in positions])
            geometry.createPolygons([created], closed)
        return geometry

    def set_hover(self, hover):
        color = self.RED if hover.warn else self.GREEN
        self.point.setGeometry(self._shapes(hover.points))
        self.line.setGeometry(self._shapes(polygons=hover.lines))
        self.face.setGeometry(self._shapes(polygons=[(f, True) for f in hover.faces]))
        for drawable in (self.point, self.line, self.face):
            alpha = 0.4 if drawable is self.face else 1.0
            drawable.setParams({"color1": color[:3] + (alpha,)})

    def set_selection(self, points, lines, faces):
        self.picked_points.setGeometry(self._shapes(points))
        self.picked_lines.setGeometry(self._shapes(polygons=[(p, False) for p in lines]))
        self.picked_faces.setGeometry(self._shapes(polygons=[(p, True) for p in faces]))

    def draw(self, handle):
        for drawable in self.all:
            drawable.draw(handle)

    def redraw(self):
        self.viewer.curViewport().draw()


class State:
    def __init__(self, state_name, scene_viewer, overlay=None):
        self.state_name = state_name
        self.scene_viewer = scene_viewer
        self.overlay = overlay or Overlay(scene_viewer)
        self.node = None
        self.mesh = qm.QuadMesh()
        self.revision = None
        self.extend_key = False
        self.loop_key = False
        self.mode = "draw"
        self.snap = False  # Shift is held while inserting a loop in Multi-Cut mode
        self.hover_cursor = None  # where the mouse is, for keys that act under it
        self.modifiers = False, False  # Shift and Ctrl at the last mouse event
        self.shown_hint = self.shown_prompt = None
        self.notice = False       # a message has replaced the prompt until the next click
        self.shown_loops = None   # loop count in the HUD
        self.cut = CutTool(self)
        self.select = SelectTool(self)
        self.contour = ContourTool(self)
        self.stroke = StrokeTool(self)
        self.tools = self.contour, self.stroke
        self._reset_gesture()

    # ---- lifecycle -------------------------------------------------------------------------

    def onEnter(self, kwargs):
        self.node = kwargs["node"]
        self.revision = None
        self.mode = "draw"
        self.notice = False
        self.shown_hint = self.shown_prompt = None
        self.cut.discard()
        self.select.clear()
        self._discard_tools()
        self.contour.reset()
        if self.node.input(1) is not None and not store.load(self.node).points:
            try:
                store.load_from_input(self.node)
            except hou.NodeError as error:
                self._message(error.instanceMessage())
        self._sync()
        self.overlay.show(True)
        self.scene_viewer.hudInfo(show=True, template=HUD, panel=hou.hudPanel.ToolInfo)
        self._update_hud()
        if self.node.input(0) is None:
            self._message("No reference connected: drawing on the construction plane.")
        self._refresh()

    def onResume(self, kwargs):
        self.extend_key = self.loop_key = False
        self.shown_hint = self.shown_prompt = None  # the interrupting tool may have its own
        self._sync()
        self.overlay.show(True)
        if self.mode == "cut":
            self.cut.show()
        elif self.mode == "draw":
            self.select.show(None)
        self._refresh()

    def onInterrupt(self, kwargs):
        """Called when the user orbits the view or the mouse leaves the viewport. The reference,
        mesh and pending cut stay visible; only the hover preview goes away."""
        self._cancel()
        self.cut.drop_press()
        self.select.drop_press()
        self.select.loop_released()
        for tool in self.tools:
            tool.drop_press()
        self.extend_key = self.loop_key = False
        if self.mode == "cut":
            self.cut.show()
        else:
            self._show(Hover(), None)
        self._refresh()

    def onExit(self, kwargs):
        self._cancel()
        self.cut.discard()
        self.select.clear()
        self._discard_tools()
        self.contour.reset()
        self.overlay.show(False)
        self.scene_viewer.clearPromptMessage()

    def _discard_tools(self):
        for tool in self.tools:
            tool.discard()

    def onDraw(self, kwargs):
        self.overlay.draw(kwargs["draw_handle"])

    def onDrawInterrupt(self, kwargs):
        self.overlay.draw(kwargs["draw_handle"])

    def _update_hud(self):
        self.shown_loops = self._loops()
        self.scene_viewer.hudInfo(values={
            "draw_loops": str(self.shown_loops),
            "cut_loops": str(self.shown_loops),
            "mode": MODE_LABELS[self.mode],
            "mode_g": MODES.index(self.mode),
            "mode_page": {"current": self.mode},
        })

    def _set_mode(self, mode):
        if mode == self.mode:
            return
        self._cancel()
        if self.mode == "cut":
            self.cut.apply()
            self.cut.discard()
        self.select.clear()
        self._discard_tools()
        self.contour.reset()
        self.mode = mode
        self.notice = False
        self.extend_key = self.loop_key = False
        self._show(Hover(), None)
        self._update_hud()
        self._refresh()

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        if item in ["mode_" + mode for mode in MODES]:
            self._set_mode(item[len("mode_"):])
        elif item in ACTIONS:
            self._run_action(item)
        elif self.mode == "cut" and self.action is None:
            if item == "cut_apply":
                self.cut.apply()
            elif item == "cut_remove_last":
                self.cut.remove_last()
            self._refresh()

    def _run_action(self, action):
        if self.action is not None or self.select.start_ray is not None:
            return  # a drag is in progress
        self.notice = False
        self._sync()
        if self.mode != "draw":
            self._message("%s needs Quad Draw mode (F)." % ACTIONS[action])
        elif action == "collapse" and not self.select:
            self.select.collapse_under(self.hover_cursor)
            self._show(Hover(), None)
        else:
            self.select.run(action)
        self._refresh()

    def _message(self, text):
        """Show a message in place of the prompt until the next click."""
        self.notice = True
        self.shown_prompt = None
        self.scene_viewer.setPromptMessage(text)

    def _prompt(self):
        """What to do next, for the bottom of the viewport."""
        if self.mode == "cut":
            if self.cut.anchors:
                return "Press Enter or middle-click to apply the cut."
            return "Click edges or points to lay out a cut, or drag from off the mesh to slice."
        if self.mode == "contour":
            if self.contour.picked is not None:
                return "Drag a line across the reference to bridge to the picked border."
            if self.contour.pending is not None:
                return "Drag a second line across the reference to bridge to this ring."
            return "Drag a line across the reference."
        if self.select:
            return "Middle-click to clear selection."
        if self.stroke.pending is not None:
            return "Ctrl-drag a second stroke to join to this one, or press Esc."
        return "Click to place dots, then Shift-click between them to fill a quad."

    def _refresh(self):
        """Update the hints, if they changed, and redraw the viewport."""
        hint = HINTS[self.mode]
        if hint != self.shown_hint:
            self.shown_hint = hint
            self.scene_viewer.setPromptMessage(hint, hou.promptMessageType.Message)
        prompt = self._prompt()
        if not self.notice and prompt != self.shown_prompt:
            self.shown_prompt = prompt
            self.scene_viewer.setPromptMessage(prompt)
        self.overlay.redraw()

    def _value(self, name, default):
        return project.parm_value(self.node, name, default)

    def _sync(self):
        """Pick up changes made outside the state: undo, buttons, a new reference."""
        self.symmetry = project.Symmetry(self.node)
        self.reference = project.reference(self.node)
        show = self.reference is not None and self._value("show_reference", 1)
        self.overlay.set_reference(self.reference.geometry if show else None)
        current = store.revision(self.node)
        if current != self.revision:
            self.revision = current
            self._set_mesh(store.load(self.node))

    def _set_mesh(self, mesh):
        self.mesh = mesh
        self.picker = Picker(mesh)
        self.cut.discard()  # its anchors refer to the previous mesh
        self.select.clear()
        self._discard_tools()
        self.overlay.set_mesh(mesh)

    # ---- options ---------------------------------------------------------------------------

    def _loops(self):
        """Number of edge loops to insert at once."""
        return min(max(int(self._value("loop_count", 1)), 1), MAX_LOOPS)

    def _loop_limits(self, mesh):
        """Where border loops stop: the corner angle and a test for edges on the mirror plane."""
        skip = None
        if self.symmetry.enabled:
            def skip(edge):
                return all(self.symmetry.on_plane(mesh.points[p]) for p in edge)
        return self._value("corner_angle", 60.0), skip

    def _loop(self, mesh, edge):
        """(edges, closed) of the edge loop, or of the border up to its corners."""
        return mesh.edge_loop(edge, *self._loop_limits(mesh))

    # ---- cursor ----------------------------------------------------------------------------

    def _pixel_size(self, pos, direction):
        """Scene size of one screen pixel at a position."""
        viewport = self.scene_viewer.curViewport()
        to_model = viewport.modelToGeometryTransform().inverted()
        axis = (1.0, 0.0, 0.0) if abs(direction[0]) < 0.9 else (0.0, 1.0, 0.0)
        side = qm.normalize(qm.cross(direction, axis))
        step = max(max(abs(c) for c in pos), 1.0) * 0.01
        a = viewport.mapToScreen(hou.Vector3(pos) * to_model)
        b = viewport.mapToScreen(hou.Vector3(qm.add(pos, qm.mul(side, step))) * to_model)
        return step / max((b - a).length(), 1e-6)

    def to_screen(self, pos):
        """Viewport pixel of a position."""
        viewport = self.scene_viewer.curViewport()
        to_model = viewport.modelToGeometryTransform().inverted()
        return tuple(viewport.mapToScreen(hou.Vector3(pos) * to_model))

    def screen_ray(self, x, y):
        """(origin, unit direction) of the view ray through a viewport pixel."""
        viewport = self.scene_viewer.curViewport()
        to_geometry = viewport.modelToGeometryTransform()
        direction, origin = viewport.mapToWorld(x, y)
        return (tuple(origin * to_geometry),
                qm.normalize(tuple(direction.multiplyAsDir(to_geometry))))

    def _cursor(self, ui_event):
        origin, direction = ui_event.ray()
        origin, direction = tuple(origin), qm.normalize(tuple(direction))
        if self.reference is not None:
            hit = self.reference.raycast(origin, direction)
            if hit is None and self.action is not None:
                return None  # a drag holds its last position on the surface
            if hit is None:
                # Past the silhouette, points that stick out can still be grabbed.
                for mirrored in ((False, True) if self.symmetry.enabled else (False,)):
                    o, d = origin, direction
                    if mirrored:
                        o = self.symmetry.reflect(o)
                        d = self.symmetry.reflect_direction(d)
                    near = self.picker.point_near_ray(
                        o, d, lambda p: self._pixel_size(
                            self.symmetry.reflect(p) if mirrored else p, direction),
                        self._value("pick_radius", 12))
                    if near is not None:
                        pos = self.mesh.points[near]
                        seen = self.symmetry.reflect(pos) if mirrored else pos
                        return Cursor(pos, qm.mul(d, -1.0), o, d,
                                      self._pixel_size(seen, direction), mirrored)
                return None
            pos, normal = hit
        else:
            try:
                pos = tuple(su.cplaneIntersection(self.scene_viewer, hou.Vector3(origin),
                                                  hou.Vector3(direction)))
            except hou.OperationFailed:  # looking along the plane
                return None
            if qm.dot(qm.sub(pos, origin), direction) <= 0:
                return None
            xform = self.scene_viewer.constructionPlane().transform()
            normal = qm.normalize(tuple(hou.Vector3(0, 0, 1) * xform.inverted().transposed()))
            if qm.dot(normal, direction) > 0:
                normal = qm.mul(normal, -1.0)
        unit = self._pixel_size(pos, direction)
        mirrored = self.symmetry.is_negative(pos)
        if mirrored:
            pos, origin = self.symmetry.reflect(pos), self.symmetry.reflect(origin)
            normal = self.symmetry.reflect_direction(normal)
            direction = self.symmetry.reflect_direction(direction)
        return Cursor(pos, normal, origin, direction, unit, mirrored)

    def _settle(self, positions):
        """dict of point id -> position, moved onto the surface."""
        settled = project.settle(positions.values(), self.reference, self.symmetry,
                                 self._value("surface_offset", 0.0))
        return dict(zip(positions, settled))

    def snap_parameter(self, t, snap):
        """Edge parameter rounded to the Cut Snap steps, from 0 to 1."""
        if not snap:
            return t
        step = max(self._value("cut_snap", 25), 1) / 100.0
        return min(max(round(t / step) * step, 0.0), 1.0)

    # ---- what is under the cursor ----------------------------------------------------------

    def _edge(self, cursor):
        return self.picker.edge(cursor.pos, cursor.direction,
                                self._value("pick_radius", 12) * cursor.unit)

    def _loop_parameters(self, t):
        """Edge parameters of the loops to insert: at `t`, or evenly spaced if several."""
        count = self._loops()
        if count > 1:
            return [i / (count + 1.0) for i in range(1, count + 1)]
        return [min(max(self.snap_parameter(t, self.snap), 0.02), 0.98)]

    def _insert_hover(self, edge, cuts):
        """Preview of the loops at the given parameters of `edge`."""
        points = self.mesh.points
        ring, _, closed = self.mesh.edge_ring(edge)
        lines = [[qm.lerp(points[a], points[b], t) for a, b in ring] for t in cuts]
        single = len(ring) == 1
        return Hover("insert", (edge, cuts), points=[p for p, in lines] if single else [],
                     lines=[] if single else [(line, closed) for line in lines])

    def _point(self, cursor):
        return self.picker.point(cursor.pos, cursor.direction,
                                 self._value("pick_radius", 12) * cursor.unit)

    def _line(self, points, closed=False):
        return [self.mesh.points[p] for p in points], closed

    def _loop_line(self, edges, closed):
        points = [edges[0][0]] + [b for _, b in edges]
        return self._line(points[:-1] if closed else points, closed)

    def _hover(self, cursor, button, shift, ctrl, extend):
        """The action a press would start here. `button` is "L" or "M"."""
        mesh = self.mesh
        if extend:
            found = self._edge(cursor)
            if not found or not mesh.is_border_edge(found[0]):
                return Hover()
            edges, closed = ([found[0]], False) if button == "L" else self._loop(
                mesh, found[0])
            return Hover("extend", (found[0], edges), lines=[self._loop_line(edges, closed)])

        if ctrl and shift:
            if button != "L":
                return Hover()
            point = self._point(cursor)
            if point is not None and mesh.is_loose(point):
                return Hover("delete_point", point, points=[mesh.points[point]], warn=True)
            found = self._edge(cursor)
            if found and not mesh.is_border_edge(found[0]):
                loop, closed = mesh.edge_loop(found[0])
                return Hover("dissolve", found[0], lines=[self._loop_line(loop, closed)],
                             warn=True)
            face = self.picker.face(cursor.pos, cursor.direction)
            if face is None:
                return Hover()
            return Hover("delete_face", face, faces=[self._line(mesh.faces[face])[0]], warn=True)

        if ctrl:
            found = self._edge(cursor)
            if not found:
                return Hover()
            edge, t = found
            return self._insert_hover(edge, self._loop_parameters(0.5 if button == "M" else t))

        if shift:
            if button != "L":
                return Hover()
            points, edges, faces = self.select.pick(cursor) if self.mode == "draw" else (
                (), (), ())
            if points or edges or faces:
                return Hover("relax", points=[mesh.points[p] for p in points],
                             lines=[self._line(e) for e in edges],
                             faces=[self._line(mesh.faces[f])[0] for f in faces])
            quad = mesh.find_fill_quad(cursor.pos, cursor.normal, self._visible_near(cursor))
            if quad is None:
                return Hover("relax")
            return Hover("fill", quad, faces=[self._line(quad)[0]],
                         points=self._line(quad)[0])

        found = self._edge(cursor)
        if button == "M":
            if not found:
                return Hover()
            loop, closed = self._loop(mesh, found[0])
            return Hover("slide", found[0], lines=[self._loop_line(loop, closed)])
        point = self._point(cursor)
        if point is not None:
            return Hover("move", (point,), points=[mesh.points[point]])
        if found:
            return Hover("move", found[0], lines=[self._line(found[0])])
        face = self.picker.face(cursor.pos, cursor.direction)
        if face is not None:
            return Hover("move", mesh.faces[face], faces=[self._line(mesh.faces[face])[0]])
        return Hover("place")

    def _visible_near(self, cursor):
        """Points close to the cursor that the reference does not hide."""
        near = self.picker.nearest(cursor.pos, 16)
        if self.reference is None:
            return near
        slack = 6.0 * cursor.unit + abs(self._value("surface_offset", 0.0))
        return [p for p in near
                if not self.reference.hides(cursor.origin, self.mesh.points[p], slack)]

    # ---- events ----------------------------------------------------------------------------

    def onMouseEvent(self, kwargs):
        self.node = kwargs["node"]
        ui_event = kwargs["ui_event"]
        device = ui_event.device()
        reason = ui_event.reason()
        screen = (device.mouseX(), device.mouseY())
        left, middle = device.isLeftButton(), device.isMiddleButton()

        if self.action is None:
            self._sync()
        cursor = self._cursor(ui_event)
        self.hover_cursor = cursor
        if self.shown_loops != self._loops():
            self._update_hud()
        shift, ctrl = self.modifiers = device.isShiftKey(), device.isCtrlKey()

        done = reason in (hou.uiEventReason.Changed, hou.uiEventReason.Picked)
        if self.action is None and self.cancelled:
            # Esc was pressed or a cut applied: wait for the button to come up.
            self.cancelled = (left or middle) and not done
            return True
        if self.action is None and (left or middle or done):
            self.notice = False

        if self.mode == "draw" and self.loop_key and self.select.start_ray is None:
            click = reason == hou.uiEventReason.Picked
            pressed = left or middle or click
            if pressed:
                self.stroke.discard()
            self.select.loop_mouse(cursor, shift, ctrl, pressed, middle)
            self.cancelled = pressed and not click  # ignore the button until it comes up
            self._refresh()
            return True

        if self.mode == "contour":
            origin, direction = ui_event.ray()
            ray = Ray(tuple(origin), qm.normalize(tuple(direction)), screen)
            click = reason == hou.uiEventReason.Picked
            released = not left or reason in (hou.uiEventReason.Changed,
                                              hou.uiEventReason.Picked)
            self.contour.mouse(cursor, ray, left, click, released)
            self._refresh()
            return True

        if self.mode == "draw" and (self._stroke_event(ui_event, cursor, screen)
                                    or self._box_event(ui_event, cursor, screen)):
            self._refresh()
            return True

        self.snap = False
        if self.mode == "cut":
            if self.action is None and not (ctrl and self.cut.pressed is None):
                origin, direction = ui_event.ray()
                ray = Ray(tuple(origin), qm.normalize(tuple(direction)), screen)
                picked = reason == hou.uiEventReason.Picked
                released = not left or reason in (hou.uiEventReason.Changed,
                                                  hou.uiEventReason.Picked)
                self.cut.mouse(cursor, ray, shift, left, middle, picked, released)
                self._refresh()
                return True
            if self.action is None and self.cut.anchors:
                if left or middle or reason == hou.uiEventReason.Picked:
                    self._message("Apply or discard the pending cut before inserting a loop.")
                return True
            # Ctrl inserts loops as in Quad Draw, where Shift would mean delete.
            self.snap, shift = shift, False

        if self.action is None:
            click = reason == hou.uiEventReason.Picked
            if left or middle or click:
                button = "M" if middle else "L"
                if cursor is not None:
                    self._begin(cursor, screen, button, shift, ctrl)
                    if click:
                        self._finish(cursor)
                        self.cancelled = False  # no button is left to wait for
            else:
                hover = Hover()
                if cursor is not None:
                    hover = self._hover(cursor, "L", shift, ctrl, self.extend_key)
                self._show(hover, cursor)
        else:
            if cursor is not None:
                self.last_cursor = cursor
            moved = max(abs(screen[0] - self.start_screen[0]),
                        abs(screen[1] - self.start_screen[1]))
            self.moved = self.moved or moved >= DRAG_PIXELS
            held = left if self.button == "L" else middle
            finished = not held or reason in (hou.uiEventReason.Changed,
                                              hou.uiEventReason.Picked)
            if self.moved and cursor is not None:
                self._drag(cursor)
            if finished:
                self._finish(self.last_cursor)
        self._refresh()
        return True

    def _stroke_event(self, ui_event, cursor, screen):
        """Ctrl-drag that starts away from any edge draws a stroke; on an edge, Ctrl inserts a
        loop. True if the event belongs to a stroke."""
        device = ui_event.device()
        reason = ui_event.reason()
        click = reason == hou.uiEventReason.Picked
        left = device.isLeftButton()
        if self.stroke.stroke is None:
            starts = (self.action is None and left and not click and cursor is not None
                      and device.isCtrlKey() and not device.isShiftKey()
                      and not self.extend_key and not self._edge(cursor))
            if not starts:
                return False
            self.select.clear()  # the stroke draws on the selection's overlay
        released = not left or click or reason == hou.uiEventReason.Changed
        self.stroke.mouse(cursor, screen, left, click, released)
        return True

    def _box_event(self, ui_event, cursor, screen):
        """A press on empty space: a drag selects with a box, a click places a dot or clears the
        selection. True if the event belongs to such a press."""
        device = ui_event.device()
        reason = ui_event.reason()
        click = reason == hou.uiEventReason.Picked
        left = device.isLeftButton()
        if self.select.start_ray is None:
            # A single-event click over the surface is left to the gestures.
            starts = (self.action is None and left and (cursor is None or (
                          not click and not self.select.under(cursor)))
                      and not device.isShiftKey() and not device.isCtrlKey()
                      and not self.extend_key)
            if not starts:
                return False
        origin, direction = ui_event.ray()
        ray = Ray(tuple(origin), qm.normalize(tuple(direction)), screen)
        released = not left or click or reason == hou.uiEventReason.Changed
        if released and not self.select.moved_to(ray):
            self.select.drop_press()
            if cursor is not None:
                self._begin(cursor, screen, "L", False, False)
                self._finish(cursor)
            elif self.select:
                self.select.clear()
            return True
        if self.select.start_ray is None:
            self.stroke.discard()
        self.select.mouse(cursor, ray, False, False, left, False, released)
        return True

    def onMouseDoubleClickEvent(self, kwargs):
        """Called after onMouseEvent has handled the clicks. This event has no valid ray, so the
        cursor and modifier keys come from the last mouse event."""
        if self.mode != "draw":
            return False
        if self.loop_key:
            return True  # both clicks were handled as clicks with A held
        shift, ctrl = self.modifiers
        if ctrl or self.extend_key or self.written:
            return False
        self._sync()
        if self.hover_cursor is None or not self.select.under(self.hover_cursor):
            return False
        self._reset_gesture()  # the second press has begun a gesture of its own
        self.stroke.discard()
        self.select.select_loop(self.hover_cursor, shift, ctrl)
        self.cancelled = True  # the button coming up must not select a single element again
        self._refresh()
        return True

    def onMouseWheelEvent(self, kwargs):
        device = kwargs["ui_event"].device()
        up = device.mouseWheel() > 0
        if self.mode == "contour":
            if device.isCtrlKey():
                return False
            change = self.contour.rotate if device.isShiftKey() else self.contour.adjust_count
            changed = change(1 if up else -1)
            self._refresh()
            return changed
        if device.isCtrlKey() and not device.isShiftKey():
            # Right after a stroke the wheel sets its rows; any other edit or Esc ends that.
            if self.mode == "draw" and self.stroke.latest is not None:
                changed = self.stroke.adjust_count(1 if up else -1)
                self._refresh()
                return changed
            return self._change_loops(1 if up else -1)
        parm = kwargs["node"].parm("relax_radius")
        if not device.isShiftKey() or parm is None or self.mode != "draw":
            return False
        with hou.undos.disabler():
            parm.set(min(max(parm.eval() * (1.1 if up else 1 / 1.1), 5), 500))
        self._message("Relax brush: %d px" % parm.eval())
        return True

    def _change_loops(self, step):
        """Change the number of loops to insert and refresh the preview."""
        parm = self.node.parm("loop_count")
        if parm is None or self.action not in (None, "insert"):
            return False
        with hou.undos.disabler():
            parm.set(min(max(self._loops() + step, 1), MAX_LOOPS))
        self._update_hud()
        if self.action == "insert":
            self._aim_insert(self.last_cursor)
        elif self.hover_cursor is not None and not (self.mode == "cut" and self.cut.anchors):
            self._show(self._hover(self.hover_cursor, "L", False, True, False),
                       self.hover_cursor)
        self._refresh()
        return True

    def _hold_key(self, device):
        """Name of the flag for a key this mode uses while held, or None."""
        key = device.keyString().lower().split("+")[-1].split(" ")[-1]
        return {("draw", EXTEND_KEY): "extend_key",
                ("draw", LOOP_KEY): "loop_key"}.get((self.mode, key))

    def onKeyEvent(self, kwargs):
        device = kwargs["ui_event"].device()
        if device.keyString().lower() == "esc" and self.action is not None:
            self._cancel()
            self.cancelled = True
            self._refresh()
            return True
        if device.keyString().lower() == "esc" and self.mode == "cut" and (
                self.cut.anchors or self.cut.pressed):
            self.cancelled = self.cut.pressed is not None
            self.cut.discard()
            self.cut.show()
            self._refresh()
            return True
        if device.keyString().lower() == "esc" and self.mode == "draw" and (
                self.select or self.select.start_ray):
            self.cancelled = self.select.start_ray is not None
            if self.select.start_ray:
                self.select.drop_press()
            else:
                self.select.clear()
            self.select.show(None)
            self._refresh()
            return True
        if device.keyString().lower() == "esc" and self.mode == "contour" and (
                self.contour.pending or self.contour.band or self.contour.picked
                or self.contour.start_ray):
            self.cancelled = False
            if self.contour.start_ray:
                self.contour.drop_press()
                self.cancelled = True
            else:
                self.contour.discard()
            self._show(Hover(), None)
            self._refresh()
            return True
        if (device.keyString().lower() == "esc" and self.mode == "draw" and (
                self.stroke.stroke or self.stroke.pending or self.stroke.latest)):
            if self.stroke.stroke is not None:
                self.stroke.drop_press()
                self.cancelled = True
            else:
                self.stroke.discard()
            self._show(Hover(), None)
            self._refresh()
            return True
        return self._hold_key(device) is not None

    def onKeyTransitEvent(self, kwargs):
        device = kwargs["ui_event"].device()
        name = self._hold_key(device)
        if name is None:
            return False
        # A repeat means the key is still held, also after onInterrupt cleared the flag.
        setattr(self, name, device.isKeyDown() or device.isAutoRepeat())
        if name == "loop_key" and not self.loop_key:
            self.select.loop_released()
        return True

    def _show(self, hover, cursor, mirrored=False):
        """Show a preview on the half of the model the mouse is over."""
        if mirrored or (cursor is not None and cursor.mirrored):
            flip = self.symmetry.reflect
            hover = Hover(hover.action, hover.target, map(flip, hover.points),
                          [(list(map(flip, line)), closed) for line, closed in hover.lines],
                          [list(map(flip, face)) for face in hover.faces], hover.warn)
        self.overlay.set_hover(hover)

    # ---- gestures --------------------------------------------------------------------------

    def _reset_gesture(self):
        self.action = None
        self.target = None
        self.button = None
        self.moved = False
        self.cancelled = False
        self.base = None          # mesh at the start of the gesture
        self.written = False      # the drag has written to the node
        self.weld_target = None
        self.snapped = {}         # dragged points that snapped: id -> (target, free position)
        self.extended = False

    def _begin(self, cursor, screen, button, shift, ctrl):
        hover = self._hover(cursor, button, shift, ctrl, self.extend_key)
        self._show(hover, cursor)
        if hover.action is None:
            if button == "M" and not (ctrl or self.extend_key) and self.mode == "draw":
                self.select.middle_click(cursor, screen, shift, ctrl)
                self.cancelled = True  # ignore the button until it comes up
            return
        self.action, self.target, self.button = hover.action, hover.target, button
        self.start_cursor = self.last_cursor = cursor
        self.start_screen = screen
        self.moved = False
        self.base = self.mesh.copy()

    def _write(self, mesh):
        """Show a mesh mid-gesture, outside the undo stack."""
        self.mesh = mesh
        self.revision = store.save(self.node, mesh)
        self.written = True
        self.overlay.set_mesh(mesh)
        self.select._draw()  # the selection follows the drag

    def _place(self, cursor):
        mesh = self.base.copy()
        mesh.add_point(self._settle({0: cursor.pos})[0])
        return mesh

    def _drag(self, cursor):
        delta = qm.sub(cursor.pos, self.start_cursor.pos)
        action = self.action
        if action == "move":
            self._drag_move(cursor, delta)
        elif action == "slide":
            self._drag_slide(delta)
        elif action == "extend":
            self._drag_extend(delta)
        elif action == "insert":
            self._aim_insert(cursor)
        elif action in ("relax", "fill"):
            # A fill that turns into a drag is a relax stroke.
            self.action = "relax"
            self._drag_relax(cursor)

    def _aim_insert(self, cursor):
        """Update the loops being inserted for the cursor position and the loop count."""
        edge = self.target[0]
        t = 0.5
        if self.button == "L":
            t = self.picker.edge_parameter(edge, cursor.pos, cursor.direction)
        hover = self._insert_hover(edge, self._loop_parameters(t))
        self.target = hover.target
        self._show(hover, cursor)

    def _drag_move(self, cursor, delta):
        mesh = self.base.copy()
        self.weld_target = None
        if len(self.target) == 1:
            point = self.target[0]
            self.weld_target = self.picker.point(
                cursor.pos, cursor.direction, self._value("weld_radius", 12) * cursor.unit,
                skip=(point,))
            if self.weld_target is not None:
                mesh.move({point: mesh.points[self.weld_target]})
            else:
                mesh.move(self._settle({point: cursor.pos}))
        else:
            free = self._settle({p: qm.add(mesh.points[p], delta) for p in self.target})
            mesh.move(free)
            ends = self.target if len(self.target) == 2 and self.base.is_border_edge(
                self.target) else None
            self._snap(mesh, free, self.target, ends)
        self._write(mesh)
        shown = [mesh.points[p] for p in self.target]
        self._show(Hover(points=shown if len(shown) == 1 else
                         [mesh.points[t] for t, _ in self.snapped.values()],
                         lines=[(shown, len(shown) > 2)] if len(shown) > 1 else []), cursor)

    def _drag_slide(self, delta):
        mesh = self.base.copy()
        rails = mesh.slide_rails(self.target, *self._loop_limits(self.base))
        ends = [r for r in rails if r[0] in self.target]

        def travel(side):
            """Drag distance as a fraction of the rail on one side of the picked edge."""
            rail = (0.0, 0.0, 0.0)
            for row in ends:
                if row[side] is None:
                    return 0.0
                rail = qm.add(rail, qm.sub(mesh.points[row[side]], mesh.points[row[0]]))
            rail = qm.mul(rail, 1.0 / len(ends))
            return min(max(qm.dot(delta, rail) / max(qm.dot(rail, rail), 1e-18), 0.0), 0.95)

        loop, closed = self._loop(self.base, self.target)
        left, right = travel(1), travel(2)
        mesh.move(self._settle(mesh.slide(rails, left if left >= right else -right)))
        self._write(mesh)
        self._show(Hover(lines=[self._loop_line(loop, closed)]), self.last_cursor)

    def _outward(self, mesh, edge):
        """Unit direction pointing away from the face that owns a border edge."""
        a, b = (mesh.points[p] for p in edge)
        along = qm.normalize(qm.sub(b, a))
        out = qm.sub(a, mesh.face_center(mesh.edges[qm.edge_key(*edge)][0]))
        return qm.normalize(qm.sub(out, qm.mul(along, qm.dot(out, along))))

    def _drag_extend(self, delta):
        picked, edges = self.target
        mesh = self.base.copy()
        if len(edges) == 1:
            offsets = {p: delta for p in picked}
        else:
            amount = qm.dot(delta, self._outward(mesh, picked))
            offsets = {}
            for edge in edges:
                out = self._outward(mesh, edge)
                for p in edge:
                    offsets[p] = qm.add(offsets.get(p, (0.0, 0.0, 0.0)), out)
            offsets = {p: qm.mul(qm.normalize(o), amount) for p, o in offsets.items()}
        # Points on the mirror plane stay on it so the seam remains closed.
        for p in offsets:
            if self.symmetry.on_plane(mesh.points[p]):
                offset = list(offsets[p])
                offset[self.symmetry.axis] = 0.0
                offsets[p] = tuple(offset)
        grown = mesh.extend_edges(edges)
        if grown is None:
            return
        free = self._settle({new: qm.add(mesh.points[old], offsets[old])
                             for old, new in grown.items()})
        mesh.move(free)
        ends = tuple(grown[p] for p in picked) if len(edges) == 1 else None
        self._snap(mesh, free, tuple(grown), ends)
        self.extended = True
        self._write(mesh)
        self._show(Hover(points=[mesh.points[t] for t, _ in self.snapped.values()],
                         lines=[([mesh.points[grown[p]] for p in edge], False)
                                for edge in edges]), self.last_cursor)

    def _snap(self, mesh, free, sources, ends):
        """Snap dragged points onto existing ones and remember the pairs for welding.

        `free` holds the dragged points' positions by id. `sources` are the existing points the
        drag started from, which are never targets. `ends` are the dragged ends of a border edge
        that may join another border edge, or None.
        """
        targets = self._snap_targets(mesh, free, sources, ends)
        mesh.move({p: mesh.points[target] for p, target in targets.items()})
        # Free positions are kept for points whose weld is refused on release.
        self.snapped = {p: (target, free[p]) for p, target in targets.items()}

    def _snap_targets(self, mesh, free, sources, ends):
        """Dragged point id -> id of the existing point it snaps to."""
        cursor = self.last_cursor
        if ends:
            # With the cursor on another border edge, join the two edges end to end.
            found = self._edge(cursor)
            if found and self.base.is_border_edge(found[0]) and not set(found[0]) & set(sources):
                a, b = ends

                def gap(c, d):
                    return (qm.length(qm.sub(free[a], mesh.points[c]))
                            + qm.length(qm.sub(free[b], mesh.points[d])))
                c, d = found[0]
                return {a: c, b: d} if gap(c, d) <= gap(d, c) else {a: d, b: c}
        radius = self._value("weld_radius", 12) * cursor.unit
        near = []
        for p, pos in free.items():
            target = self.picker.point(pos, cursor.direction, radius, skip=tuple(sources))
            if target is not None:
                near.append((qm.length(qm.sub(mesh.points[target], pos)), p, target))
        # Two dragged points can't share a target; the closer one gets it.
        targets = {}
        for _, p, target in sorted(near):
            if target not in targets.values():
                targets[p] = target
        return targets

    def _drag_relax(self, cursor):
        radius = self._value("relax_radius", 60) * cursor.unit
        weights = {p: (1.0 - (d / radius) ** 2) ** 2
                   for p, d in self.picker.near(cursor.pos, radius).items()}
        moved = self.mesh.relax(weights, self._value("relax_strength", 0.5))
        if moved:
            mesh = self.mesh.copy()
            mesh.move(self._settle(moved))
            self._write(mesh)
        ring = self._ring(cursor, radius)
        self._show(Hover(lines=[(ring, True)]), cursor)

    @staticmethod
    def _ring(cursor, radius, count=32):
        axis = (1.0, 0.0, 0.0) if abs(cursor.normal[0]) < 0.9 else (0.0, 1.0, 0.0)
        x = qm.normalize(qm.cross(axis, cursor.normal))
        y = qm.cross(cursor.normal, x)
        out = []
        for i in range(count):
            angle = 2.0 * pi * i / count
            out.append(qm.add(cursor.pos, qm.add(
                qm.mul(x, radius * cos(angle)), qm.mul(y, radius * sin(angle)))))
        return out

    def _finish(self, cursor):
        """End the gesture and store the result as one undo step."""
        action, target = self.action, self.target
        if action is None:
            return
        if not self.moved and self._click_selection(cursor):
            return
        label = None
        if action == "place":
            if self.select:
                self.select.clear()
            else:
                self.mesh, label = self._place(self.start_cursor), "Place Dot"
        elif action == "move" and self.moved:
            label = "Move"
            if self.weld_target is not None:
                mesh = self.mesh.copy()
                if mesh.weld(target[0], self.weld_target):
                    self.mesh, label = mesh, "Weld Points"
                else:
                    self._message("Can't weld these points: the result would be non-manifold.")
                    self.mesh = self.base
                    label = None
            elif self.snapped and self._weld_snapped():
                label = "Weld Points"
        elif action == "slide" and self.moved:
            label = "Slide Edge Loop"
        elif action == "extend" and self.extended:
            label = "Extend Edges"
            self._weld_snapped()
        elif action == "relax" and self.written:
            label = "Relax"
        elif action == "fill" and not self.moved:
            if self.mesh.add_face(target, cursor.normal) is not None:
                label = "Fill Quad"
        elif action == "insert":
            new = self.mesh.insert_loop(*target)
            if new:
                self.mesh.move(self._settle({p: self.mesh.points[p] for p in new}))
                label = "Insert Edge Loop" if len(target[1]) == 1 else "Insert Edge Loops"
        elif not self.moved:
            if action == "delete_point" and self.mesh.delete_point(target):
                label = "Delete Dot"
            elif action == "delete_face" and self.mesh.delete_face(target):
                label = "Delete Face"
            elif action == "dissolve":
                if self.mesh.dissolve_loop(target):
                    label = "Delete Edge Loop"
                else:
                    self._message("Can't remove this edge loop.")
        result, base, written = self.mesh, self.base, self.written
        if label is None:
            result = base
        if written:
            # Put the starting mesh back first, so undo returns to it and not to mid-drag.
            self.revision = store.save(self.node, base)
        if label:
            self.revision = store.save(self.node, result, label)
        selected = self.select.points, self.select.edges, self.select.faces
        self._reset_gesture()
        self._set_mesh(result)
        if label in KEPT_SELECTION or (label is None and not written):
            self.select.points, self.select.edges, self.select.faces = selected
            self.select._draw()
        self._show(Hover(), None)

    def _click_selection(self, cursor):
        """Handle a press that did not move as a selection click. False if it isn't one."""
        action, button = self.action, self.button
        under = self.select.under(cursor)
        if button == "M":
            if action != "slide":
                return False
        elif not under or action not in ("move", "relax", "fill"):
            return False
        toggle = action != "move"
        screen = self.start_screen
        self._reset_gesture()
        self.stroke.discard()
        if button == "M":
            self.select.middle_click(cursor, screen, False, False)
        else:
            self.select.click(cursor, toggle)
        return True

    def _weld_snapped(self):
        """Weld dragged points to the points they snapped to. True if any weld worked."""
        welded = False
        for p, (target, free) in self.snapped.items():
            # An earlier weld can collapse a face and take its points with it.
            if p not in self.mesh.points or target not in self.mesh.points:
                continue
            if self.mesh.weld(p, target):
                welded = True
            else:
                self.mesh.move({p: free})
                self._message("Some points could not be welded: the result would be "
                              "non-manifold.")
        return welded

    def _cancel(self):
        if self.action is None:
            return
        base, written = self.base, self.written
        self._reset_gesture()
        if written:
            self.revision = store.save(self.node, base)
        self._set_mesh(base)
        self._show(Hover(), None)


def create_template(state_name, label, icon):
    template = hou.ViewerStateTemplate(state_name, label, hou.sopNodeTypeCategory())
    # Looks State up on every entry, so reloading this module takes effect. Houdini would keep
    # using the class itself. It passes the arguments by name.
    template.bindFactory(lambda state_name, scene_viewer: State(state_name, scene_viewer))
    template.bindIcon(icon)

    hotkeys = hou.PluginHotkeyDefinitions()

    def add_action(menu, name, text, key):
        symbol = su.defineHotkey(hotkeys, state_name, name, key, text)
        menu.addActionItem(name, text, hotkey=symbol)

    menu = hou.ViewerStateMenu("ax_quad_draw_menu", label)
    modes = hou.ViewerStateMenu("ax_quad_draw_modes", "Change Mode")
    add_action(modes, "mode_draw", "Quad Draw Mode", "F")
    add_action(modes, "mode_cut", "Multi-Cut Mode", "G")
    add_action(modes, "mode_contour", "Contours Mode", "J")
    menu.addMenu(modes)
    menu.addSeparator()
    menu.addActionItem("cut_apply", "Apply Cut", hotkey=ACCEPT_HOTKEY)
    add_action(menu, "cut_remove_last", "Remove Last Cut Point", "Backspace")
    menu.addSeparator()
    # The same keys as Topo Build.
    for name, key in (("collapse", "Shift+X"), ("circle", "Shift+C"), ("space", "Shift+E"),
                      ("straighten", "Shift+S"), ("delete", "Del")):
        add_action(menu, name, ACTIONS[name], key)
    template.bindMenu(menu)
    template.bindHotkeyDefinitions(hotkeys)
    return template
