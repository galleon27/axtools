"""Tests for the AX_quad_draw HDA and its viewer state. Run under hython.

    hython -m unittest tests.test_ax_quad_draw_hou.NodeTests
    hython -m unittest tests.test_ax_quad_draw_hou.GestureTests
    hython -m unittest tests.test_ax_quad_draw_hou.CutTests
    hython -m unittest tests.test_ax_quad_draw_hou.SelectTests

The state runs against a fake top-down orthographic viewport, so these tests cover which
operation each input triggers. Drawing, key capture and feel need the Houdini GUI.
"""
import os
import sys
from math import cos, pi, sin
import tempfile
import unittest

try:
    import hou
except ImportError:
    hou = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDA = os.path.join(ROOT, "otls", "AX_quad_draw.hdalc")
if hou is not None:
    sys.path.insert(0, os.path.join(ROOT, "python3.13libs"))
    import ax_quad_draw
    from ax_quad_draw import mesh as qm, project, state, store

PIXELS = 100.0  # screen pixels per scene unit in the fake viewport


def grid_mesh(cols, rows, x0=0.0, y0=0.0):
    w = cols + 1
    return qm.QuadMesh(
        [(x0 + x, y0 + y, 0.0) for y in range(rows + 1) for x in range(w)],
        [(y * w + x, y * w + x + 1, (y + 1) * w + x + 1, (y + 1) * w + x)
         for y in range(rows) for x in range(cols)])


@unittest.skipIf(hou is None, "needs hython")
class Base(unittest.TestCase):
    def setUp(self):
        hou.hipFile.clear(suppress_save_prompt=True)
        project.clear_cache()
        hou.hda.installFile(HDA)
        self.geo = hou.node("/obj").createNode("geo")
        # Reference: a dense XY plane at z = 0, facing +Z.
        self.ref = self.geo.createNode("grid")
        self.ref.parmTuple("size").set((20, 20))
        self.ref.parm("orient").set("xy")
        self.ref.parm("rows").set(41)
        self.ref.parm("cols").set(41)
        self.node = self.geo.createNode("AX_quad_draw")
        self.node.setInput(0, self.ref)

    def counts(self, node=None):
        geo = (node or self.node).geometry()
        return geo.intrinsicValue("pointcount"), geo.intrinsicValue("primitivecount")


class NodeTests(Base):
    def test_interface(self):
        self.assertAlmostEqual(self.node.color().rgb()[0], 0.145, places=3)
        self.assertEqual(self.node.type().definition().sections()["DefaultState"].contents(),
                         ax_quad_draw.STATE_NAME)
        for parm in self.node.parms():
            template = parm.parmTemplate()
            if template.type() != hou.parmTemplateType.FolderSet and not template.isHidden():
                self.assertTrue(template.help(), parm.name())
        self.assertEqual(self.node.type().maxNumInputs(), 2)

    def test_cooks_empty_then_with_mesh(self):
        self.assertEqual(self.counts(), (0, 0))
        store.save(self.node, grid_mesh(2, 2), "x")
        self.assertEqual(self.counts(), (9, 4))
        self.assertFalse(self.node.errors())
        self.assertIsNone(self.node.geometry().findGlobalAttrib(store.REVISION))

    def test_front_faces_point_at_the_viewer(self):
        store.save(self.node, grid_mesh(1, 1))
        self.assertGreater(self.node.geometry().prim(0).normal()[2], 0.9)
        loaded = store.load(self.node)
        self.assertGreater(loaded.face_normal(0)[2], 0.9)

    def test_remove_dots(self):
        mesh = grid_mesh(1, 1)
        mesh.add_point((5, 5, 0))
        store.save(self.node, mesh)
        self.assertEqual(self.counts(), (4, 1))
        self.node.parm("remove_dots").set(0)
        self.assertEqual(self.counts(), (5, 1))

    def test_survives_scene_file(self):
        store.save(self.node, grid_mesh(3, 1), "x")
        path = self.node.path()
        with tempfile.TemporaryDirectory() as folder:
            hip = os.path.join(folder, "t.hiplc").replace("\\", "/")
            hou.hipFile.save(hip)
            hou.hipFile.clear(suppress_save_prompt=True)
            hou.hipFile.load(hip, suppress_save_prompt=True)
            self.assertEqual(self.counts(hou.node(path)), (8, 3))
            self.assertEqual(len(store.load(hou.node(path)).faces), 3)
            hou.hipFile.clear(suppress_save_prompt=True)

    def test_undo_is_one_step(self):
        store.save(self.node, grid_mesh(1, 1), "First")
        first = store.revision(self.node)
        store.save(self.node, grid_mesh(2, 1), "Second")
        self.assertEqual(hou.undos.undoLabels()[0], "Second")
        hou.undos.performUndo()
        self.assertEqual(store.revision(self.node), first)
        self.assertEqual(self.counts(), (4, 1))

    def test_reproject_follows_a_changed_reference(self):
        store.save(self.node, grid_mesh(2, 2), "x")
        move = self.geo.createNode("xform")
        move.setInput(0, self.ref)
        move.parm("tz").set(1.5)
        self.node.setInput(0, move)
        self.assertAlmostEqual(self.node.geometry().boundingBox().maxvec()[2], 0.0)
        self.node.parm("reproject").pressButton()
        self.assertAlmostEqual(self.node.geometry().boundingBox().minvec()[2], 1.5, places=4)
        move.parm("tz").set(2.0)  # same input, new cook
        self.node.parm("surface_offset").set(0.25)
        self.node.parm("reproject").pressButton()
        heights = self.node.geometry().boundingBox()
        self.assertAlmostEqual(abs(heights.minvec()[2] - 2.0), 0.25, places=4)

    def test_symmetry_welds_the_seam(self):
        for axis in range(3):
            order = {0: (0, 1, 2), 1: (2, 0, 1), 2: (1, 2, 0)}[axis]
            mesh = grid_mesh(2, 2)
            mesh.move({p: tuple(pos[i] for i in order) for p, pos in mesh.points.items()})
            store.save(self.node, mesh)
            self.node.parm("sym_axis").set(axis)
            self.node.parm("symmetry").set(1)
            self.assertEqual(self.counts(), (15, 8), axis)
            result = store.from_geometry(self.node.geometry())
            self.assertTrue(store.is_sound(result))  # manifold, consistent winding
            self.node.parm("symmetry").set(0)

    def test_symmetry_hides_the_negative_half_without_deleting_it(self):
        store.save(self.node, grid_mesh(4, 1, x0=-2.0))
        self.node.parm("symmetry").set(1)
        self.assertEqual(self.counts(), (10, 4))
        self.node.parm("symmetry").set(0)
        self.assertEqual(self.counts(), (10, 4))
        self.assertEqual(len(store.load(self.node).faces), 4)

    def test_load_existing_mesh(self):
        with self.assertRaises(hou.NodeError):
            store.load_from_input(self.node)
        source = self.geo.createNode("box")
        self.node.setInput(1, source)
        self.node.parm("load_input").pressButton()
        self.assertEqual(self.counts(), (8, 6))
        a, b = source.geometry().prim(0).normal(), self.node.geometry().prim(0).normal()
        self.assertAlmostEqual(a.dot(b), 1.0, places=4)

    def test_buttons(self):
        store.save(self.node, grid_mesh(1, 1))
        self.node.parm("reload").pressButton()
        self.assertEqual(self.counts(), (4, 1))
        self.node.parm("clear").pressButton()
        self.assertEqual(self.counts(), (0, 0))

    def test_instances_are_independent(self):
        other = self.geo.createNode("AX_quad_draw")
        store.save(self.node, grid_mesh(1, 1))
        self.assertEqual(self.counts(other), (0, 0))

    def test_projection_reaches_the_surface(self):
        ball = self.geo.createNode("sphere")
        ball.parm("type").set("polymesh")
        ball.parm("rows").set(60)
        ball.parm("cols").set(60)
        ref = project.Reference(ball.geometry())
        for offset in (0.0, 0.1):
            for pos in ref.project([(2, 0.3, 0), (0.1, 0.4, 0.2), (0, 3, 1)], offset):
                self.assertAlmostEqual(qm.length(pos), 1.0 + offset, delta=0.01)


class FakeOverlay:
    def __init__(self):
        self.hover = None

    def show(self, visible):
        self.visible = visible

    def draw(self, handle):
        self.drawn = handle

    def set_reference(self, geometry):
        self.reference = geometry

    def set_mesh(self, mesh):
        pass

    def set_hover(self, hover):
        self.hover = hover

    def set_selection(self, points, lines, faces):
        self.selection = points, lines, faces

    def redraw(self):
        pass


class FakeViewer:
    """Looks down -Z; one scene unit is PIXELS screen pixels."""

    def curViewport(self):
        return self

    def modelToGeometryTransform(self):
        return hou.hmath.identityTransform()

    def mapToScreen(self, pos):
        return hou.Vector2(pos[0] * PIXELS, pos[1] * PIXELS)

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / PIXELS, y / PIXELS, 10.0)

    def hudInfo(self, **kwargs):
        self.hud = kwargs.get("values")

    hint = message = None

    def setPromptMessage(self, text, kind=None):
        if kind == hou.promptMessageType.Message:
            self.hint = text
        else:
            self.message = text

    def clearPromptMessage(self):
        self.message = None


class FakeEvent:
    def __init__(self, pos, reason, left=False, middle=False, shift=False, ctrl=False, key="",
                 down=False, wheel=0, repeat=False):
        self._pos, self._reason = pos, reason
        self._left, self._middle, self._shift, self._ctrl = left, middle, shift, ctrl
        self._key, self._down, self._wheel, self._repeat = key, down, wheel, repeat

    def device(self):
        return self

    def ray(self):
        return hou.Vector3(self._pos[0], self._pos[1], 10.0), hou.Vector3(0, 0, -1)

    def reason(self):
        return self._reason

    def mouseX(self):
        return self._pos[0] * PIXELS

    def mouseY(self):
        return self._pos[1] * PIXELS

    def isLeftButton(self):
        return self._left

    def isMiddleButton(self):
        return self._middle

    def isShiftKey(self):
        return self._shift

    def isCtrlKey(self):
        return self._ctrl

    def keyString(self):
        return self._key

    def isKeyDown(self):
        return self._down

    def isAutoRepeat(self):
        return self._repeat

    def mouseWheel(self):
        return self._wheel


class DoubleClickEvent:
    """Houdini's double-click event raises when asked for its ray."""

    def ray(self):
        raise hou.OperationFailed("Invalid UIEvent value")

    device = reason = ray


class StateBase(Base):
    def setUp(self):
        super().setUp()
        self.overlay = FakeOverlay()
        self.viewer = FakeViewer()
        self.state = state.State("test", self.viewer, overlay=self.overlay)
        self.enter()

    def enter(self):
        self.state.onEnter({"node": self.node})

    def give(self, mesh):
        store.save(self.node, mesh, "Setup")

    def mouse(self, pos, reason, **keys):
        self.state.onMouseEvent({"node": self.node, "ui_event": FakeEvent(pos, reason, **keys)})

    def hover(self, pos, **keys):
        self.mouse(pos, hou.uiEventReason.Located, **keys)
        return self.overlay.hover

    def click(self, pos, **keys):
        self.hover(pos, **{k: v for k, v in keys.items() if k in ("shift", "ctrl")})
        button = {} if "middle" in keys else {"left": True}
        self.mouse(pos, hou.uiEventReason.Picked, **button, **keys)

    def drag(self, *path, release=True, **keys):
        button = {} if "middle" in keys else {"left": True}
        mods = {k: v for k, v in keys.items() if k != "middle"}
        self.hover(path[0], **mods)
        self.mouse(path[0], hou.uiEventReason.Start, **button, **keys)
        for pos in path[1:]:
            self.mouse(pos, hou.uiEventReason.Active, **button, **keys)
        if release:
            self.mouse(path[-1], hou.uiEventReason.Changed, **mods)

    def hold(self, key, down=True, repeat=False):
        event = FakeEvent((0, 0), None, key=key, down=down, repeat=repeat)
        return self.state.onKeyTransitEvent({"node": self.node, "ui_event": event})

    def menu(self, item):
        self.state.onMenuAction({"node": self.node, "menu_item": item})

    def wheel(self, amount, **keys):
        event = FakeEvent((0, 0), None, wheel=amount, **keys)
        return self.state.onMouseWheelEvent({"node": self.node, "ui_event": event})

    def undo_count(self):
        return len(hou.undos.undoLabels())

    def stored(self):
        return store.load(self.node)

    def at(self, x, y):
        """Stored points at an XY position."""
        return [p for p, pos in self.stored().points.items()
                if abs(pos[0] - x) < 1e-3 and abs(pos[1] - y) < 1e-3]


class GestureTests(StateBase):
    def test_dots_then_fill(self):
        for pos in ((0, 0), (1, 0), (1, 1), (0, 1)):
            self.click(pos)
        self.assertEqual(len(self.stored().points), 4)
        self.assertEqual(hou.undos.undoLabels()[0], "Place Dot")
        hover = self.hover((0.5, 0.5), shift=True)
        self.assertEqual((hover.action, len(hover.faces)), ("fill", 1))
        self.click((0.5, 0.5), shift=True)
        self.assertEqual(self.counts(), (4, 1))
        self.assertGreater(self.node.geometry().prim(0).normal()[2], 0.9)
        self.click((0.5, 0.5), shift=True)  # already filled
        self.assertEqual(self.counts(), (4, 1))

    def test_click_on_a_face_or_point_changes_nothing(self):
        self.give(grid_mesh(1, 1))
        before = store.revision(self.node)
        for pos in ((0.5, 0.5), (0, 0), (0.5, 0)):
            self.click(pos)
        self.assertEqual(store.revision(self.node), before)

    def test_move_point_edge_face(self):
        self.give(grid_mesh(1, 1))
        self.drag((1, 1), (1.3, 1.2), (1.5, 1.5))
        self.assertEqual(len(self.at(1.5, 1.5)), 1)
        self.drag((0, 0.5), (-0.2, 0.5), (-0.5, 0.5))
        self.assertTrue(self.at(-0.5, 0) and self.at(-0.5, 1))
        self.drag((0.4, 0.4), (0.4, 1), (0.4, 2.4))
        self.assertTrue(self.at(-0.5, 2) and self.at(1, 2) and self.at(1.5, 3.5))

    def test_drag_is_one_undo_back_to_the_start(self):
        self.give(grid_mesh(1, 1))
        steps = len(hou.undos.undoLabels())
        self.drag((1, 1), (1.2, 1.2), (1.4, 1.4), (1.6, 1.6))
        self.assertEqual(len(hou.undos.undoLabels()), steps + 1)
        hou.undos.performUndo()
        self.assertEqual(len(self.at(1, 1)), 1)
        self.hover((5, 5))  # the state notices the undo
        self.assertIn((1.0, 1.0, 0.0), self.state.mesh.points.values())
        hou.undos.performRedo()
        self.assertEqual(len(self.at(1.6, 1.6)), 1)

    def test_weld_on_drop(self):
        mesh = grid_mesh(1, 1)
        mesh.add_point((2, 1, 0))
        self.give(mesh)
        self.drag((2, 1), (1.5, 1), (1.05, 1))
        self.assertEqual(len(self.stored().points), 4)
        self.assertEqual(hou.undos.undoLabels()[0], "Weld Points")

    def two_patches(self, x0, low=0.0, high=1.0):
        """A unit quad and a second one starting at x0."""
        mesh = grid_mesh(1, 1)
        ids = [mesh.add_point(p) for p in ((x0, low, 0), (x0 + 1, low, 0),
                                           (x0 + 1, high, 0), (x0, high, 0))]
        mesh.add_face(ids, (0, 0, 1))
        self.give(mesh)

    def test_moved_edge_snaps_and_welds(self):
        self.two_patches(2)
        steps = len(hou.undos.undoLabels())
        self.drag((1, 0.5), (1.5, 0.5), (1.93, 0.53), release=False)
        self.assertEqual((len(self.at(2, 0)), len(self.at(2, 1))), (2, 2))
        self.assertEqual(len(self.overlay.hover.points), 2)
        self.mouse((1.93, 0.53), hou.uiEventReason.Changed)
        self.assertEqual(self.counts(), (6, 2))
        self.assertEqual(hou.undos.undoLabels()[0], "Weld Points")
        self.assertEqual(len(hou.undos.undoLabels()), steps + 1)
        hou.undos.performUndo()
        self.assertEqual(self.counts(), (8, 2))
        self.assertEqual(len(self.at(1, 0)), 1)

    def test_moved_edge_joins_a_longer_edge(self):
        self.two_patches(3, -0.5, 1.5)
        self.drag((1, 0.5), (2, 0.5), (2.97, 0.5))
        self.assertEqual(self.counts(), (6, 2))
        self.assertTrue(store.is_sound(self.stored()))

    def test_moved_edge_lets_go_when_dragged_on(self):
        self.two_patches(2)
        self.drag((1, 0.5), (1.95, 0.5), (1.6, 0.5))
        self.assertEqual(self.counts(), (8, 2))
        self.assertEqual(hou.undos.undoLabels()[0], "Move")

    def test_moved_face_snaps_and_welds(self):
        self.two_patches(3)
        self.drag((0.5, 0.5), (1.5, 0.5), (2.45, 0.54))
        self.assertEqual(self.counts(), (6, 2))
        self.assertTrue(self.at(2, 0) or self.at(1.95, 0.04))
        self.assertTrue(store.is_sound(self.stored()))

    def test_face_dropped_on_another_face_stays_valid(self):
        self.two_patches(3)
        self.drag((0.5, 0.5), (1.5, 0.5), (3.5, 0.5))
        self.assertTrue(store.is_sound(self.stored()))
        self.assertEqual(len(self.stored().faces), 2)

    def test_edge_collapsed_onto_its_neighbour(self):
        self.give(grid_mesh(3, 1))
        self.drag((1, 0.5), (1.5, 0.5), (1.96, 0.5))
        self.assertEqual(self.counts(), (6, 2))
        self.assertTrue(store.is_sound(self.stored()))

    def test_refused_weld_restores_the_mesh(self):
        self.give(grid_mesh(1, 1))
        self.drag((0, 0), (0.5, 0.5), (1, 1))
        self.assertTrue(self.at(0, 0))
        self.assertEqual(self.counts(), (4, 1))
        self.assertIn("weld", self.viewer.message)

    def test_escape_cancels_a_drag(self):
        self.give(grid_mesh(1, 1))
        steps = len(hou.undos.undoLabels())
        self.drag((1, 1), (1.5, 1.5), release=False)
        event = FakeEvent((1.5, 1.5), None, key="Esc")
        self.assertTrue(self.state.onKeyEvent({"node": self.node, "ui_event": event}))
        self.mouse((1.7, 1.7), hou.uiEventReason.Active, left=True)
        self.mouse((1.7, 1.7), hou.uiEventReason.Changed)
        self.assertTrue(self.at(1, 1))
        self.assertEqual(len(hou.undos.undoLabels()), steps)

    def test_slide_loop(self):
        self.give(grid_mesh(2, 2))
        self.drag((0.5, 1), (0.5, 1.2), (0.5, 1.4), middle=True)
        self.assertTrue(all(self.at(x, 1.4) for x in (0, 1, 2)))
        self.drag((0.5, 1.4), (0.5, 1.0), (0.5, 0.7), middle=True)
        self.assertTrue(all(self.at(x, 0.7) for x in (0, 1, 2)))

    def test_insert_loop(self):
        self.give(grid_mesh(3, 1))
        self.click((1, 0.3), ctrl=True)
        self.assertEqual(self.counts(), (12, 6))
        self.assertTrue(all(self.at(x, 0.3) for x in range(4)))
        self.drag((1, 0.5), (1, 0.6), (1, 0.8), ctrl=True)
        self.assertTrue(all(self.at(x, 0.8) for x in range(4)))

    def test_insert_centred_loop(self):
        self.give(grid_mesh(3, 1))
        self.click((1, 0.2), ctrl=True, middle=True)
        self.assertTrue(all(self.at(x, 0.5) for x in range(4)))

    def test_delete(self):
        mesh = grid_mesh(2, 2)
        mesh.add_point((4, 4, 0))
        self.give(mesh)
        self.click((4, 4), ctrl=True, shift=True)
        self.assertEqual(len(self.stored().points), 9)
        self.click((0.5, 1), ctrl=True, shift=True)
        self.assertEqual(self.counts(), (6, 2))
        self.click((0.5, 1), ctrl=True, shift=True)
        self.assertEqual(self.counts(), (4, 1))

    def test_relax(self):
        mesh = grid_mesh(4, 4)
        mesh.move({12: (2.4, 2.3, 0)})
        self.give(mesh)
        self.node.parm("relax_radius").set(150)
        self.drag((2.2, 2.2), (2.1, 2.2), (2.2, 2.1), (2.1, 2.2), (2.2, 2.2), shift=True)
        moved = self.stored().points[12]
        self.assertLess(qm.length(qm.sub(moved, (2, 2, 0))), 0.35)
        self.assertTrue(all(self.at(x, 0) for x in range(5)))
        self.assertEqual(hou.undos.undoLabels()[0], "Relax")

    def test_relax_brush_size(self):
        event = FakeEvent((0, 0), None, shift=True, wheel=1)
        self.assertTrue(self.state.onMouseWheelEvent({"node": self.node, "ui_event": event}))
        self.assertAlmostEqual(self.node.evalParm("relax_radius"), 66.0, places=3)

    def test_extend_edge(self):
        self.give(grid_mesh(1, 1))
        self.assertTrue(self.hold("b"))
        self.drag((1, 0.5), (1.5, 0.5), (2, 0.5))
        self.hold("b", down=False)
        self.assertEqual(self.counts(), (6, 2))
        self.assertTrue(self.at(2, 0) and self.at(2, 1))
        self.assertFalse(self.state.extend_key)

    def test_houdini_shortcuts_are_left_alone(self):
        for key in ("Tab", "d"):
            event = FakeEvent((0, 0), None, key=key, down=True)
            kwargs = {"node": self.node, "ui_event": event}
            self.assertFalse(self.state.onKeyEvent(kwargs))
            self.assertFalse(self.state.onKeyTransitEvent(kwargs))
            self.assertFalse(self.state.extend_key)

    def test_extend_welds_onto_existing_points(self):
        mesh = grid_mesh(1, 1)
        for pos in ((2, 0, 0), (2, 1, 0)):
            mesh.add_point(pos)
        self.give(mesh)
        self.hold("b")
        self.drag((1, 0.5), (1.5, 0.5), (1.95, 0.5))
        self.assertEqual(len(self.stored().points), 6)
        self.assertEqual(self.counts(), (6, 2))

    def test_extend_snaps_while_dragging(self):
        mesh = grid_mesh(1, 1)
        for pos in ((2, 0, 0), (2, 1, 0)):
            mesh.add_point(pos)
        self.give(mesh)
        self.hold("b")
        self.drag((1, 0.5), (1.5, 0.5), (1.93, 0.55), release=False)
        self.assertEqual((len(self.at(2, 0)), len(self.at(2, 1))), (2, 2))  # snapped, not welded
        self.assertEqual(len(self.overlay.hover.points), 2)
        self.mouse((1.7, 0.5), hou.uiEventReason.Active, left=True)
        self.assertTrue(self.at(1.7, 0) and self.at(1.7, 1))  # and it lets go again
        self.mouse((1.7, 0.5), hou.uiEventReason.Changed)
        self.assertEqual(len(self.stored().points), 8)

    def test_extend_snaps_one_corner(self):
        mesh = grid_mesh(1, 1)
        mesh.add_point((2, 1, 0))
        self.give(mesh)
        self.hold("b")
        self.drag((1, 0.5), (1.5, 0.5), (1.95, 0.5))
        self.assertEqual(self.counts(), (6, 2))
        self.assertTrue(self.at(1.95, 0) and self.at(2, 1))

    def test_extend_onto_another_border_edge_joins_both_ends(self):
        mesh = grid_mesh(1, 1)
        ids = [mesh.add_point(p) for p in ((3, -0.5, 0), (4, -0.5, 0), (4, 1.5, 0), (3, 1.5, 0))]
        mesh.add_face(ids, (0, 0, 1))
        self.give(mesh)
        self.hold("b")
        self.drag((1, 0.5), (2, 0.5), (2.97, 0.5))
        self.assertEqual(self.counts(), (8, 3))
        self.assertEqual(len(self.stored().edges), 10)
        self.assertTrue(store.is_sound(self.stored()))

    def test_short_edge_does_not_collapse_onto_one_point(self):
        mesh = qm.QuadMesh([(0, 0, 0), (1, 0, 0), (1, 0.1, 0), (0, 0.1, 0), (2, 0.04, 0)],
                           [(0, 1, 2, 3)])
        self.give(mesh)
        self.hold("b")
        self.drag((1, 0.05), (1.5, 0.05), (2, 0.05))
        self.assertEqual([len(f) for f in self.stored().faces.values()], [4, 4])

    def test_extend_border_loop(self):
        self.give(grid_mesh(2, 2))
        self.hold("b")
        self.drag((2, 0.5), (2.3, 0.5), (2.5, 0.5), middle=True)
        self.assertEqual(self.counts(), (12, 6))  # one side only
        box = self.node.geometry().boundingBox()
        self.assertAlmostEqual(box.maxvec()[0], 2.5, places=3)
        self.assertAlmostEqual(box.minvec()[0], 0.0, places=3)

    def test_extend_whole_border_with_corners_off(self):
        self.node.parm("corner_angle").set(180)
        self.give(grid_mesh(2, 2))
        self.hold("b")
        self.drag((2, 0.5), (2.3, 0.5), (2.5, 0.5), middle=True)
        self.assertEqual(self.counts(), (17, 12))

    def test_border_loop_never_follows_the_seam(self):
        self.node.parm("symmetry").set(1)
        self.node.parm("corner_angle").set(180)
        self.give(grid_mesh(2, 2))
        self.hold("b")
        self.drag((2, 0.5), (2.3, 0.5), (2.5, 0.5), middle=True)
        self.assertEqual(len(self.stored().faces), 4 + 6)
        self.assertTrue(all(p[0] >= 0 for p in self.stored().points.values()))

    def test_slide_border_side(self):
        self.give(grid_mesh(2, 2))
        self.drag((2, 0.5), (1.8, 0.5), (1.6, 0.5), middle=True)
        self.assertTrue(all(self.at(1.6, y) for y in (0, 1, 2)))
        self.assertTrue(self.at(0, 0) and self.at(1, 2))

    def test_several_loops(self):
        self.give(grid_mesh(3, 1))
        self.hover((1, 0.3), ctrl=True)
        undos = self.undo_count()
        self.assertTrue(self.wheel(1, ctrl=True))
        self.assertTrue(self.wheel(1, ctrl=True))
        self.assertEqual(self.node.evalParm("loop_count"), 3)
        self.assertEqual(self.undo_count(), undos)
        self.assertEqual(self.viewer.hud["draw_loops"], "3")
        self.assertEqual(len(self.overlay.hover.lines), 3)  # updates without a mouse move
        self.click((1, 0.3), ctrl=True)
        self.assertEqual(self.undo_count(), undos + 1)
        self.assertEqual(self.counts(), (20, 12))
        self.assertTrue(all(self.at(x, y) for x in range(4) for y in (0.25, 0.5, 0.75)))
        for _ in range(30):
            self.wheel(-1, ctrl=True)
        self.assertEqual(self.node.evalParm("loop_count"), 1)

    def test_wheel_during_a_loop_drag(self):
        self.give(grid_mesh(1, 1))
        self.drag((1, 0.3), (1, 0.4), ctrl=True, release=False)
        self.wheel(1, ctrl=True)
        self.assertEqual(len(self.overlay.hover.lines), 2)
        self.mouse((1, 0.4), hou.uiEventReason.Changed, ctrl=True)
        self.assertEqual(self.counts(), (8, 3))

    def test_collapse_under_the_cursor(self):
        self.give(grid_mesh(3, 3))
        self.hover((1.5, 1))
        undos = self.undo_count()
        self.menu("collapse")
        self.assertTrue(self.at(1.5, 1))
        self.assertEqual((self.counts(), self.undo_count()), ((15, 9), undos + 1))
        self.give(grid_mesh(3, 3))
        self.hover((1.5, 1.5))
        self.menu("collapse")
        self.assertEqual(self.counts(), (13, 8))
        self.hover((-5, -5))
        self.menu("collapse")
        self.assertEqual(self.counts(), (13, 8))
        self.menu("circle")
        self.assertIn("first", self.viewer.message)

    def test_symmetry_reflects_the_cursor(self):
        self.node.parm("symmetry").set(1)
        for pos in ((-1, 0), (-2, 0), (-2, 1), (-1, 1)):
            self.click(pos)
        self.assertTrue(all(p[0] > 0 for p in self.stored().points.values()))
        hover = self.hover((-1.5, 0.5), shift=True)
        self.assertTrue(all(p[0] < 0 for p in hover.points))  # preview under the mouse
        self.click((-1.5, 0.5), shift=True)
        self.assertEqual(self.counts(), (8, 2))

    def test_symmetry_locks_the_seam(self):
        self.node.parm("symmetry").set(1)
        self.click((0.005, 0))
        self.assertEqual([p[0] for p in self.stored().points.values()], [0.0])

    def test_edges_dragged_past_the_plane_stop_on_it(self):
        self.node.parm("symmetry").set(1)
        self.give(grid_mesh(1, 1, x0=0.5))
        self.drag((1, 0), (0.7, 0), (0.2, 0))
        self.assertTrue(all(p[0] >= 0 for p in self.stored().points.values()))

    def test_input_mesh_loads_only_into_an_empty_node(self):
        self.node.setInput(1, self.geo.createNode("box"))
        self.enter()
        self.assertEqual(len(self.state.mesh.faces), 6)
        self.give(grid_mesh(1, 1))
        self.enter()
        self.assertEqual(len(self.state.mesh.faces), 1)

    def test_nothing_happens_off_the_reference(self):
        self.click((50, 50))
        self.assertFalse(self.stored().points)

    def test_orbiting_keeps_everything_visible(self):
        self.give(grid_mesh(1, 1))
        self.assertTrue(self.hover((0, 0)).points)
        self.state.onInterrupt({"node": self.node})
        self.assertTrue(self.overlay.visible)
        self.assertIsNotNone(self.overlay.reference)
        self.assertFalse(self.overlay.hover.points)
        self.state.onDrawInterrupt({"node": self.node, "draw_handle": "handle"})
        self.assertEqual(self.overlay.drawn, "handle")
        self.state.onExit({"node": self.node})
        self.assertFalse(self.overlay.visible)

    def test_reference_display_toggle(self):
        self.hover((0, 0))
        self.assertIsNotNone(self.overlay.reference)
        self.node.parm("show_reference").set(0)
        self.hover((0, 0))
        self.assertIsNone(self.overlay.reference)


class HudTests(StateBase):
    """Loads the control list into Houdini's own panel widget, without a window."""

    def test_panel_shows_the_controls_of_each_mode(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from unittest import mock
        from PySide6 import QtGui, QtWidgets
        # hython has no hou.ui or hou.qt; the panel only needs them for sizes, colors and icons.
        ui = mock.MagicMock()
        ui.scaledSize.side_effect = ui.globalScaleFactor.side_effect = lambda size=1: size
        ui.colorFromName.side_effect = lambda *args: hou.Color(1, 1, 1)
        qt = mock.MagicMock()
        qt.Icon.side_effect = lambda *args: QtGui.QIcon()
        for name, stub in (("ui", ui), ("qt", qt)):
            patcher = mock.patch.object(hou, name, stub, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        from hutil.qt.data import panels
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        panel = panels.ToolInfoPanel()
        panel.addRows(state.HUD)  # what setTemplate does after the title
        for item, mode in (("mode_cut", "cut"), ("mode_contour", "contour"),
                           ("mode_draw", "draw")):
            self.state.onMenuAction({"node": self.node, "menu_item": item})
            panel.updateRows(self.viewer.hud)
            page = panel._rowbyid["mode_page"]
            self.assertEqual(page._ids[page._current], mode)
            for name in state.MODES:
                self.assertEqual(panel._rowbyid[name]._visible, name == mode)
        del panel, app


class ReloadTests(Base):
    """hython has no hou.ui or viewer state templates, so Houdini's side is stubbed."""

    def stub(self, target, name, value):
        from unittest import mock
        patcher = mock.patch.object(target, name, value, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def test_registered_factory_uses_the_reloaded_class(self):
        from unittest import mock
        for name in ("ViewerStateTemplate", "PluginHotkeyDefinitions", "ViewerStateMenu"):
            self.stub(hou, name, mock.MagicMock())
        self.stub(state.su, "defineHotkey", mock.MagicMock())
        template = state.create_template("test", "Test", "icon")
        factory = template.bindFactory.call_args[0][0]
        self.stub(state, "State", lambda state_name, scene_viewer: ("new", state_name, scene_viewer))
        self.assertEqual(factory(state_name="a", scene_viewer="b"), ("new", "a", "b"))

    def test_dev_reload_registers_again(self):
        from unittest import mock
        import viewerstate.utils as su
        registered = {ax_quad_draw.STATE_NAME}
        ui = self.stub(hou, "ui", mock.MagicMock())
        ui.isRegisteredViewerState.side_effect = registered.__contains__
        ui.unregisterViewerState.side_effect = registered.remove
        self.stub(hou, "isUIAvailable", lambda: True)
        register = self.stub(su, "register_pystate_embedded", mock.MagicMock())
        ax_quad_draw.dev_reload()
        self.assertFalse(registered)
        register.assert_called_once_with(self.node.type())


class CutTests(StateBase):
    def setUp(self):
        super().setUp()
        self.menu("mode_cut")

    def escape(self):
        event = FakeEvent((0, 0), None, key="Esc")
        return self.state.onKeyEvent({"node": self.node, "ui_event": event})

    def test_modes(self):
        self.assertEqual(self.viewer.hud["mode"], "Multi-Cut")
        self.click((3, 3))  # places no dot in this mode
        self.assertFalse(self.stored().points)
        self.assertFalse(self.hold("b"))
        self.menu("mode_draw")
        self.assertEqual(self.viewer.hud["mode_page"], {"current": "draw"})
        self.click((3, 3))
        self.assertEqual(len(self.stored().points), 1)
        self.menu("mode_cut")
        self.enter()
        self.assertEqual(self.state.mode, "draw")

    def test_cut_is_written_once_when_applied(self):
        self.give(grid_mesh(3, 1))
        before, steps = store.revision(self.node), self.undo_count()
        self.click((0, 0.3))
        self.click((3, 0.6))
        self.assertEqual(store.revision(self.node), before)
        self.menu("cut_apply")
        self.assertEqual(self.counts(), (12, 6))
        self.assertTrue(self.at(1, 0.4) and self.at(2, 0.5))
        self.assertEqual(self.undo_count(), steps + 1)
        self.assertEqual(hou.undos.undoLabels()[0], "Multi-Cut")
        hou.undos.performUndo()
        self.assertEqual(self.counts(), (8, 3))
        self.assertTrue(all(p.normal()[2] > 0.9 for p in self.node.geometry().prims()))

    def test_middle_click_applies(self):
        self.give(grid_mesh(1, 1))
        self.click((0, 0.5))
        self.click((1, 0.5))
        self.click((0.5, 0.5), middle=True)
        self.assertEqual(self.counts(), (6, 2))
        # The same button held for a few events must not do anything more.
        self.click((0, 0.25))
        self.click((1, 0.25))
        self.drag((0.5, 0.5), (0.5, 0.6), (0.5, 0.7), middle=True)
        self.assertEqual(self.counts(), (8, 3))
        self.hover((0, 0))
        self.click((0, 0))
        self.assertEqual(len(self.state.cut.anchors), 1)

    def test_drag_slides_the_cut_point(self):
        self.give(grid_mesh(1, 1))
        self.drag((0, 0.3), (0, 0.5), (0, 0.8))
        self.drag((1, 0.3), (1, 0.6), (1, 0.8))
        self.menu("cut_apply")
        self.assertTrue(self.at(0, 0.8) and self.at(1, 0.8))

    def test_shift_snaps(self):
        self.give(grid_mesh(1, 1))
        self.click((0, 0.45), shift=True)
        self.click((1, 0.7), shift=True)
        self.menu("cut_apply")
        self.assertTrue(self.at(0, 0.5) and self.at(1, 0.75))
        self.node.parm("cut_snap").set(10)
        self.click((0, 0.22), shift=True)
        self.click((1, 0.18), shift=True)
        self.menu("cut_apply")
        # The first cut left edges 0.5 and 0.75 long; steps are a share of each edge.
        self.assertTrue(self.at(0, 0.2) and self.at(1, 0.15))

    def test_backspace_and_escape(self):
        self.give(grid_mesh(1, 1))
        for pos in ((0, 0.5), (1, 0.2)):
            self.click(pos)
        self.menu("cut_remove_last")
        self.click((1, 0.5))
        self.menu("cut_apply")
        self.assertTrue(self.at(1, 0.5) and not self.at(1, 0.2))
        self.click((0, 0.25))
        self.click((1, 0.25))
        self.assertTrue(self.escape())
        self.menu("cut_apply")
        self.assertEqual(self.counts(), (6, 2))
        self.assertFalse(self.escape())  # nothing pending: Houdini gets the key

    def test_corner_inside_a_face(self):
        self.give(grid_mesh(1, 1))
        for pos in ((0.5, 0), (0.5, 0.5), (1, 0.5)):
            self.click(pos)
        self.menu("cut_apply")
        self.assertEqual(self.counts(), (7, 2))
        self.assertTrue(self.at(0.5, 0.5))

    def test_clicking_the_first_point_closes_and_applies(self):
        self.give(grid_mesh(2, 2))
        for pos in ((1, 0.5), (1.5, 1), (1, 1.5), (0.5, 1), (1, 0.5)):
            self.click(pos)
        self.assertEqual(self.counts(), (13, 8))
        self.assertFalse(self.state.cut.anchors)

    def test_unreachable_point_is_ignored(self):
        mesh = grid_mesh(3, 1)
        mesh.delete_face(1)
        self.give(mesh)
        self.click((0, 0.5))
        self.assertTrue(self.hover((3, 0.5)).warn)
        self.click((3, 0.5))
        self.assertEqual(len(self.state.cut.anchors), 1)
        self.assertIn("connect", self.viewer.message)

    def test_slice(self):
        self.give(grid_mesh(3, 1))
        self.drag((-1, 0.4), (1, 0.4), (4, 0.4))
        self.assertEqual(self.counts(), (12, 6))
        self.assertTrue(all(self.at(x, 0.4) for x in range(4)))

    def test_slice_stops_where_the_line_ends(self):
        self.give(grid_mesh(3, 1))
        self.drag((-1, 0.4), (0.5, 0.4), (1.5, 0.4))
        self.assertEqual(self.counts(), (10, 4))

    def test_slice_may_start_and_end_off_the_reference(self):
        self.give(grid_mesh(3, 1))
        self.drag((-15, 0.4), (0, 0.4), (15, 0.4))
        self.assertEqual(self.counts(), (12, 6))

    def test_slice_skips_faces_turned_away(self):
        mesh = grid_mesh(1, 1)
        ids = [mesh.add_point(p) for p in ((3, 0, 0), (3, 1, 0), (4, 1, 0), (4, 0, 0))]
        mesh.add_face(ids)
        self.give(mesh)
        self.drag((-1, 0.4), (1, 0.4), (5, 0.4))
        self.assertEqual(self.counts(), (10, 3))

    def test_edge_loops(self):
        self.give(grid_mesh(3, 1))
        self.click((1, 0.3), ctrl=True)
        self.assertTrue(all(self.at(x, 0.3) for x in range(4)))
        self.click((1, 0.72), ctrl=True, middle=True)
        self.assertTrue(all(self.at(x, 0.65) for x in range(4)))
        self.give(grid_mesh(3, 1))
        self.click((1, 0.7), ctrl=True, shift=True)  # snaps here, deletes only in Quad Draw
        self.assertTrue(all(self.at(x, 0.75) for x in range(4)))

    def test_several_loops(self):
        self.give(grid_mesh(3, 1))
        self.hover((1, 0.3), ctrl=True)
        self.wheel(1, ctrl=True)
        self.click((1, 0.3), ctrl=True)
        self.assertEqual(self.counts(), (16, 9))
        self.click((0, 0.5))
        self.wheel(1, ctrl=True)
        self.assertEqual(len(self.state.cut.anchors), 1)  # the pending cut stays

    def test_loop_waits_for_the_pending_cut(self):
        self.give(grid_mesh(1, 1))
        self.click((0, 0.5))
        self.click((1, 0.3), ctrl=True)
        self.assertEqual(self.counts(), (4, 1))
        self.assertEqual(len(self.state.cut.anchors), 1)

    def test_pending_cut_survives_leaving_the_viewport(self):
        self.give(grid_mesh(1, 1))
        self.click((0, 0.5))
        self.state.onInterrupt({"node": self.node})
        self.assertEqual(len(self.overlay.hover.points), 1)  # still shown while orbiting
        self.state.onResume({"node": self.node})
        self.click((1, 0.5))
        self.menu("cut_apply")
        self.assertEqual(self.counts(), (6, 2))

    def test_switching_to_quad_draw_applies(self):
        self.give(grid_mesh(1, 1))
        self.click((0, 0.5))
        self.click((1, 0.5))
        self.menu("mode_draw")
        self.assertEqual(self.counts(), (6, 2))

    def test_undo_or_exit_discards_the_pending_cut(self):
        self.give(grid_mesh(1, 1))
        self.give(grid_mesh(2, 1))
        self.click((0, 0.5))
        hou.undos.performUndo()
        self.hover((0, 0))
        self.assertFalse(self.state.cut.anchors)
        self.click((0, 0.5))
        self.click((1, 0.5))
        self.state.onExit({"node": self.node})
        self.assertEqual(self.counts(), (4, 1))

    def test_refused_cut_stays_pending(self):
        self.give(grid_mesh(1, 1))
        self.click((0.5, 0.2))
        self.click((0.5, 0.8))
        self.menu("cut_apply")
        self.assertEqual(self.counts(), (4, 1))
        self.assertEqual(len(self.state.cut.anchors), 2)
        self.assertIn("split", self.viewer.message)

    def test_symmetry(self):
        self.node.parm("symmetry").set(1)
        self.give(grid_mesh(2, 1))
        self.click((-2, 0.5))
        hover = self.hover((-1, 0.5))
        self.assertTrue(all(p[0] < 0 for p in hover.points))  # preview under the mouse
        self.click((0, 0.5))
        self.menu("cut_apply")
        self.assertEqual(len(self.stored().faces), 4)
        self.assertEqual(self.counts(), (15, 8))
        self.drag((-3, 0.25), (-1, 0.25), (1, 0.25))  # slice from the mirrored side
        self.assertEqual(len(self.stored().faces), 6)
        self.assertEqual(self.counts(), (20, 12))

    def test_new_points_land_on_a_curved_reference(self):
        ball = self.geo.createNode("sphere")
        ball.parm("type").set("polymesh")
        ball.parm("rows").set(100)
        ball.parm("cols").set(100)
        self.node.setInput(0, ball)
        ref = project.Reference(ball.geometry())
        flat = [(-0.4, -0.4, 1), (0.4, -0.4, 1), (0.4, 0.4, 1), (-0.4, 0.4, 1)]
        self.give(qm.QuadMesh(ref.project(flat), [(0, 1, 2, 3)]))
        self.drag((-0.8, 0.05), (0, 0.05), (0.8, 0.05))
        self.assertEqual(self.counts(), (6, 2))
        for pos in self.stored().points.values():
            self.assertAlmostEqual(qm.length(pos), 1.0, delta=0.005)

    def test_older_node_without_the_snap_parm(self):
        self.assertEqual(project.parm_value(self.node, "not_there", 25), 25)
        self.assertEqual(self.node.evalParm("cut_snap"), 25)


class SelectTests(StateBase):
    def setUp(self):
        super().setUp()
        self.select = self.state.select

    def double(self, pos, **keys):
        """A double-click as Houdini sends it, with the release coming last."""
        self.click(pos, **keys)
        self.mouse(pos, hou.uiEventReason.Start, left=True, **keys)
        self.state.onMouseDoubleClickEvent(
            {"node": self.node, "ui_event": DoubleClickEvent()})
        self.mouse(pos, hou.uiEventReason.Changed, **keys)
        self.hover(pos, **keys)

    def picked(self):
        return len(self.select.points), len(self.select.edges), len(self.select.faces)

    def test_click_shift_ctrl_and_clear(self):
        self.give(grid_mesh(3, 3))
        self.click((1, 1))
        self.assertEqual(self.picked(), (1, 0, 0))
        self.click((1.5, 1))
        self.assertEqual(self.picked(), (0, 1, 0))
        self.click((1.5, 1.5), shift=True)
        self.assertEqual(self.picked(), (0, 1, 1))
        self.assertEqual([len(k) for k in self.overlay.selection], [0, 1, 1])
        self.click((1.5, 1), shift=True)
        self.assertEqual(self.picked(), (0, 0, 1))
        self.click((-5, -5))
        self.assertEqual(self.picked(), (0, 0, 0))
        self.assertEqual(self.counts(), (16, 9))

    def test_double_click_selects_the_loop(self):
        self.give(grid_mesh(3, 3))
        self.double((1.5, 1))
        self.assertEqual(self.picked(), (0, 3, 0))
        self.double((3, 1.5), shift=True)  # border: this side only
        self.assertEqual(self.picked(), (0, 6, 0))

    def test_double_click_goes_around_a_square_hole(self):
        mesh = grid_mesh(4, 4)
        mesh.delete_face(5)
        self.give(mesh)
        self.double((1.5, 1))
        self.assertEqual(self.picked(), (0, 4, 0))

    def test_toggle(self):
        self.give(grid_mesh(3, 3))
        self.click((1.5, 1.5), shift=True)
        self.assertEqual(self.picked(), (0, 0, 1))
        self.click((1.5, 1.5), shift=True)
        self.assertEqual(self.picked(), (0, 0, 0))
        self.double((1.5, 1), shift=True)
        self.assertEqual(self.picked(), (0, 3, 0))

    def test_hold_a_selects_between_edges(self):
        self.give(grid_mesh(5, 3))
        self.click((0.5, 0.5))
        self.assertTrue(self.hold("a"))
        self.click((0.5, 1))
        self.assertEqual(self.picked(), (0, 1, 0))  # starts a new selection
        self.assertEqual(len(self.hover((2.5, 1)).lines), 3)
        self.click((2.5, 1))
        self.assertEqual(self.picked(), (0, 3, 0))
        self.click((3, 1.5))  # goes on from the last edge
        self.assertEqual(self.picked(), (0, 4, 0))
        self.hold("a", down=False)
        self.click((1, 2.5), shift=True)  # without A: a separate section starts here
        self.hold("a")
        self.click((4, 2.5), shift=True)  # a row of parallel edges
        self.assertEqual(self.picked(), (0, 8, 0))
        self.hold("a", down=False)
        self.click((2, 2.5), shift=True)
        self.hold("a")
        self.click((3, 2.5), ctrl=True)
        self.assertEqual(self.picked(), (0, 6, 0))

    def test_partial_loop_from_an_edge_clicked_before_a(self):
        self.give(grid_mesh(5, 3))
        self.drag((0.5, 1), (0.5, 1))
        self.hold("a")
        self.assertEqual(len(self.hover((2.5, 1)).lines), 3)
        self.drag((2.5, 1), (2.5, 1))
        self.assertEqual(self.picked(), (0, 3, 0))
        self.hold("a", down=False)  # letting go of A between clicks changes nothing
        self.hold("a")
        self.click((4.5, 1))
        self.assertEqual(self.picked(), (0, 5, 0))
        self.hold("a", down=False)
        self.click((0.5, 2))
        self.hold("a")
        self.click((2.5, 1), middle=True)  # a full loop replaces the selection
        self.assertEqual(self.picked(), (0, 5, 0))
        self.hold("a", down=False)
        self.click((1.5, 1.5))  # a face does not connect to an edge
        self.hold("a")
        self.click((2.5, 2))
        self.assertEqual(self.picked(), (0, 1, 0))

    def test_partial_face_loop(self):
        self.give(grid_mesh(5, 3))
        self.click((0.5, 0.5))
        self.hold("a")
        self.assertEqual(len(self.hover((2.5, 0.5)).faces), 3)
        self.drag((2.5, 0.5), (2.5, 0.5))
        self.assertEqual(self.picked(), (0, 0, 3))
        self.click((2.5, 1))  # on an edge: takes a face, the section is made of faces
        self.assertEqual(self.picked()[1], 0)
        self.hold("a", down=False)
        self.click((0.5, 0.5))
        self.hold("a")
        self.click((2.5, 0.5))
        self.click((2.5, 2.5))
        self.assertEqual(self.picked(), (0, 0, 5))
        self.hold("a", down=False)
        self.click((2.5, 0.5), shift=True)
        self.hold("a")
        self.click((2.5, 2.5), ctrl=True)
        self.assertEqual(self.picked(), (0, 0, 2))

    def test_full_face_loop(self):
        self.give(grid_mesh(5, 3))
        self.hold("a")
        self.click((1.5, 0.5), middle=True)
        self.assertEqual(self.picked(), (0, 0, 1))
        self.assertEqual(len(self.hover((2.5, 0.5)).faces), 2)
        self.click((2.5, 0.5), middle=True)
        self.assertEqual(self.picked(), (0, 0, 5))
        self.click((2.5, 1.5), middle=True)  # a second row needs its own two faces
        self.assertEqual(self.picked(), (0, 0, 6))
        self.click((2.5, 2.5), middle=True)
        self.assertEqual(self.picked(), (0, 0, 7))
        self.hold("a", down=False)
        self.click((1.5, 0.5))  # first face clicked without A
        self.hold("a")
        self.click((1.5, 1.5), middle=True)
        self.assertEqual(self.picked(), (0, 0, 3))

    def test_double_click_selects_a_face_loop(self):
        self.give(grid_mesh(5, 3))
        self.double((1.7, 1.5))
        self.assertEqual(self.picked(), (0, 0, 5))
        self.double((1.5, 1.7), shift=True)
        self.assertEqual(self.picked(), (0, 0, 7))

    def test_key_repeat_does_not_release_a(self):
        self.give(grid_mesh(5, 3))
        self.hold("a")
        self.hold("a", down=False, repeat=True)
        self.assertTrue(self.state.loop_key)
        self.state.onInterrupt({"node": self.node})
        self.assertFalse(self.state.loop_key)
        self.hold("a", repeat=True)
        self.assertTrue(self.state.loop_key)

    def test_hold_a_middle_button_takes_the_full_loop_or_row(self):
        self.give(grid_mesh(5, 3))
        self.hold("a")
        self.click((2.5, 1), middle=True)
        self.assertEqual(self.picked(), (0, 5, 0))
        self.hold("a", down=False)
        self.hold("a")
        self.click((1, 1.5))
        self.click((2, 1.5), middle=True)
        self.assertEqual(self.picked(), (0, 6, 0))

    def test_middle_click_clears(self):
        self.give(grid_mesh(3, 3))
        self.click((1.5, 1.5))
        self.click((1.5, 1.5), middle=True, shift=True)
        self.assertEqual(self.picked(), (0, 0, 1))
        self.click((1.5, 1.5), middle=True)
        self.assertEqual(self.picked(), (0, 0, 0))

    def test_double_middle_click_selects_the_row(self):
        self.give(grid_mesh(5, 3))
        self.click((0.5, 0.5))
        self.click((2, 1.5), middle=True)
        self.click((2, 1.5), middle=True)
        self.assertEqual(self.picked(), (0, 6, 0))
        for _ in range(2):  # as separate press and release events
            self.drag((2, 2.5), middle=True, shift=True)
        self.assertEqual(self.picked(), (0, 12, 0))
        self.click((2, 1.5), middle=True)
        self.select.last_middle = (self.select.last_middle[0] - 1, *self.select.last_middle[1:])
        self.click((2, 1.5), middle=True)  # too slow for a double-click
        self.assertEqual(self.picked(), (0, 0, 0))

    def test_hints(self):
        self.give(grid_mesh(3, 3))
        self.assertEqual(self.viewer.hint, state.HINTS["draw"])
        self.assertIn("place dots", self.viewer.message)
        self.click((1.5, 1.5))
        self.assertEqual(self.viewer.message, "Middle-click to clear selection.")
        self.menu("straighten")  # a message replaces the prompt until the next click
        self.hover((1, 1))
        self.assertIn("closed loop", self.viewer.message)
        self.click((1.5, 1.5))
        self.assertEqual(self.viewer.message, "Middle-click to clear selection.")
        self.menu("mode_cut")
        self.assertEqual(self.viewer.hint, state.HINTS["cut"])
        self.click((0, 0.5))
        self.assertIn("apply the cut", self.viewer.message)
        self.menu("mode_draw")
        self.assertEqual(self.viewer.hint, state.HINTS["draw"])
        self.assertIn("place dots", self.viewer.message)
        self.viewer.hint = self.viewer.message = None
        self.state.onInterrupt({"node": self.node})
        self.state.onResume({"node": self.node})
        self.assertEqual(self.viewer.hint, state.HINTS["draw"])
        self.assertIn("place dots", self.viewer.message)
        self.state.onExit({"node": self.node})
        self.assertIsNone(self.viewer.message)

    def test_hold_a_press_and_release(self):
        self.give(grid_mesh(5, 3))
        self.hold("a")
        self.drag((0.5, 1), (0.6, 1))  # a sloppy click is not a box
        self.drag((2.5, 1), (2.6, 1))
        self.assertEqual(self.picked(), (0, 3, 0))

    def test_hold_keys_belong_to_their_mode(self):
        self.menu("mode_cut")
        self.assertFalse(self.hold("a"))
        self.assertFalse(self.hold("b"))
        self.menu("mode_draw")
        self.assertTrue(self.hold("a"))
        self.assertTrue(self.hold("b"))

    def test_double_click_does_nothing_while_cutting(self):
        self.menu("mode_cut")
        self.assertFalse(self.state.onMouseDoubleClickEvent(
            {"node": self.node, "ui_event": DoubleClickEvent()}))

    def test_box(self):
        self.give(grid_mesh(3, 3))
        self.drag((-0.5, -0.5), (1, 1), (2.2, 1.2), release=False)
        self.assertEqual(len(self.overlay.hover.lines[0][0]), 4)
        self.mouse((2.2, 1.2), hou.uiEventReason.Changed)
        self.assertEqual(self.picked(), (0, 0, 2))
        self.drag((3.5, 1.2), (0.5, 0.8))  # any direction; no whole face
        self.assertEqual(self.picked(), (0, 2, 0))
        self.drag((3.5, 0.8), (2.8, 1.2))
        self.assertEqual(self.picked(), (1, 0, 0))
        self.click((-5, -5))
        self.assertEqual((self.picked(), self.counts()), ((0, 0, 0), (16, 9)))

    def test_click_on_empty_space_clears_before_it_places(self):
        self.give(grid_mesh(1, 1))
        undos = self.undo_count()
        for clicker in (self.click, lambda pos: self.drag(pos, pos)):
            self.click((0.5, 0.5))
            clicker((3, 3))
            self.assertEqual((self.picked(), self.undo_count()), ((0, 0, 0), undos))
        self.drag((3, 3), (3, 3))
        self.assertEqual((len(self.stored().points), self.undo_count()), (5, undos + 1))
        self.assertEqual(hou.undos.undoLabels()[0], "Place Dot")

    def test_dragging_an_element_keeps_the_selection(self):
        self.give(grid_mesh(2, 1))
        self.click((1.5, 0.5))
        self.drag((0, 0), (-0.2, -0.2), (-0.5, -0.5))
        self.assertTrue(self.at(-0.5, -0.5))
        self.assertEqual(self.picked(), (0, 0, 1))

    def test_starting_a_stroke_clears_the_selection(self):
        self.give(grid_mesh(1, 1))
        self.click((0.5, 0.5))
        self.drag((3, 0), (3, 0.5), (3, 1), ctrl=True)
        self.assertEqual(self.picked(), (0, 0, 0))

    def test_box_skips_hidden_points(self):
        mesh = grid_mesh(1, 1)
        ids = [mesh.add_point(p) for p in ((2, 0, -3), (3, 0, -3), (3, 1, -3), (2, 1, -3))]
        mesh.add_face(ids)
        self.give(mesh)
        self.drag((-0.5, -0.5), (4, 4))
        self.assertEqual(self.select.faces, {0})

    def test_escape(self):
        self.give(grid_mesh(1, 1))
        self.click((0.5, 0.5))
        event = {"node": self.node, "ui_event": FakeEvent((0, 0), None, key="Esc")}
        self.assertTrue(self.state.onKeyEvent(event))
        self.assertEqual(self.picked(), (0, 0, 0))
        self.assertFalse(self.state.onKeyEvent(event))

    def test_collapse(self):
        self.give(grid_mesh(3, 3))
        undos = self.undo_count()
        self.click((1.5, 1.5))
        self.menu("collapse")
        self.assertEqual((self.counts(), self.undo_count()), ((13, 8), undos + 1))
        self.assertEqual(self.picked(), (1, 0, 0))
        self.give(grid_mesh(3, 2))
        self.hover((9, 9))
        for x in range(4):  # a row of parallel edges
            self.click((x, 0.5), shift=True)
        self.menu("collapse")
        self.assertEqual(self.counts(), (8, 3))

    def test_refused_collapse_keeps_everything(self):
        self.give(grid_mesh(1, 1))
        undos = self.undo_count()
        self.click((0, 0))
        self.click((1, 1), shift=True)
        self.menu("collapse")
        self.assertIn("Can't collapse", self.viewer.message)
        self.assertEqual((self.counts(), self.undo_count()), ((4, 1), undos))
        self.assertEqual(self.picked(), (2, 0, 0))

    def test_collapse_stays_on_the_mirror_plane(self):
        self.node.parm("symmetry").set(1)
        self.give(grid_mesh(3, 3))
        self.click((-0.5, 1))  # on the mirrored half
        self.assertEqual(self.picked(), (0, 1, 0))
        self.assertEqual(len(self.overlay.selection[1]), 2)
        self.menu("collapse")
        self.assertTrue(self.at(0, 1))
        self.assertFalse(self.at(0.5, 1))

    def test_circle(self):
        self.give(grid_mesh(4, 4))
        for pos in ((1.5, 1.5), (2.5, 1.5), (1.5, 2.5), (2.5, 2.5)):
            self.click(pos, shift=True)
        self.assertEqual(self.picked(), (0, 0, 4))
        self.menu("circle")
        self.assertEqual(self.picked(), (0, 0, 4))
        mesh = self.stored()
        ring = [qm.length(qm.sub(pos, (2, 2, 0))) for pos in mesh.points.values()]
        self.assertEqual(sum(abs(r - (1 + 2 ** 0.5) / 2) < 1e-3 for r in ring), 8)
        self.assertTrue(self.at(2, 2))
        self.assertEqual(hou.undos.undoLabels()[0], "Make Circle")

    def test_half_circle_with_symmetry(self):
        self.node.parm("symmetry").set(1)
        self.give(grid_mesh(3, 4))
        for pos in ((0.5, 1.5), (0.5, 2.5)):
            self.click(pos, shift=True)
        self.assertEqual(self.picked(), (0, 0, 2))
        self.menu("circle")
        ring = [qm.length(qm.sub(pos, (0, 2, 0))) for pos in self.stored().points.values()]
        self.assertEqual(sum(abs(r - (1 + 2 ** 0.5) / 2) < 1e-3 for r in ring), 5)
        self.assertEqual(sum(pos[0] == 0 for pos in self.stored().points.values()), 5)

    def test_space_and_straighten(self):
        mesh = grid_mesh(4, 1)
        mesh.move({1: (0.3, 0, 0), 2: (2, 0.4, 0)})
        self.give(mesh)
        self.double((2.9, 0.05))
        self.assertEqual(self.picked(), (0, 4, 0))
        self.menu("straighten")
        self.assertTrue(all(abs(self.stored().points[p][1]) < 1e-5 for p in range(5)))
        self.assertEqual(self.picked(), (0, 4, 0))
        self.menu("space")
        self.assertTrue(all(self.at(x, 0) for x in range(5)))
        self.assertEqual(hou.undos.undoLabels()[:2], ("Space Evenly", "Straighten"))

    def test_closed_loop_is_not_straightened(self):
        self.give(grid_mesh(1, 1))
        for pos in ((0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5)):
            self.click(pos, shift=True)
        self.menu("straighten")
        self.assertIn("closed", self.viewer.message)
        self.assertEqual(len(self.at(0, 0)), 1)

    def test_delete(self):
        mesh = grid_mesh(3, 1)
        mesh.add_point((5, 5, 0))
        self.give(mesh)
        self.click((0.5, 0.5))
        self.click((2, 0.5), shift=True)
        self.click((5, 5), shift=True)
        self.menu("delete")
        self.assertEqual(self.counts(), (4, 1))
        self.assertEqual(self.picked(), (0, 0, 0))
        self.click((1, 0.5))
        self.menu("delete")
        self.assertIn("Skipped", self.viewer.message)
        self.assertEqual(self.counts(), (4, 1))

    def test_undo_and_leaving_the_mode_clear_the_selection(self):
        self.give(grid_mesh(3, 3))
        self.click((1.5, 1.5))
        self.menu("collapse")
        hou.undos.performUndo()
        self.hover((9, 9))
        self.assertEqual((self.picked(), self.counts()), ((0, 0, 0), (16, 9)))
        self.click((1.5, 1.5))
        self.menu("mode_cut")
        self.assertEqual(self.picked(), (0, 0, 0))

    def test_selection_survives_orbiting(self):
        self.give(grid_mesh(1, 1))
        self.click((0.5, 0.5))
        self.state.onInterrupt({"node": self.node})
        self.state.onResume({"node": self.node})
        self.assertEqual(len(self.overlay.selection[2]), 1)

    def test_nothing_selected(self):
        self.menu("circle")
        self.assertIn("first", self.viewer.message)


class ContourTests(StateBase):
    """The reference is a tube of radius 1 along Y, seen from the side."""

    def setUp(self):
        super().setUp()
        self.node.setInput(0, self.tube("tube", 0.0))
        self.menu("mode_contour")

    def tube(self, name, x):
        tube = self.geo.createNode("tube", name)
        tube.parm("type").set("poly")
        tube.parmTuple("rad").set((1, 1))
        tube.parm("height").set(8)
        tube.parm("rows").set(33)
        tube.parm("cols").set(48)
        tube.parm("tx").set(x)
        return tube

    def stroke(self, y, x0=-2.0, x1=2.0):
        self.drag((x0, y), (x1, y))

    def counts_stored(self):
        mesh = self.stored()
        return len(mesh.points), len(mesh.faces)

    def assertOnTube(self):
        for x, y, z in self.stored().points.values():
            self.assertAlmostEqual((x * x + z * z) ** 0.5, 1.0, delta=0.01)

    def key(self, name):
        event = FakeEvent((0, 0), None, key=name)
        return self.state.onKeyEvent({"node": self.node, "ui_event": event})

    def test_first_ring_waits_and_second_bridges(self):
        self.stroke(0.0)
        self.assertEqual(self.counts_stored(), (0, 0))
        self.assertEqual(len(self.overlay.selection[0]), 12)
        before = self.undo_count()
        self.stroke(1.0)
        self.assertEqual(self.counts_stored(), (24, 12))
        self.assertEqual(self.undo_count(), before + 1)
        self.assertOnTube()
        mesh = self.stored()
        for fid in mesh.faces:
            x, _, z = mesh.face_center(fid)
            nx, _, nz = mesh.face_normal(fid)
            self.assertGreater(x * nx + z * nz, 0)
        hou.undos.performUndo()
        self.assertEqual(self.counts_stored(), (0, 0))

    def test_next_ring_copies_the_border(self):
        self.stroke(0.0)
        self.stroke(1.0)
        self.node.parm("contour_segments").set(7)
        self.stroke(2.0)
        self.assertEqual(self.counts_stored(), (36, 24))
        self.assertFalse(self.wheel(1))  # locked to the border, so it zooms
        self.assertEqual(self.counts_stored(), (36, 24))

    def test_count_and_rotation(self):
        self.stroke(0.0)
        self.assertTrue(self.wheel(-1))
        self.assertEqual(len(self.overlay.selection[0]), 11)
        self.stroke(1.0)
        self.assertTrue(self.wheel(-1))
        self.assertEqual(self.counts_stored(), (20, 10))
        before = sorted(self.stored().points.values())
        self.assertTrue(self.wheel(1, shift=True))
        self.assertEqual(self.counts_stored(), (20, 10))
        self.assertNotEqual(sorted(self.stored().points.values()), before)
        self.assertOnTube()

    def test_escape_gives_the_wheel_back_to_zoom(self):
        self.assertFalse(self.wheel(1))
        self.stroke(0.0)
        self.stroke(1.0)
        self.assertFalse(self.wheel(1, ctrl=True))
        self.assertTrue(self.key("Esc"))
        self.assertFalse(self.wheel(1))

    def test_escape_discards_the_waiting_ring(self):
        self.stroke(0.0)
        self.assertTrue(self.key("Esc"))
        self.assertEqual(self.overlay.selection[0], [])
        self.stroke(1.0)
        self.assertEqual(self.counts_stored(), (0, 0))

    def quad_on_tube(self):
        """A quad drawn in Quad Draw mode, in front of the tube."""
        self.menu("mode_draw")
        ref = project.Reference(self.node.input(0).geometry())
        flat = [(-0.4, -1.4, 1), (0.4, -1.4, 1), (0.4, -0.8, 1), (-0.4, -0.8, 1)]
        self.give(qm.QuadMesh(ref.project(flat), [(0, 1, 2, 3)]))
        self.menu("mode_contour")

    def test_first_ring_leaves_drawn_quads_alone(self):
        self.quad_on_tube()
        self.stroke(0.0)
        self.assertEqual(self.counts_stored(), (4, 1))
        self.stroke(1.0)
        self.assertEqual(self.counts_stored(), (28, 13))
        self.stroke(2.0)  # chains to the rings made here
        self.assertEqual(self.counts_stored(), (40, 25))

    def test_picked_border_is_bridged(self):
        self.quad_on_tube()
        self.click((0.0, -0.8))
        self.assertIsNotNone(self.state.contour.picked)
        self.assertTrue(self.overlay.selection[1])
        self.stroke(0.0)
        self.assertEqual(self.counts_stored(), (8, 5))
        self.assertIsNone(self.state.contour.picked)

    def test_escape_drops_the_picked_border(self):
        self.quad_on_tube()
        self.click((0.0, -0.8))
        self.assertTrue(self.key("Esc"))
        self.assertEqual(self.overlay.selection[1], [])
        self.stroke(0.0)
        self.assertEqual(self.counts_stored(), (4, 1))

    def test_symmetry_makes_open_strips(self):
        self.node.parm("symmetry").set(1)
        self.stroke(0.0)
        self.stroke(0.5)
        self.assertEqual(self.counts_stored(), (26, 12))
        xs = [p[0] for p in self.stored().points.values()]
        self.assertAlmostEqual(min(xs), 0.0, places=4)
        self.stroke(1.0, 2.0, -2.0)
        self.assertEqual(self.counts_stored(), (39, 24))

    def test_separate_limbs_do_not_join(self):
        merge = self.geo.createNode("merge")
        merge.setInput(0, self.tube("left", -3.0))
        merge.setInput(1, self.tube("right", 3.0))
        self.node.setInput(0, merge)
        self.stroke(0.0, -5.0, -1.0)
        self.stroke(0.5, 1.0, 5.0)
        self.assertEqual(self.counts_stored(), (0, 0))
        self.stroke(1.0, 1.0, 5.0)
        self.assertEqual(self.counts_stored(), (24, 12))


class StrokeTests(StateBase):
    """The reference is the XY plane of Base."""

    def setUp(self):
        super().setUp()

    def line(self, a, b):
        self.drag(*[(a[0] + (b[0] - a[0]) * i / 20.0, a[1] + (b[1] - a[1]) * i / 20.0)
                    for i in range(21)], ctrl=True)

    def circle(self, radius):
        self.drag(*[(radius * cos(2 * pi * i / 40), radius * sin(2 * pi * i / 40))
                    for i in range(41)], ctrl=True)

    def counts_stored(self):
        mesh = self.stored()
        return len(mesh.points), len(mesh.faces)

    def test_grows_from_a_border_and_rows_adjust(self):
        self.give(grid_mesh(2, 2))
        before = self.undo_count()
        self.line((3.0, 0.0), (3.0, 2.0))
        self.assertEqual(self.counts_stored(), (12, 6))
        self.assertEqual(self.undo_count(), before + 1)
        self.assertTrue(all(self.stored().face_normal(f)[2] > 0.9 for f in self.stored().faces))
        self.assertTrue(self.wheel(1, ctrl=True))
        self.assertEqual(self.counts_stored(), (15, 8))

    def test_ctrl_drag_on_an_edge_still_inserts_a_loop(self):
        self.give(grid_mesh(2, 2))
        self.drag((0.5, 0.0), (0.6, 0.0), ctrl=True)
        self.assertEqual(self.counts_stored(), (12, 6))
        self.assertIsNone(self.state.stroke.latest)

    def test_escape_ends_row_adjustment(self):
        self.give(grid_mesh(2, 2))
        self.line((3.0, 0.0), (3.0, 2.0))
        event = FakeEvent((0, 0), None, key="Esc")
        self.assertTrue(self.state.onKeyEvent({"node": self.node, "ui_event": event}))
        self.assertIsNone(self.state.stroke.latest)

    def test_two_lines_make_a_patch(self):
        self.line((0.0, 0.0), (3.0, 0.0))
        self.assertEqual(self.counts_stored(), (0, 0))
        self.line((3.0, 1.2), (0.0, 1.2))
        self.assertEqual(self.counts_stored(), (18, 10))
        self.assertTrue(all(self.stored().face_normal(f)[2] > 0.9 for f in self.stored().faces))

    def test_preview_before_the_first_step_can_be_drawn(self):
        self.hover((0.0, 0.0), ctrl=True)
        for reason in (hou.uiEventReason.Start, hou.uiEventReason.Active):
            self.mouse((0.0, 0.0), reason, left=True, ctrl=True)
            state.Overlay._shapes(polygons=self.overlay.hover.lines)

    def test_two_rings_make_a_band(self):
        self.circle(1.0)
        self.assertEqual(self.counts_stored(), (0, 0))
        self.circle(2.0)
        self.assertEqual(self.counts_stored(), (30, 20))
