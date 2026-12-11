"""Tests for the AX_constellation_vex HDA. Run under hython; skipped under plain Python.

    hython -m unittest tests.test_ax_constellation_vex_hou

The wrangles include vex/include/ax_constellation.h, so the repo root must be on HOUDINI_PATH
(the ALEX package does this in the GUI; the test adds it itself).
"""
import math
import os
import shutil
import tempfile
import unittest

try:
    import hou
except ImportError:
    hou = None

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDA = os.path.join(ROOT, "otls", "AX_constellation_vex.hdalc")


def _wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


@unittest.skipIf(hou is None, "needs hython")
class ConstellationVexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hscript("setenv HOUDINI_PATH = %s;&" % ROOT.replace("\\", "/"))
        hou.hda.installFile(HDA)
        cls.tmp = tempfile.mkdtemp()
        cls.geo = hou.node("/obj").createNode("geo", "vex_test")

    @classmethod
    def tearDownClass(cls):
        cls.geo.destroy()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def make_image(self, name, draw_fn, size=(300, 200)):
        path = os.path.join(self.tmp, name)
        img = Image.new("RGB", size, "white")
        draw_fn(ImageDraw.Draw(img))
        img.save(path)
        return path.replace("\\", "/")

    def node_for(self, path, **parms):
        n = self.geo.createNode("AX_constellation_vex")
        n.parm("image").set(path)
        for k, v in parms.items():
            n.parm(k).set(v)
        return n

    def figures(self, n):
        node = n.node("to_sky")
        node.cook(force=True)
        return node.geometry()

    def test_t_shape(self):
        path = self.make_image("t.png", lambda d: (d.line((50, 150, 250, 150), fill="black", width=14),
                                                    d.line((150, 150, 150, 40), fill="black", width=14)))
        n = self.node_for(path)
        g = self.figures(n)
        self.assertEqual(len(g.points()), 4)
        self.assertEqual(len(g.prims()), 3)
        self.assertEqual(g.intAttribValue("constellation_count"), 1)
        n.destroy()

    def test_x_shape(self):
        path = self.make_image("x.png", lambda d: (d.line((60, 30, 240, 170), fill="black", width=14),
                                                    d.line((240, 30, 60, 170), fill="black", width=14)))
        n = self.node_for(path)
        self.assertEqual(len(self.figures(n).points()), 5)
        n.destroy()

    def test_two_blobs_and_magnitudes(self):
        path = self.make_image("two.png", lambda d: (
            d.line((30, 40, 110, 160), fill="black", width=12), d.line((110, 160, 130, 60), fill="black", width=12),
            d.line((190, 30, 270, 150), fill="black", width=12), d.line((270, 150, 200, 150), fill="black", width=12)))
        n = self.node_for(path)
        g = self.figures(n)
        self.assertEqual(g.intAttribValue("constellation_count"), 2)
        bright, faint = n.parm("bright_mag").eval(), n.parm("faint_mag").eval()
        self.assertLessEqual(len(g.points()), 2 * n.parm("max_stars").eval())
        for k in (0, 1):
            mags = [p.attribValue("mag") for p in g.points() if p.attribValue("constellation") == k]
            self.assertTrue(all(bright - 1e-6 <= m <= faint + 1e-6 for m in mags))
            self.assertEqual(sum(1 for m in mags if abs(m - bright) < 1e-6), 1)
        n.destroy()

    def test_orientation(self):
        # A bar with its end dot well right of centre and another above centre.
        path = self.make_image("bar.png", lambda d: d.line((150, 100, 260, 100), fill="black", width=10))
        n = self.node_for(path)
        g = self.figures(n)
        ra0 = g.floatAttribValue("ra0")
        # Image +x is west, so the star far to the right has a smaller RA than the centre.
        ras = [_wrap180(p.attribValue("ra") * 15.0 - ra0) for p in g.points()]
        self.assertLess(min(ras), -1.0)
        path2 = self.make_image("up.png", lambda d: d.line((150, 100, 150, 20), fill="black", width=10))
        n.parm("image").set(path2)
        g = self.figures(n)
        dec0 = g.floatAttribValue("dec0")
        top = max(g.points(), key=lambda p: p.attribValue("dec"))
        self.assertGreater(top.attribValue("dec"), dec0)
        n.destroy()

    def test_boundaries_are_constant_ra_or_dec(self):
        path = self.make_image("two_b.png", lambda d: (d.line((30, 40, 110, 160), fill="black", width=12),
                                                        d.line((190, 30, 270, 150), fill="black", width=12)))
        n = self.node_for(path)
        node = n.node("boundaries")
        node.cook(force=True)
        g = node.geometry()
        prims = g.findPrimGroup("boundaries").prims()
        self.assertGreater(len(prims), 0)
        for prim in prims:
            ras, decs = [], []
            for v in prim.vertices():
                d = v.point().attribValue("dir")
                ras.append(math.degrees(math.atan2(d[1], d[0])) % 360.0)
                decs.append(math.degrees(math.asin(max(-1.0, min(1.0, d[2])))))
            ra_span = max(abs(_wrap180(r - ras[0])) for r in ras)
            dec_span = max(abs(x - decs[0]) for x in decs)
            self.assertTrue(ra_span < 1e-4 or dec_span < 1e-4)
        n.destroy()

    def test_field_star_count(self):
        path = self.make_image("two_c.png", lambda d: d.line((30, 40, 110, 160), fill="black", width=12))
        n = self.node_for(path)
        node = n.node("field_stars")
        node.cook(force=True)
        g = node.geometry()
        fov = n.parm("fov").eval()
        s = 2.0 * math.tan(math.radians(fov) / 2.0)
        hx, hy = 0.5 * s, 0.5 * s * 200.0 / 300.0
        steps = 200
        area = 0.0       # solid angle of the image rectangle on the sphere, in square degrees
        for i in range(steps):
            for j in range(steps):
                x = -hx + (i + 0.5) * 2 * hx / steps
                y = -hy + (j + 0.5) * 2 * hy / steps
                area += (2 * hx / steps) * (2 * hy / steps) / (1.0 + x * x + y * y) ** 1.5
        area *= (180.0 / math.pi) ** 2
        density = 10 ** (0.48 * n.parm("limit_mag").eval() + 0.84) / 41252.96
        expected = density * area
        field = [p for p in g.points() if p.attribValue("kind") == 0]
        self.assertGreater(len(field), 0.7 * expected)
        self.assertLess(len(field), 1.3 * expected)
        n.destroy()

    def test_output_modes_and_switches(self):
        path = self.make_image("t2.png", lambda d: (d.line((50, 150, 250, 150), fill="black", width=14),
                                                     d.line((150, 150, 150, 40), fill="black", width=14)))
        n = self.node_for(path)
        for mode in (0, 1, 2):
            n.parm("output_mode").set(mode)
            n.node("project").cook(force=True)
            self.assertEqual(n.node("project").errors(), ())
        for name in ("show_lines", "show_bounds", "show_grid", "show_art"):
            n.parm(name).set(1)
            n.node("output0").cook(force=True)
            self.assertEqual(n.node("output0").errors(), ())
        n.destroy()

    def test_every_parm_has_help(self):
        n = self.geo.createNode("AX_constellation_vex")
        def walk(templates):
            for pt in templates:
                if pt.type() == hou.parmTemplateType.Folder:
                    yield from walk(pt.parmTemplates())
                else:
                    yield pt
        for pt in walk(n.parmTemplateGroup().entries()):
            self.assertTrue(pt.help(), pt.name())
        n.destroy()


if __name__ == "__main__":
    unittest.main()
