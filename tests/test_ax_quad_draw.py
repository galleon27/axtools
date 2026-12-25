"""Topology tests for AX Quad Draw. Plain Python, no Houdini needed.

    python -m unittest tests.test_ax_quad_draw
"""
import importlib.util
import math
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "ax_quad_draw_mesh", os.path.join(ROOT, "python3.13libs", "ax_quad_draw", "mesh.py"))
mesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mesh)
QuadMesh = mesh.QuadMesh
UP = (0.0, 0.0, 1.0)


def grid(cols, rows):
    """cols x rows quads in XY, counter-clockwise from +Z. Point id = row * (cols + 1) + col."""
    pts = [(float(x), float(y), 0.0) for y in range(rows + 1) for x in range(cols + 1)]
    w = cols + 1
    faces = [(y * w + x, y * w + x + 1, (y + 1) * w + x + 1, (y + 1) * w + x)
             for y in range(rows) for x in range(cols)]
    return QuadMesh(pts, faces)


def tube(sides, rows):
    pts = [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides), float(r))
           for r in range(rows + 1) for i in range(sides)]
    faces = [(r * sides + i, r * sides + (i + 1) % sides,
              (r + 1) * sides + (i + 1) % sides, (r + 1) * sides + i)
             for r in range(rows) for i in range(sides)]
    return QuadMesh(pts, faces)


class Base(unittest.TestCase):
    def assertSound(self, m):
        self.assertTrue(m._valid(m.faces))
        self.assertTrue(all(p in m.points for f in m.faces.values() for p in f))


class Faces(Base):
    def test_winding_follows_normal_then_neighbour(self):
        m = QuadMesh([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0)])
        first = m.add_face((3, 2, 1, 0), UP)
        self.assertGreater(m.face_normal(first)[2], 0)
        for order in ((1, 4, 5, 2), (2, 5, 4, 1)):
            n = m.copy()
            fid = n.add_face(order, (0, 0, -1))  # neighbour wins over the normal
            self.assertGreater(n.face_normal(fid)[2], 0)

    def test_third_face_on_an_edge_is_refused(self):
        m = grid(2, 1)
        a, b = m.add_point((1, 0, 1)), m.add_point((1, 1, 1))
        before = dict(m.faces)
        self.assertIsNone(m.add_face((1, 4, b, a)))
        self.assertEqual(m.faces, before)

    def test_delete_face_drops_only_its_own_points(self):
        m = grid(2, 1)
        m.delete_face(1)
        self.assertEqual(set(m.points), {0, 1, 3, 4})

    def test_delete_point_only_for_loose_dots(self):
        m = grid(1, 1)
        dot = m.add_point((5, 5, 0))
        self.assertFalse(m.delete_point(0))
        self.assertTrue(m.delete_point(dot))

    def test_compact_renumbers(self):
        m = grid(2, 1)
        m.delete_face(0)
        pts, faces = m.compact()
        self.assertEqual(len(pts), 4)
        self.assertEqual(sorted(faces[0]), [0, 1, 2, 3])


class Weld(Base):
    def test_adjacent_points_make_a_triangle(self):
        m = grid(1, 1)
        self.assertTrue(m.weld(0, 1))
        self.assertEqual([len(f) for f in m.faces.values()], [3])
        self.assertNotIn(0, m.points)

    def test_joining_two_patches(self):
        m = grid(1, 1)
        ids = [m.add_point(p) for p in ((1.1, 0, 0), (2, 0, 0), (2, 1, 0), (1.1, 1, 0))]
        m.add_face(ids, UP)
        self.assertTrue(m.weld(ids[0], 1))
        self.assertTrue(m.weld(ids[3], 3))
        self.assertEqual(len(m.edges[(1, 3)]), 2)
        self.assertSound(m)

    def test_diagonal_of_a_quad_is_refused(self):
        m = grid(1, 1)
        before = dict(m.faces)
        self.assertFalse(m.weld(0, 3))
        self.assertEqual(m.faces, before)
        self.assertIn(0, m.points)

    def test_loose_dots(self):
        m = QuadMesh([(0, 0, 0), (1, 0, 0)])
        self.assertTrue(m.weld(0, 1))
        self.assertEqual(list(m.points), [1])


class Loops(Base):
    def test_open_ring_and_insert(self):
        m = grid(3, 1)
        ring, faces, closed = m.edge_ring((1, 5))
        self.assertEqual((len(ring), len(faces), closed), (4, 3, False))
        new = m.insert_loop((1, 5), 0.25)
        self.assertEqual(len(new), 4)
        self.assertTrue(all(abs(m.points[p][1] - 0.25) < 1e-9 for p in new))
        self.assertEqual(len(m.faces), 6)
        self.assertTrue(all(m.face_normal(f)[2] > 0.99 for f in m.faces))
        self.assertSound(m)

    def test_direction_of_t(self):
        m = grid(3, 1)
        new = m.insert_loop((5, 1), 0.25)
        self.assertTrue(all(abs(m.points[p][1] - 0.75) < 1e-9 for p in new))

    def test_closed_ring(self):
        m = tube(6, 1)
        ring, faces, closed = m.edge_ring((0, 6))
        self.assertEqual((len(ring), len(faces), closed), (6, 6, True))
        self.assertEqual(len(m.insert_loop((0, 6), 0.5)), 6)
        self.assertEqual((len(m.faces), len(m.points)), (12, 18))
        self.assertSound(m)

    def test_insert_stops_at_non_quad_without_a_crack(self):
        m = grid(2, 1)
        tip = m.add_point((3, 0.5, 0))
        m.add_face((2, tip, 5), UP)
        self.assertEqual(len(m.insert_loop((0, 3), 0.5)), 3)
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [4, 4, 4, 4, 4])
        borders = sum(m.is_border_edge(e) for e in m.edges)
        self.assertEqual(borders, 2 * 2 + 2 + 2)
        self.assertSound(m)

    def test_edge_loop_interior_and_border(self):
        m = grid(3, 2)
        loop, closed = m.edge_loop((5, 6))
        self.assertEqual(loop, [(4, 5), (5, 6), (6, 7)])
        self.assertFalse(closed)
        self.assertEqual(len(m.edge_loop((6, 5))[0]), 3)
        loop, closed = m.border_loop((0, 1))
        self.assertEqual((len(loop), closed), (10, True))
        self.assertEqual(m.border_loop((5, 6)), ([], False))

    def test_insert_then_dissolve_restores_counts(self):
        for m, edge, size in ((grid(3, 1), (1, 5), (3, 8)), (tube(6, 2), (0, 6), (12, 18))):
            new = m.insert_loop(edge, 0.5)
            self.assertTrue(m.dissolve_loop((new[0], new[1])))
            self.assertEqual((len(m.faces), len(m.points)), size)
            self.assertTrue(all(len(f) == 4 for f in m.faces.values()))
            self.assertSound(m)

    def test_dissolve_refuses_border(self):
        self.assertFalse(grid(2, 1).dissolve_loop((0, 1)))

    def test_slide(self):
        m = grid(2, 2)
        rails = m.slide_rails((3, 4))
        self.assertEqual({p for p, _, _ in rails}, {3, 4, 5})
        up = m.slide(rails, 0.5)
        self.assertTrue(all(abs(p[1] - 1.5) < 1e-9 for p in up.values()))
        down = m.slide(rails, -0.5)
        self.assertTrue(all(abs(p[1] - 0.5) < 1e-9 for p in down.values()))


class Extend(Base):
    def test_single_edge(self):
        m = grid(1, 1)
        grown = m.extend_edges([(1, 3)], (1, 0, 0))
        self.assertEqual(m.points[grown[1]], (2, 0, 0))
        self.assertTrue(all(m.face_normal(f)[2] > 0.99 for f in m.faces))
        self.assertSound(m)

    def test_closed_border(self):
        m = tube(6, 1)
        loop, closed = m.border_loop((6, 7))
        self.assertTrue(closed)
        self.assertEqual(len(m.extend_edges(loop, (0, 0, 1))), 6)
        self.assertEqual(len(m.faces), 12)
        self.assertSound(m)

    def test_interior_edge_is_refused(self):
        self.assertIsNone(grid(2, 1).extend_edges([(1, 4)]))


class RelaxAndFill(Base):
    def test_relax_moves_interior_only(self):
        m = grid(2, 2)
        m.move({4: (1.4, 1.2, 0)})
        out = m.relax({p: 1.0 for p in m.points}, 1.0)
        self.assertEqual(set(out), {4})
        self.assertAlmostEqual(mesh.length(mesh.sub(out[4], (1, 1, 0))), 0)
        self.assertEqual(m.points[4], (1.4, 1.2, 0))

    def test_fill_from_four_dots(self):
        m = QuadMesh([(0, 0, 0), (1, 1, 0), (1, 0, 0), (0, 1, 0), (4, 4, 0)])
        quad = m.find_fill_quad((0.5, 0.4, 0), UP, list(m.points))
        self.assertEqual(set(quad), {0, 1, 2, 3})
        self.assertGreater(m.face_normal(m.add_face(quad, UP))[2], 0.99)
        self.assertIsNone(m.find_fill_quad((0.5, 0.4, 0), UP, list(m.points)))

    def test_fill_next_to_a_face(self):
        m = grid(1, 1)
        a, b = m.add_point((2, 0, 0)), m.add_point((2, 1, 0))
        quad = m.find_fill_quad((1.5, 0.5, 0), UP, list(m.points))
        self.assertEqual(set(quad), {1, 3, a, b})
        m.add_face(quad, UP)
        self.assertSound(m)

    def test_fill_picks_the_cell_under_the_cursor(self):
        m = QuadMesh([(x, y, 0) for y in range(3) for x in range(3)])
        for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
            quad = m.find_fill_quad((x + 0.4, y + 0.6, 0), UP, list(m.points))
            c = y * 3 + x
            self.assertEqual(set(quad), {c, c + 1, c + 3, c + 4})

    def test_fill_hole_in_grid(self):
        m = grid(3, 3)
        hole = set(m.faces[4])
        m.delete_face(4)
        self.assertEqual(set(m.find_fill_quad((1.5, 1.5, 0), UP, list(m.points))), hole)

    def test_no_fill_outside_the_dots(self):
        m = QuadMesh([(0, 0, 0), (1, 1, 0), (1, 0, 0), (0, 1, 0)])
        self.assertIsNone(m.find_fill_quad((3, 0.5, 0), UP, list(m.points)))


DOWN = (0.0, 0.0, -1.0)


def area(m):
    """Signed area seen from +Z, so flipped or lost faces show up."""
    total = 0.0
    for f in m.faces.values():
        for a, b in mesh.face_edges(f):
            total += mesh.cross(m.points[a], m.points[b])[2] / 2
    return total


class Cut(Base):
    def assertCut(self, m, chains, faces, points):
        before = area(m)
        self.assertIsNotNone(m.apply_cut(chains))
        self.assertEqual((len(m.faces), len(m.points)), (faces, points))
        self.assertAlmostEqual(area(m), before)
        self.assertSound(m)

    def assertRefused(self, m, chains):
        before = dict(m.points), dict(m.faces)
        self.assertIsNone(m.apply_cut(chains))
        self.assertEqual((m.points, m.faces), before)

    def cut(self, m, *anchors):
        chain = [anchors[0]]
        for a, b in zip(anchors, anchors[1:]):
            step = m.trace_cut(a, b, DOWN)
            self.assertIsNotNone(step)
            chain += step[1:]
        return [chain]

    def test_across_one_quad(self):
        left, right = ("edge", (0, 2), 0.25), ("edge", (3, 1), 0.25)
        for ends, faces, points in (((left, right), 2, 6), ((("point", 0), ("point", 3)), 2, 4),
                                    ((("point", 0), right), 2, 5)):
            m = grid(1, 1)
            self.assertCut(m, self.cut(m, *ends), faces, points)

    def test_edge_parameter_follows_edge_direction(self):
        m = grid(1, 1)
        new = m.apply_cut(self.cut(m, ("edge", (0, 2), 0.25), ("edge", (3, 1), 0.25)))
        self.assertEqual([m.points[p][1] for p in new], [0.25, 0.75])

    def test_straight_across_several_faces(self):
        m = grid(4, 1)
        chains = self.cut(m, ("edge", (0, 5), 0.2), ("edge", (4, 9), 0.6))
        self.assertEqual(len(chains[0]), 5)
        self.assertCut(m, chains, 8, 15)
        self.assertTrue(any(mesh.length(mesh.sub(p, (2, 0.4, 0))) < 1e-9
                            for p in m.points.values()))

    def test_diagonal_through_points(self):
        m = grid(3, 3)
        chains = self.cut(m, ("point", 0), ("point", 15))
        self.assertEqual(chains, [[("point", p) for p in (0, 5, 10, 15)]])
        self.assertCut(m, chains, 12, 16)

    def test_no_path_across_a_gap(self):
        m = grid(3, 1)
        m.delete_face(1)
        self.assertIsNone(m.trace_cut(("edge", (0, 4), 0.5), ("edge", (3, 7), 0.5), DOWN))

    def test_corner_inside_a_face(self):
        m = grid(1, 1)
        chains = self.cut(m, ("edge", (0, 1), 0.5), ("face", 0, (0.5, 0.5, 0)),
                          ("edge", (1, 3), 0.5))
        self.assertCut(m, chains, 2, 7)

    def test_corner_after_crossing_faces(self):
        m = grid(3, 1)
        chains = self.cut(m, ("edge", (0, 4), 0.5), ("face", 2, (2.5, 0.5, 0)),
                          ("edge", (2, 3), 0.5))
        self.assertCut(m, chains, 6, 13)

    def test_loose_ends_are_trimmed(self):
        m = grid(2, 1)
        chains = self.cut(m, ("edge", (0, 3), 0.5), ("face", 1, (1.5, 0.5, 0)))
        self.assertCut(m, chains, 3, 8)
        self.assertRefused(grid(1, 1), [[("edge", (0, 2), 0.5), ("face", 0, (0.5, 0.5, 0))]])
        self.assertRefused(grid(1, 1), [[("face", 0, (0.2, 0.2, 0)), ("face", 0, (0.5, 0.5, 0))]])

    def test_closed_cut(self):
        m = grid(2, 2)
        first = ("edge", (1, 4), 0.5)
        chains = self.cut(m, first, ("edge", (4, 5), 0.5), ("edge", (4, 7), 0.5),
                          ("edge", (3, 4), 0.5), first)
        self.assertCut(m, chains, 8, 13)

    def test_neighbours_gain_points(self):
        m = grid(1, 2)
        self.assertCut(m, self.cut(m, ("edge", (0, 1), 0.5), ("edge", (2, 3), 0.5)), 3, 8)
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [4, 4, 5])

    def test_along_an_edge_is_refused(self):
        self.assertRefused(grid(1, 1), [[("point", 0), ("point", 1)]])
        self.assertRefused(grid(1, 1), [[("edge", (0, 1), 0.2), ("edge", (0, 1), 0.8)]])

    def test_self_crossing_cut_is_refused(self):
        self.assertRefused(grid(1, 1), [[("point", 0), ("point", 3)], [("point", 1), ("point", 2)]])

    def test_slice(self):
        everywhere = dict(inside=lambda p: True, visible=lambda f: True)
        m = grid(3, 1)
        self.assertCut(m, m.slice_cuts((0, 0.4, 0), (0, 1, 0), **everywhere), 6, 12)
        m = grid(3, 1)
        m.delete_face(1)  # two separate patches
        self.assertCut(m, m.slice_cuts((0, 0.4, 0), (0, 1, 0), **everywhere), 4, 12)
        m = grid(3, 1)
        chains = m.slice_cuts((0, 0.4, 0), (0, 1, 0), lambda p: p[0] < 2.5, lambda f: True)
        self.assertCut(m, chains, 5, 11)

    def test_slice_skips_faces_turned_away(self):
        m = tube(8, 1)
        chains = m.slice_cuts((0, 0, 0.5), (0, 0, 1), lambda p: True,
                              lambda f: m.face_normal(f)[0] > 0.1)
        self.assertIsNotNone(m.apply_cut(chains))
        self.assertEqual(len(m.faces), 12)
        self.assertSound(m)


class Corners(Base):
    def border(self, m, edge, corner=60.0, **keys):
        edges, closed = m.border_loop(edge, corner, **keys)
        return {mesh.edge_key(*e) for e in edges}, closed

    def test_each_side_of_a_grid_stops_at_its_corners(self):
        m = grid(3, 2)
        for edge, count in (((0, 1), 3), ((8, 9), 3), ((0, 4), 2), ((3, 7), 2)):
            edges, closed = self.border(m, edge)
            self.assertEqual((len(edges), closed), (count, False))
        self.assertEqual(self.border(m, (2, 1))[0], {(0, 1), (1, 2), (2, 3)})

    def test_180_follows_the_whole_outline(self):
        self.assertEqual(self.border(grid(3, 2), (0, 1), 180.0)[1], True)

    def test_l_shape_stops_at_the_inner_corner(self):
        m = grid(2, 2)
        m.delete_face(3)
        self.assertEqual(self.border(m, (4, 5))[0], {(4, 5)})
        self.assertEqual(self.border(m, (0, 1))[0], {(0, 1), (1, 2)})

    def test_round_hole_and_sleeve_go_all_the_way_around(self):
        for sides in (6, 8, 16):
            pts = [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides), 0)
                   for r in (1, 2) for i in range(sides)]
            hole = QuadMesh(pts, [(i, sides + i, sides + (i + 1) % sides, (i + 1) % sides)
                                  for i in range(sides)])
            edges, closed = self.border(hole, (0, 1))
            self.assertEqual((len(edges), closed), (sides, True))
        for sides in (4, 6, 12):  # turns along the surface normal are not corners
            edges, closed = self.border(tube(sides, 1), (0, 1))
            self.assertEqual((len(edges), closed), (sides, True))

    def test_strip_bent_over_a_surface(self):
        pts = [(x, y, z) for x, z in ((0, 0), (1, 0), (1.2, -1), (1.2, -2)) for y in (0, 1)]
        m = QuadMesh(pts, [(0, 2, 3, 1), (2, 4, 5, 3), (4, 6, 7, 5)])
        self.assertEqual(len(self.border(m, (0, 2))[0]), 3)
        self.assertEqual(len(self.border(m, (0, 1))[0]), 1)

    def test_skip_keeps_off_the_seam(self):
        edges, _ = self.border(grid(3, 2), (0, 1), 180.0, skip=lambda e: set(e) <= {0, 4, 8})
        self.assertEqual(len(edges), 8)

    def test_slide_rails_stop_too(self):
        self.assertEqual({p for p, _, _ in grid(3, 2).slide_rails((0, 1), 60.0)}, {0, 1, 2, 3})


class LoopSelection(Base):
    """Expected results were compared with hou.Geometry.edgeLoop on the same meshes."""

    def loop(self, m, edge):
        edges, closed = m.edge_loop(edge, None)
        return {mesh.edge_key(*e) for e in edges}, closed

    def test_border_stops_at_points_with_one_face(self):
        self.assertEqual(self.loop(grid(3, 3), (1, 2)), ({(0, 1), (1, 2), (2, 3)}, False))
        m = grid(4, 4)
        m.delete_face(0)
        self.assertEqual(self.loop(m, (1, 2)), ({(1, 2), (2, 3), (3, 4)}, False))

    def test_square_hole_is_one_loop(self):
        m = grid(4, 4)
        m.delete_face(5)
        self.assertEqual(self.loop(m, (6, 7)), ({(6, 7), (7, 12), (11, 12), (6, 11)}, True))

    def test_span(self):
        m = grid(5, 2)
        self.assertEqual(m.edge_span((6, 7), (9, 10)), [(6, 7), (7, 8), (8, 9), (9, 10)])
        self.assertEqual(sorted(m.edge_span((4, 10), (1, 7))),
                         [(1, 7), (2, 8), (3, 9), (4, 10)])
        m = grid(3, 3)
        self.assertEqual(sorted(m.edge_span((5, 6), (10, 14))), [(5, 6), (6, 10), (10, 14)])
        self.assertEqual(sorted(m.edge_span((0, 1), (7, 11))),
                         [(0, 1), (1, 2), (2, 3), (3, 7), (7, 11)])
        self.assertEqual(m.edge_span((5, 6), (5, 6)), [(5, 6)])

    def test_span_takes_the_short_way_around(self):
        m = tube(8, 2)
        self.assertEqual(sorted(m.edge_span((8, 9), (14, 15))), [(8, 9), (8, 15), (14, 15)])
        self.assertEqual(sorted(m.edge_span((0, 8), (6, 14))), [(0, 8), (6, 14), (7, 15)])

    def test_span_between_separate_pieces(self):
        m = grid(1, 1)
        ids = [m.add_point(p) for p in ((5, 0, 0), (6, 0, 0), (6, 1, 0), (5, 1, 0))]
        m.add_face(ids)
        self.assertIsNone(m.edge_span((0, 1), (4, 5)))

    def test_face_span(self):
        m = grid(5, 3)
        self.assertEqual(sorted(m.face_span(1, 3)), [1, 2, 3])
        self.assertEqual(sorted(m.face_span(11, 1)), [1, 6, 11])
        self.assertEqual(m.face_span(2, 2), [2])
        path = m.face_span(0, 12)
        self.assertEqual((path[0], path[-1], len(path)), (0, 12, 5))
        self.assertEqual(sorted(m.full_face_span(6, 7)), [5, 6, 7, 8, 9])
        self.assertEqual(sorted(m.full_face_span(6, 11)), [1, 6, 11])
        self.assertIsNone(m.full_face_span(0, 6))

    def test_face_span_around_a_tube(self):
        m = tube(8, 2)
        self.assertEqual(sorted(m.face_span(0, 6)), [0, 6, 7])
        self.assertEqual(sorted(m.full_face_span(0, 1)), list(range(8)))
        self.assertEqual(sorted(m.full_face_span(0, 8)), [0, 8])

    def test_face_span_between_separate_pieces(self):
        m = grid(1, 1)
        other = m.add_face([m.add_point(p) for p in ((5, 0, 0), (6, 0, 0), (6, 1, 0), (5, 1, 0))])
        self.assertIsNone(m.face_span(0, other))

    def test_face_row(self):
        m = grid(5, 3)
        self.assertEqual(sorted(m.face_row(6, (1.8, 1.5, 0))), [5, 6, 7, 8, 9])
        self.assertEqual(sorted(m.face_row(6, (1.5, 1.8, 0))), [1, 6, 11])

    def test_full_span(self):
        m = grid(5, 2)
        self.assertEqual(len(m.full_span((1, 7), (2, 8))), 6)  # the row
        self.assertEqual(len(m.full_span((6, 7), (7, 8))), 5)  # the loop
        self.assertEqual(sorted(m.full_span((1, 7), (1, 7))), [(1, 7), (7, 13)])


class ManyLoops(Base):
    LOOPS = [0.25, 0.5, 0.75]

    def test_strip(self):
        for edge in ((1, 5), (5, 1)):
            m = grid(3, 1)
            new = m.insert_loop(edge, [0.1, 0.4, 0.7])
            self.assertEqual((len(new), len(m.faces), len(m.points)), (12, 12, 20))
            self.assertTrue(all(len(f) == 4 for f in m.faces.values()))
            self.assertEqual(len({round(m.points[p][1], 6) for p in new[:4]}), 1)
            self.assertTrue(all(m.face_normal(f)[2] > 0.99 for f in m.faces))
            self.assertSound(m)

    def test_closed_ring(self):
        m = tube(6, 1)
        self.assertEqual(len(m.insert_loop((0, 6), self.LOOPS)), 18)
        self.assertEqual(len(m.faces), 24)
        self.assertSound(m)

    def test_ring_ending_at_a_triangle_leaves_no_crack(self):
        m = grid(1, 1)
        tip = m.add_point((2, 0.5, 0))
        m.add_face((1, tip, 3))
        m.insert_loop((0, 2), self.LOOPS)
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [4, 4, 4, 4, 6])
        borders = [e for e in m.edges if m.is_border_edge(e)]
        self.assertEqual(len(borders), 4 + 2 + 2)
        self.assertSound(m)


class SelectionEdits(Base):
    def collapse(self, m, edges=(), faces=()):
        return m.collapse(m.linked_groups(edges, faces))

    def test_collapse_edge_and_face(self):
        m = grid(3, 3)
        kept = self.collapse(m, edges=[(5, 6)])
        self.assertEqual(m.points[kept[0]], (1.5, 1.0, 0.0))
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [3, 3] + [4] * 7)
        self.assertSound(m)
        m = grid(3, 3)
        kept = self.collapse(m, faces=[4])
        self.assertEqual(m.points[kept[0]], (1.5, 1.5, 0.0))
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [3] * 4 + [4] * 4)
        self.assertEqual(len(m.points), 13)
        self.assertSound(m)

    def test_collapse_a_row_of_edges(self):
        m = grid(3, 2)
        kept = self.collapse(m, edges=m.edge_ring((1, 5))[0])
        self.assertEqual((len(kept), len(m.faces), len(m.points)), (4, 3, 8))
        self.assertTrue(all(len(f) == 4 for f in m.faces.values()))
        self.assertSound(m)

    def test_collapse_a_patch(self):
        m = grid(4, 4)
        self.assertEqual(len(self.collapse(m, faces=[5, 6, 9, 10])), 1)
        self.assertEqual((len(m.points), len(m.faces)), (17, 12))
        self.assertSound(m)

    def test_refused_collapse_changes_nothing(self):
        # Joining opposite corners of a quad would leave a face that visits a point twice.
        m = grid(1, 1)
        points, faces = dict(m.points), dict(m.faces)
        self.assertIsNone(m.collapse([{0, 3}]))
        self.assertEqual((m.points, m.faces), (points, faces))

    def test_edge_paths(self):
        paths = QuadMesh.edge_paths([(3, 1), (1, 2), (5, 6), (6, 7), (7, 5)])
        self.assertEqual(sorted((len(p), c) for p, c in paths), [(3, False), (3, True)])
        paths = QuadMesh.edge_paths([(0, 1), (1, 2), (1, 3)])
        self.assertEqual([(len(p), c) for p, c in paths], [(2, False)] * 3)

    def test_face_outline(self):
        m = grid(4, 4)
        (path, closed), = m.edge_paths(m.face_outline([5, 6, 9, 10]))
        self.assertEqual((len(path), closed), (8, True))

    def test_space(self):
        m = QuadMesh([(0, 0, 0), (0.2, 0, 0), (2, 0, 0), (2, 2, 0)])
        out = m.space([0, 1, 2, 3])
        self.assertEqual(set(out), {1, 2})
        for p, goal in ((1, (4 / 3, 0, 0)), (2, (2, 2 / 3, 0))):
            self.assertAlmostEqual(mesh.length(mesh.sub(out[p], goal)), 0)
        square = QuadMesh([(0, 0, 0), (0.9, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
        m = square.copy()
        m.move(m.space([0, 1, 2, 3, 4], closed=True))
        self.assertAlmostEqual(m.points[1][0], 0.8)

    def test_straighten(self):
        m = QuadMesh([(0, 0, 0), (3, 4, 0), (6, 0, 0), (10, 0, 0)])
        out = m.straighten([0, 1, 2, 3])
        for p, x in ((1, 10 * 5 / 14), (2, 10 * 10 / 14)):
            self.assertAlmostEqual(mesh.length(mesh.sub(out[p], (x, 0, 0))), 0)

    def test_circle(self):
        m = grid(4, 4)
        (path, _), = m.edge_paths(m.face_outline([5, 6, 9, 10]))
        for order in (path, path[::-1]):
            out = m.circle(order)
            radii = [mesh.length(mesh.sub(p, (2, 2, 0))) for p in out.values()]
            self.assertAlmostEqual(max(radii), min(radii))
            self.assertAlmostEqual(radii[0], (4 + 4 * math.sqrt(2)) / 8)
            for p, pos in out.items():  # nothing turned away from where it was
                self.assertLess(mesh.length(mesh.sub(pos, m.points[p])), 0.3)

    def test_half_circle_on_the_mirror_plane(self):
        m = grid(2, 2)
        out = m.circle([0, 1, 2, 5, 8, 7, 6], lambda p: (-p[0], p[1], p[2]))
        self.assertAlmostEqual(out[0][0], 0)
        self.assertAlmostEqual(out[6][0], 0)
        radii = [mesh.length(mesh.sub(p, (0, 1, 0))) for p in out.values()]
        self.assertAlmostEqual(max(radii), min(radii))

    def test_dissolve_edges(self):
        m = grid(3, 1)
        self.assertTrue(m.dissolve_edges([(1, 5)]))
        self.assertEqual(sorted(len(f) for f in m.faces.values()), [4, 4])
        self.assertSound(m)
        for order in ([(4, 1), (4, 3), (4, 5), (4, 7)], [(4, 1), (7, 4), (4, 5), (3, 4)]):
            m = grid(2, 2)  # every edge around the middle point
            self.assertTrue(m.dissolve_edges(order))
            self.assertEqual(len(m.faces), 1)
            self.assertNotIn(4, m.points)
            self.assertSound(m)
        self.assertFalse(grid(2, 1).dissolve_edges([(0, 1)]))


class Contours(Base):
    SQUARE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]

    def test_resample(self):
        closed = mesh.resample(self.SQUARE, True, 8)
        self.assertEqual(len(closed), 8)
        self.assertEqual(closed[1], (0.5, 0.0, 0.0))
        self.assertEqual(mesh.resample(self.SQUARE, True, 4, 0.5)[0], (0.5, 0.0, 0.0))
        self.assertEqual(mesh.resample([(0, 0, 0), (3, 0, 0)], False, 3),
                         [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)])

    def test_match_rings_undoes_offset_and_direction(self):
        other = [(x, y, 5) for x, y, _ in (self.SQUARE[i] for i in (2, 1, 0, 3))]
        order, score = mesh.match_rings(self.SQUARE, other, True)
        self.assertEqual([other[i][:2] for i in order], [p[:2] for p in self.SQUARE])
        self.assertAlmostEqual(score, 0.0)

    def test_clip_closed_line(self):
        diamond = [(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)]
        (piece, closed), = mesh.clip_line(diamond, True, 0, 0.0)
        self.assertFalse(closed)
        self.assertEqual(piece, [(0, -1, 0), (1, 0, 0), (0, 1, 0)])
        self.assertEqual(mesh.clip_line(diamond, True, 0, -2.0), [(diamond, True)])

    def test_bridge_and_refusal(self):
        m = QuadMesh([(x, y, z) for z in (0, 1) for x, y, _ in self.SQUARE])
        self.assertTrue(m.bridge([0, 1, 2, 3], [4, 5, 6, 7], True, (0, -1, 0)))
        self.assertEqual(len(m.faces), 4)
        self.assertSound(m)
        before = dict(m.faces)
        self.assertFalse(m.bridge([0, 1, 2, 3], [4, 5, 6, 7], True))
        self.assertEqual(m.faces, before)


class Strips(Base):
    def test_rails_are_square_to_the_line(self):
        left, right = mesh.strip_rails([(0, 0, 0), (4, 0, 0)], [UP, UP], 2.0, 4)
        self.assertEqual(left, [(float(x), 1.0, 0.0) for x in range(5)])
        self.assertEqual(right, [(float(x), -1.0, 0.0) for x in range(5)])


if __name__ == "__main__":
    unittest.main()
