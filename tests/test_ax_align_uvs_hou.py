"""Tests for the AX_align_uvs HDA. Run under hython; skipped under plain Python.

    hython -m unittest tests.test_ax_align_uvs_hou -v
"""
import math
import os
import unittest
from collections import defaultdict

try:
    import hou
except ImportError:
    hou = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDA = os.path.join(ROOT, "otls", "AX_align_uvs.hdalc")
TEST_BGEO = r"C:\Users\Alex\Desktop\test\geo\uv.uv\v1\uv.uv_v1.bgeo.sc"


def _wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def _measure_islands(parent_geo_node, source_node, uvattrib="uv"):
    """Split source_node geometry into UV islands and measure orientation metrics."""
    temp_nodes = []
    try:
        src = source_node
        src.cook(force=True)
        g_src = src.geometry()
        has_vert = g_src.findVertexAttrib(uvattrib) is not None
        has_pt = g_src.findPointAttrib(uvattrib) is not None
        if has_pt and not has_vert:
            ap = parent_geo_node.createNode("attribpromote")
            ap.setInput(0, src)
            ap.parm("inname").set(uvattrib)
            ap.parm("inclass").set(2)
            ap.parm("outclass").set(3)
            temp_nodes.append(ap)
            src = ap

        conn = parent_geo_node.createNode("connectivity")
        conn.setInput(0, src)
        conn.parm("connecttype").set(1)
        conn.parm("byuv").set(1)
        conn.parm("uvattrib").set(uvattrib)
        conn.parm("attribname").set("__test_island")
        conn.cook(force=True)
        temp_nodes.append(conn)
        geo = conn.geometry()

        grouped = defaultdict(list)
        for pr in geo.prims():
            grouped[pr.intAttribValue("__test_island")].append(pr)

        results = {}
        for cid, prims in sorted(grouped.items()):
            umin = [1e30, 1e30]
            umax = [-1e30, -1e30]
            signed_uv = 0.0
            area3d = 0.0
            gx = {"x": 0.0, "y": 0.0, "z": 0.0}
            gy = {"x": 0.0, "y": 0.0, "z": 0.0}
            prim_nums = set()
            for pr in prims:
                prim_nums.add(pr.number())
                vs = pr.vertices()
                pts = [v.point().position() for v in vs]
                uvs = [v.attribValue(uvattrib) for v in vs]
                for u in uvs:
                    umin[0] = min(umin[0], u[0])
                    umin[1] = min(umin[1], u[1])
                    umax[0] = max(umax[0], u[0])
                    umax[1] = max(umax[1], u[1])
                for i in range(1, len(vs) - 1):
                    dp1 = pts[i] - pts[0]
                    dp2 = pts[i + 1] - pts[0]
                    du1 = (uvs[i][0] - uvs[0][0], uvs[i][1] - uvs[0][1])
                    du2 = (uvs[i + 1][0] - uvs[0][0], uvs[i + 1][1] - uvs[0][1])
                    det = du1[0] * du2[1] - du1[1] * du2[0]
                    signed_uv += 0.5 * det
                    ta = 0.5 * dp1.cross(dp2).length()
                    if ta > 1e-12 and abs(det) > 1e-12:
                        tu = (dp1 * du2[1] - dp2 * du1[1]) / det
                        tv = (-dp1 * du2[0] + dp2 * du1[0]) / det
                        sigma = math.sqrt(0.5 * (tu.dot(tu) + tv.dot(tv)))
                        if sigma > 1e-12:
                            tu /= sigma
                            tv /= sigma
                            for idx, key in enumerate(("x", "y", "z")):
                                gx[key] += tu[idx] * ta
                                gy[key] += tv[idx] * ta
                            area3d += ta
            a3 = max(area3d, 1e-12)
            info = {
                "prims": prim_nums,
                "count": len(prims),
                "umin": tuple(umin),
                "umax": tuple(umax),
                "signed_uv": signed_uv,
                "area3d": area3d,
            }
            for key in ("x", "y", "z"):
                info[f"ang_{key}"] = math.degrees(math.atan2(gx[key], gy[key]))
                info[f"mag_{key}"] = math.hypot(gx[key], gy[key]) / a3
            results[cid] = info
        return results
    finally:
        for n in reversed(temp_nodes):
            n.destroy()


@unittest.skipIf(hou is None, "needs hython")
class AlignUVsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hda.installFile(HDA)
        cls.geo = hou.node("/obj").createNode("geo", "ax_align_uvs_test")

    @classmethod
    def tearDownClass(cls):
        cls.geo.destroy()

    def _cleanup(self, *nodes):
        for n in reversed(nodes):
            if n is not None:
                n.destroy()

    def _assert_no_temp_data(self, geo):
        self.assertIsNone(geo.findPrimAttrib("__ax_uv_island"))
        self.assertIsNone(geo.findPrimGroup("__ax_active_grp"))

    def _make_aligned_node(self, src, **parms):
        n = self.geo.createNode("AX_align_uvs")
        n.setInput(0, src)
        for k, v in parms.items():
            n.parm(k).set(v)
        n.cook(force=True)
        return n

    def test_provided_cylinder_bgeo_in_place_and_repacked(self):
        self.assertTrue(os.path.exists(TEST_BGEO), f"Test geometry missing: {TEST_BGEO}")
        f = self.geo.createNode("file")
        f.parm("file").set(TEST_BGEO)
        n = self._make_aligned_node(f, repack=0)
        try:
            self.assertEqual(n.errors(), ())
            out_geo = n.geometry()
            self._assert_no_temp_data(out_geo)
            self.assertIsNotNone(out_geo.findPrimGroup("patch"))

            islands = _measure_islands(self.geo, n)
            self.assertEqual(len(islands), 9)
            walls = [info for info in islands.values() if info["mag_y"] > 0.5]
            caps = [info for info in islands.values() if info["mag_y"] < 0.1]
            self.assertEqual(len(walls), 3)
            self.assertEqual(len(caps), 6)
            for info in walls:
                self.assertLess(abs(_wrap180(info["ang_y"])), 0.05)
                self.assertLess(info["signed_uv"], 0.0)
            for info in caps:
                self.assertLess(abs(_wrap180(info["ang_z"])), 0.05)
                self.assertLess(info["signed_uv"], 0.0)

            n.parm("repack").set(1)
            n.cook(force=True)
            self.assertEqual(n.errors(), ())
            self._assert_no_temp_data(n.geometry())

            repacked = _measure_islands(self.geo, n)
            self.assertEqual(len(repacked), 9)
            for info in repacked.values():
                self.assertGreaterEqual(info["umin"][0], -1e-4)
                self.assertGreaterEqual(info["umin"][1], -1e-4)
                self.assertLessEqual(info["umax"][0], 1.0 + 1e-4)
                self.assertLessEqual(info["umax"][1], 1.0 + 1e-4)
                self.assertLess(info["signed_uv"], 0.0)
                if info["mag_y"] > 0.5:
                    self.assertLess(abs(_wrap180(info["ang_y"])), 0.05)
                else:
                    self.assertLess(abs(_wrap180(info["ang_z"])), 0.05)

            # Verify repacked islands do not overlap in UV space (exact 2D triangle intersection across islands)
            def _tri_overlap_2d(t1, t2):
                eps = 1e-6
                for tri in (t1, t2):
                    for k in range(3):
                        p, q = tri[k], tri[(k + 1) % 3]
                        ex, ey = q[0] - p[0], q[1] - p[1]
                        nx, ny = -ey, ex
                        ln = math.hypot(nx, ny)
                        if ln < 1e-12:
                            continue
                        nx, ny = nx / ln, ny / ln
                        p1 = [v[0] * nx + v[1] * ny for v in t1]
                        p2 = [v[0] * nx + v[1] * ny for v in t2]
                        if max(p1) <= min(p2) + eps or max(p2) <= min(p1) + eps:
                            return False
                return True

            g_rep = n.geometry()
            island_tris = {}
            for cid, info in repacked.items():
                tris = []
                for pnum in info["prims"]:
                    uvs = [v.attribValue("uv") for v in g_rep.prim(pnum).vertices()]
                    for i in range(1, len(uvs) - 1):
                        tris.append(((uvs[0][0], uvs[0][1]), (uvs[i][0], uvs[i][1]), (uvs[i + 1][0], uvs[i + 1][1])))
                island_tris[cid] = tris

            cids = list(repacked.keys())
            for i in range(len(cids)):
                for j in range(i + 1, len(cids)):
                    a, b = repacked[cids[i]], repacked[cids[j]]
                    ox = min(a["umax"][0], b["umax"][0]) - max(a["umin"][0], b["umin"][0])
                    oy = min(a["umax"][1], b["umax"][1]) - max(a["umin"][1], b["umin"][1])
                    if ox > 1e-5 and oy > 1e-5:
                        for t1 in island_tris[cids[i]]:
                            bx0 = min(t1[0][0], t1[1][0], t1[2][0])
                            bx1 = max(t1[0][0], t1[1][0], t1[2][0])
                            by0 = min(t1[0][1], t1[1][1], t1[2][1])
                            by1 = max(t1[0][1], t1[1][1], t1[2][1])
                            for t2 in island_tris[cids[j]]:
                                if (
                                    bx1 <= min(t2[0][0], t2[1][0], t2[2][0]) + 1e-6
                                    or bx0 >= max(t2[0][0], t2[1][0], t2[2][0]) - 1e-6
                                    or by1 <= min(t2[0][1], t2[1][1], t2[2][1]) + 1e-6
                                    or by0 >= max(t2[0][1], t2[1][1], t2[2][1]) - 1e-6
                                ):
                                    continue
                                self.assertFalse(
                                    _tri_overlap_2d(t1, t2),
                                    f"Repacked islands {cids[i]} and {cids[j]} overlap",
                                )
        finally:
            self._cleanup(n, f)

    def test_unflip_mirrored_island(self):
        grid = self.geo.createNode("grid")
        grid.parm("rx").set(90.0)
        uvu = self.geo.createNode("uvunwrap")
        uvu.setInput(0, grid)
        w = self.geo.createNode("attribwrangle")
        w.setInput(0, uvu)
        w.parm("class").set(3)  # vertex
        w.parm("snippet").set(
            "float ang = radians(37.0);\n"
            "float dx = 1.0 - v@uv.x - 0.5;\n"
            "float dy = v@uv.y - 0.5;\n"
            "v@uv.x = 0.5 + dx * cos(ang) - dy * sin(ang);\n"
            "v@uv.y = 0.5 + dx * sin(ang) + dy * cos(ang);\n"
        )
        n_on = self._make_aligned_node(w, unflip=1)
        n_off = self._make_aligned_node(w, unflip=0)
        try:
            src_info = _measure_islands(self.geo, w)[0]
            self.assertGreater(src_info["signed_uv"], 0.0)

            on_info = _measure_islands(self.geo, n_on)[0]
            self.assertLess(on_info["signed_uv"], 0.0)
            self.assertLess(abs(_wrap180(on_info["ang_y"])), 0.05)

            off_info = _measure_islands(self.geo, n_off)[0]
            self.assertGreater(off_info["signed_uv"], 0.0)
            self.assertLess(abs(_wrap180(off_info["ang_y"])), 0.05)
        finally:
            self._cleanup(n_off, n_on, w, uvu, grid)

    def test_target_uv_axes_and_angle_offset(self):
        grid = self.geo.createNode("grid")
        grid.parm("rx").set(90.0)
        uvu = self.geo.createNode("uvunwrap")
        uvu.setInput(0, grid)
        n = self._make_aligned_node(uvu)
        try:
            for token, expected in (("v", 0.0), ("u", 90.0), ("-v", 180.0), ("-u", -90.0)):
                n.parm("uvtarget").set(token)
                n.parm("angleoffset").set(0.0)
                n.cook(force=True)
                info = _measure_islands(self.geo, n)[0]
                self.assertLess(abs(_wrap180(info["ang_y"] - expected)), 0.05, msg=token)

            n.parm("uvtarget").set("v")
            n.parm("angleoffset").set(30.0)
            n.cook(force=True)
            info = _measure_islands(self.geo, n)[0]
            # Positive CCW rotation of UV moves +V (0 deg) toward -U (-30 deg CW from +V)
            self.assertLess(abs(_wrap180(info["ang_y"] - (-30.0))), 0.05)
        finally:
            self._cleanup(n, uvu, grid)

    def test_custom_and_parallel_axes_fallback(self):
        box = self.geo.createNode("box")
        uvu = self.geo.createNode("uvunwrap")
        uvu.setInput(0, box)
        n = self._make_aligned_node(uvu, upaxis="z", secaxis="z")
        try:
            self.assertEqual(n.errors(), ())
            islands = _measure_islands(self.geo, n)
            # +Z and -Z faces are perpendicular to both upaxis=z and secaxis=z, so both use A3
            z_caps = [info for info in islands.values() if info["mag_z"] < 0.1]
            self.assertEqual(len(z_caps), 2)
            # A3 = normalize(cross((0,0,1), (0,1,0))) = (-1, 0, 0), so +X angle is 180 deg
            for info in z_caps:
                self.assertLess(abs(_wrap180(info["ang_x"] - 180.0)), 0.05)

            # Custom angled up vector on a vertical grid
            n.parm("upaxis").set("custom")
            n.parmTuple("upvec").set((1.0, 1.0, 0.0))
            n.parm("secaxis").set("z")
            n.cook(force=True)
            self.assertEqual(n.errors(), ())
            islands = _measure_islands(self.geo, n)
            # Verify vertical walls align (1,1,0) to +V
            for info in islands.values():
                if info["mag_x"] > 0.5 and info["mag_y"] > 0.5:
                    # Both +X and +Y components should be equal and positive along +V
                    self.assertLess(abs(_wrap180(info["ang_x"] + info["ang_y"])), 0.1)
        finally:
            self._cleanup(n, uvu, box)

    def test_point_uv_attribute_and_custom_uv_name(self):
        grid = self.geo.createNode("grid")
        grid.parm("rx").set(90.0)
        uvu = self.geo.createNode("uvunwrap")
        uvu.setInput(0, grid)
        w = self.geo.createNode("attribwrangle")
        w.setInput(0, uvu)
        w.parm("class").set(3)
        w.parm("snippet").set(
            "float ang = radians(45.0);\n"
            "float dx = v@uv.x - 0.5;\n"
            "float dy = v@uv.y - 0.5;\n"
            "v@uv2 = set(0.5 + dx * cos(ang) - dy * sin(ang), 0.5 + dx * sin(ang) + dy * cos(ang), 0.0);\n"
        )
        ad = self.geo.createNode("attribdelete")
        ad.setInput(0, w)
        ad.parm("vtxdel").set("uv")
        ap = self.geo.createNode("attribpromote")
        ap.setInput(0, ad)
        ap.parm("inname").set("uv2")
        ap.parm("inclass").set(3)
        ap.parm("outclass").set(2)
        n = self._make_aligned_node(ap, uvattrib="uv2")
        try:
            self.assertEqual(n.errors(), ())
            g = n.geometry()
            self.assertIsNotNone(g.findPointAttrib("uv2"))
            self.assertIsNone(g.findVertexAttrib("uv2"))
            self._assert_no_temp_data(g)
            info = _measure_islands(self.geo, n, uvattrib="uv2")[0]
            self.assertLess(abs(_wrap180(info["ang_y"])), 0.05)
        finally:
            self._cleanup(n, ap, ad, w, uvu, grid)

    def test_partial_island_group_expands_to_whole_island_and_preserves_class(self):
        self.assertTrue(os.path.exists(TEST_BGEO), f"Test geometry missing: {TEST_BGEO}")
        f = self.geo.createNode("file")
        f.parm("file").set(TEST_BGEO)
        w = self.geo.createNode("attribwrangle")
        w.setInput(0, f)
        w.parm("class").set(1)  # prim
        w.parm("snippet").set("i@class = 42;")
        n = self._make_aligned_node(w, group="patch")
        try:
            self.assertEqual(n.errors(), ())
            g_in = w.geometry()
            g_out = n.geometry()
            self._assert_no_temp_data(g_out)
            self.assertIsNotNone(g_out.findPrimAttrib("class"))
            self.assertTrue(all(p.intAttribValue("class") == 42 for p in g_out.prims()))

            in_islands = _measure_islands(self.geo, w)
            out_islands = _measure_islands(self.geo, n)
            self.assertEqual(len(in_islands), 9)
            self.assertEqual(len(out_islands), 9)

            patch_prims = {p.number() for p in g_in.findPrimGroup("patch").prims()}
            for cid, out_info in out_islands.items():
                touches_patch = bool(out_info["prims"] & patch_prims)
                if touches_patch:
                    if out_info["mag_y"] > 0.5:
                        self.assertLess(abs(_wrap180(out_info["ang_y"])), 0.05)
                    else:
                        self.assertLess(abs(_wrap180(out_info["ang_z"])), 0.05)
                else:
                    # Untouched islands (7 & 8) keep exact original UVs
                    for pnum in out_info["prims"]:
                        uv0 = g_in.prim(pnum).vertices()[0].attribValue("uv")
                        uv1 = g_out.prim(pnum).vertices()[0].attribValue("uv")
                        self.assertAlmostEqual(uv0[0], uv1[0], places=6)
                        self.assertAlmostEqual(uv0[1], uv1[1], places=6)
        finally:
            self._cleanup(n, w, f)

    def test_missing_uv_emits_warning_and_passes_through(self):
        grid = self.geo.createNode("grid")
        n = self._make_aligned_node(grid)
        try:
            self.assertEqual(n.errors(), ())
            g_in = grid.geometry()
            g_out = n.geometry()
            self.assertEqual(len(g_out.points()), len(g_in.points()))
            self.assertEqual(len(g_out.prims()), len(g_in.prims()))
            warnings = list(n.warnings()) + list(n.node("warn_missing_uv").warnings())
            self.assertTrue(any("not found" in msg.lower() for msg in warnings), msg=warnings)
        finally:
            self._cleanup(n, grid)

    def test_every_parm_has_help_and_hda_metadata(self):
        n = self.geo.createNode("AX_align_uvs")
        try:
            def walk(templates):
                for pt in templates:
                    if pt.type() == hou.parmTemplateType.Folder:
                        yield from walk(pt.parmTemplates())
                    else:
                        yield pt

            for pt in walk(n.parmTemplateGroup().entries()):
                self.assertTrue(pt.help(), pt.name())

            defn = hou.hda.definitionsInFile(HDA)[0]
            self.assertEqual(defn.icon(), "custom_hda_icon")
            self.assertTrue(defn.sections()["Help"].contents().strip())
            self.assertIn("<toolSubmenu>AX</toolSubmenu>", defn.sections()["Tools.shelf"].contents())
        finally:
            self._cleanup(n)


if __name__ == "__main__":
    unittest.main()
