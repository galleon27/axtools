"""Plain-Python tests for ax_constellation (numpy + PIL, no hou).

Run from the repo root:  python -m unittest tests.test_ax_constellation
"""
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "python3.13libs"))

from ax_constellation import astro, build, graph, image  # noqa: E402


def drawn_mask(draw_fn, size=(160, 120)):
    img = Image.new("L", size, 0)
    draw_fn(ImageDraw.Draw(img))
    return np.asarray(img) > 127


def thick_t():
    return drawn_mask(lambda d: (d.line((20, 90, 140, 90), fill=255, width=6),
                                 d.line((80, 90, 80, 20), fill=255, width=6)))


def thick_x():
    return drawn_mask(lambda d: (d.line((20, 20, 140, 100), fill=255, width=6),
                                 d.line((140, 20, 20, 100), fill=255, width=6)))


class ImageTests(unittest.TestCase):
    def test_thin_rectangle_is_one_pixel_wide_and_connected(self):
        mask = np.zeros((30, 60), bool)
        mask[10:20, 10:50] = True
        skel = image.thin(mask)
        labels, count = image.label_components(skel)
        self.assertEqual(count, 1)
        # At most one skeleton pixel per column away from the ends.
        self.assertTrue((skel[:, 15:45].sum(axis=0) <= 1).all())
        self.assertGreater(skel.sum(), 20)

    def test_fill_holes_keeps_big_holes_and_border_background(self):
        mask = np.ones((40, 40), bool)
        mask[5:8, 5:8] = False         # small hole
        mask[15:30, 15:30] = False     # big hole
        out = image.fill_holes(mask, 20)
        self.assertTrue(out[6, 6])
        self.assertFalse(out[20, 20])

    def test_load_mask_alpha_and_invert(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "a.png")
            img = Image.new("RGBA", (40, 20), (255, 255, 255, 0))
            ImageDraw.Draw(img).rectangle((5, 5, 20, 15), fill=(255, 255, 255, 255))
            img.save(path)
            mask, shape = image.load_mask(path, 40, 0.5, False, True, 0)
            self.assertEqual(shape, (20, 40))
            self.assertTrue(mask[10, 10])
            self.assertFalse(mask[2, 30])
            dark = os.path.join(tmp, "d.png")
            Image.new("RGB", (40, 20), "white").save(dark)
            ImageDraw.Draw(img := Image.open(dark)).rectangle((5, 5, 20, 15), fill="black")
            img.save(dark)
            mask, _ = image.load_mask(dark, 40, 0.5, False, True, 0)
            self.assertTrue(mask[10, 10])
            self.assertFalse(mask[2, 30])
            inv, _ = image.load_mask(dark, 40, 0.5, True, True, 0)
            self.assertFalse(inv[10, 10])
        finally:
            shutil.rmtree(tmp)


class GraphTests(unittest.TestCase):
    def test_t_shape_has_three_ends_and_one_junction(self):
        nodes, edges = graph.skeleton_graph(image.thin(thick_t()))
        deg = graph._degrees(nodes, edges)
        self.assertEqual(sorted(deg), [1, 1, 1, 3])

    def test_x_shape_has_four_ends_and_one_junction(self):
        nodes, edges = graph.skeleton_graph(image.thin(thick_x()))
        deg = graph._degrees(nodes, edges)
        self.assertEqual(sorted(deg), [1, 1, 1, 1, 4])

    def test_figure_from_skeleton_t(self):
        mask = thick_t()
        stars, links, warns = graph.figure_from_skeleton(
            image.thin(mask), image.thickness(mask), 3.0, 8.0, 10.0, 18)
        self.assertEqual(len(stars), 4)
        self.assertEqual(len(links), 3)
        self.assertEqual(sum(1 for s in stars if s["role"] == "junction"), 1)
        self.assertEqual(warns, [])

    def test_max_stars_and_no_self_links(self):
        mask = drawn_mask(lambda d: d.line([(10, 100), (40, 20), (70, 100), (100, 20), (130, 100),
                                            (150, 20)], fill=255, width=5), size=(170, 120))
        stars, links, _ = graph.figure_from_skeleton(
            image.thin(mask), image.thickness(mask), 1.5, 3.0, 5.0, 6)
        self.assertLessEqual(len(stars), 6)
        self.assertTrue(all(a != b for a, b in links))
        self.assertEqual(len(links), len(set(links)))

    def test_spur_pruning_keeps_isolated_strokes(self):
        mask = drawn_mask(lambda d: d.line((10, 60, 40, 60), fill=255, width=5))
        stars, links, _ = graph.figure_from_skeleton(
            image.thin(mask), image.thickness(mask), 2.0, 2.0, 200.0, 18)
        self.assertEqual(len(stars), 2)

    def test_rdp_keeps_corner(self):
        path = [(0, i) for i in range(10)] + [(i, 9) for i in range(1, 10)]
        self.assertEqual(graph.rdp(path, 0.5), [0, 9, 18])


class AstroTests(unittest.TestCase):
    def test_sample_mags_follow_star_counts(self):
        rng = np.random.default_rng(1)
        mags = astro.sample_mags(rng, 20000, 0.0, 6.0)
        self.assertAlmostEqual(float((mags < 5).mean()), 10 ** (-0.48), delta=0.02)
        self.assertTrue(mags.min() >= 0.0 and mags.max() <= 6.0)

    def test_bayer_letters(self):
        self.assertEqual(astro.bayer_letters([3.0, 1.0, 2.0]), ["γ", "α", "β"])
        many = astro.bayer_letters(list(range(60)))
        self.assertEqual(many[0], "α")
        self.assertEqual(many[24], "a")
        self.assertEqual(many[59], "")

    def test_projection_round_trip_and_orientation(self):
        frame = astro.tangent_frame(82.5, 10.0)
        x, y = np.array([0.1, -0.3, 0.0, 0.4]), np.array([0.2, 0.1, -0.25, 0.0])
        d = astro.image_to_vec(x, y, 40.0, frame)
        rx, ry = astro.vec_to_image(d, 40.0, frame)
        np.testing.assert_allclose(rx, x, atol=1e-9)
        np.testing.assert_allclose(ry, y, atol=1e-9)
        ra, dec = astro.vec_to_radec(d)
        self.assertLess(ra[0], 82.5)       # image +x is west: lower RA
        self.assertGreater(ra[1], 82.5)    # image -x is east: higher RA
        self.assertGreater(dec[0], 10.0)   # image +y is north
        self.assertLess(dec[2], 10.0)

    def test_vec_to_image_behind_is_nan(self):
        frame = astro.tangent_frame(0.0, 0.0)
        x, _ = astro.vec_to_image(np.array([[-1.0, 0.0, 0.0]]), 40.0, frame)
        self.assertTrue(np.isnan(x[0]))

    def test_field_star_count_matches_density(self):
        frame = astro.tangent_frame(82.5, 10.0)
        counts = []
        for seed in range(6):
            dirs, mags = astro.field_stars(np.random.default_rng(seed), frame, 40.0, (3, 2), 6.5, 1.0,
                                           np.zeros((0, 3)), 0.4)
            counts.append(len(dirs))
            self.assertTrue((mags <= 6.5).all())
        expect = astro.sky_density(6.5) * _rect_area_deg2(40.0, 3, 2)
        self.assertAlmostEqual(np.mean(counts), expect, delta=0.3 * expect)

    def test_figure_mags(self):
        rng = np.random.default_rng(3)
        imp = [0.5, 2.0, 1.5, 0.7]
        mags = astro.figure_mags(rng, imp, 0.5, 4.5)
        self.assertEqual(mags[1], 0.5)
        self.assertTrue((mags >= 0.5).all() and (mags <= 4.5).all())
        self.assertEqual(int(np.argmin(mags)), 1)

    def test_boundaries_follow_ra_and_dec(self):
        frame = astro.tangent_frame(82.5, 10.0)
        dirs = astro.image_to_vec(np.array([-0.2, 0.2]), np.array([0.0, 0.0]), 40.0, frame)
        edges, grid = astro.iau_boundaries(frame, 40.0, (3, 2), 82.5, 10.0, dirs, [0, 1], 2.0, 1, False)
        self.assertTrue(edges)
        labels = {tuple(sorted((a, b))) for _, a, b in edges}
        self.assertIn((0, 1), labels)
        for pts, _, _ in edges:
            ra, dec = astro.vec_to_radec(pts)
            ra_span = np.ptp(((ra - ra[0] + 180) % 360) - 180)
            self.assertTrue(ra_span < 1e-6 or np.ptp(dec) < 1e-6)
        lab = astro.grid_label(grid, dirs)
        self.assertEqual(list(lab), [0, 1])


def _rect_area_deg2(fov, w, h):
    """Solid angle of the gnomonic rectangle, in square degrees."""
    s = 2 * math.tan(math.radians(fov) / 2)
    hx, hy = 0.5 * w / max(w, h) * s, 0.5 * h / max(w, h) * s

    def f(x, y):
        return math.atan(x * y / math.sqrt(1 + x * x + y * y))
    return 4 * f(hx, hy) * (180 / math.pi) ** 2


class GenerateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def settings(self, name, draw):
        img = Image.new("RGB", (300, 200), "white")
        draw(ImageDraw.Draw(img))
        path = os.path.join(self.tmp, name)
        img.save(path)
        s = dict(build.DEFAULTS)
        s.update(image_path=path, analysis_res=256, seed=2)
        return s

    def two_shapes(self, d):
        d.line((30, 40, 110, 160), fill="black", width=12)
        d.line((110, 160, 130, 60), fill="black", width=12)
        d.line((190, 30, 270, 150), fill="black", width=12)
        d.line((270, 150, 200, 150), fill="black", width=12)

    def test_two_shapes_two_constellations(self):
        cat = build.generate(self.settings("two.png", self.two_shapes))
        self.assertEqual(cat["detail"]["constellation_count"], 2)
        st = cat["stars"]
        for c in range(2):
            sel = (st["kind"] == 1) & (st["constellation"] == c)
            mags = st["mag"][sel]
            self.assertTrue(sel.sum() >= 2)
            self.assertTrue(((mags >= 0.5 - 1e-9) & (mags <= 4.5 + 1e-9)).all())
            self.assertEqual(int((np.abs(mags - 0.5) < 1e-9).sum()), 1)
            self.assertLessEqual(sel.sum(), 18)
        self.assertTrue(cat["bounds"])
        self.assertTrue(cat["links"])
        self.assertTrue((st["kind"] == 0).sum() > 50)

    def test_whole_image_is_one_constellation(self):
        s = self.settings("two.png", self.two_shapes)
        s["group_mode"] = 1
        cat = build.generate(s)
        self.assertEqual(cat["detail"]["constellation_count"], 1)

    def test_orientation_of_a_dot_right_of_centre(self):
        def draw(d):
            d.line((200, 100, 280, 100), fill="black", width=10)
        cat = build.generate(self.settings("bar.png", draw))
        st = cat["stars"]
        figure = st["kind"] == 1
        self.assertTrue((st["ra"][figure] * 15.0 < 82.5).all())   # image right = lower RA

    def test_empty_image_raises(self):
        with self.assertRaises(ValueError):
            build.generate(self.settings("blank.png", lambda d: None))

    def test_missing_file_raises(self):
        s = dict(build.DEFAULTS, image_path=os.path.join(self.tmp, "nope.png"))
        with self.assertRaises(OSError):
            build.generate(s)


if __name__ == "__main__":
    unittest.main()
