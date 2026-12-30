"""AX Stylization HDA checks. Run with hython."""
import os
import sys
import unittest

import hou
import numpy

WORKTREE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(WORKTREE, "scripts", "python"))
import ax_stylization as st

HDA = os.path.join(WORKTREE, "otls", "cop_AX_stylization.hdalc")

# Synthetic inputs in HDA port order (0..6): (opencl type, OpenCL expression of u).
MAPS = (
    # 0: basecolor (multi-frequency surface with high-freq photo micro-detail)
    ("float3", "clamp((float3)(0.35f + 0.28f * sin(u.x * 19.0f) * cos(u.y * 13.0f) + 0.14f * sin(u.x * 197.0f) * cos(u.y * 173.0f), "
               "0.40f + 0.24f * cos(u.x * 11.0f + u.y * 23.0f) + 0.12f * cos(u.x * 163.0f - u.y * 211.0f), "
               "0.45f + 0.24f * sin(u.y * 17.0f - u.x * 7.0f) + 0.12f * sin(u.x * 181.0f + u.y * 149.0f)), 0.0f, 1.0f)"),
    # 1: roughness
    ("float", "0.35f + 0.30f * sin(u.x * 15.0f + u.y * 9.0f)"),
    # 2: tangent-space normal (packed 0..1)
    ("float3", "normalize((float3)(0.25f * sin(u.x * 29.0f), "
               "0.25f * cos(u.y * 27.0f), 1.0f)) * 0.5f + 0.5f"),
    # 3: curvature (gray 0.5 = flat)
    ("float", "0.5f + 0.5f * sin(u.x * 37.0f) * cos(u.y * 29.0f)"),
    # 4: ao
    ("float", "0.5f + 0.5f * sin(u.x * 11.0f + u.y * 17.0f)"),
    # 5: worldnormal (signed -1..1)
    ("float3", "normalize((float3)(u.x - 0.5f, u.y - 0.5f, 0.35f))"),
    # 6: position
    ("float3", "(float3)(u.x, u.y, 0.5f + 0.4f * sin(u.x * 6.0f))"),
)


class StylizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hda.installFile(os.path.abspath(HDA), force_use_assets=True)
        cls.geo = hou.node("/obj").createNode("geo", "test_stylization_geo")
        # Build a UV-mapped box SOP for optional mesh adjacency tests
        box = cls.geo.createNode("box", "test_box")
        box.parmTuple("size").set((1.0, 2.0, 1.0))
        box.parmTuple("t").set((0.0, 1.0, 0.0))
        nrm = cls.geo.createNode("normal", "test_nrm")
        nrm.setInput(0, box)
        uv = cls.geo.createNode("uvunwrap", "test_uv")
        uv.setInput(0, nrm)
        cls.mesh_sop = uv

        cls.net = cls.geo.createNode("copnet", "test_copnet")
        cls.net.parm("setres").set(1)
        cls.net.parm("res1").set(256)
        cls.net.parm("res2").set(256)
        size = cls.net.createNode("constant", "size")
        size.parm("signature").set("f1")

        cls.maps = []
        for idx, (kind, expr) in enumerate(MAPS):
            node = cls.net.createNode("opencl", f"map_{idx}")
            node.parm("kernelcode").set(
                "#bind layer src? val=0\n#bind layer !&dst %s\n@KERNEL {\n"
                "float2 u = (convert_float2(@ixy) + 0.5f) / convert_float2(@res);\n"
                "@dst.set(%s); }\n" % (kind, expr)
            )
            node.parm("inputs").set(1)
            node.parm("input1_name").set("src")
            node.parm("input1_type").set("float")
            node.setInput(0, size)
            node.parm("output1_name").set("dst")
            node.parm("output1_type").set(kind)
            cls.maps.append(node)

        # Ramp mask (0 on left -> 1 on right)
        cls.mask_ramp = cls.net.createNode("opencl", "mask_ramp")
        cls.mask_ramp.parm("kernelcode").set(
            "#bind layer src? val=0\n#bind layer !&dst float\n@KERNEL {\n"
            "float2 u = (convert_float2(@ixy) + 0.5f) / convert_float2(@res);\n"
            "@dst.set(u.x > 0.5f ? 1.0f : 0.0f); }\n"
        )
        cls.mask_ramp.parm("inputs").set(1)
        cls.mask_ramp.parm("input1_name").set("src")
        cls.mask_ramp.parm("input1_type").set("float")
        cls.mask_ramp.setInput(0, size)
        cls.mask_ramp.parm("output1_name").set("dst")
        cls.mask_ramp.parm("output1_type").set("float")

        # SOP geometry import COP for mesh input tests
        cls.sop_import = cls.net.createNode("sopimport", "mesh_import")
        cls.sop_import.parm("usesoppath").set(1)
        cls.sop_import.parm("soppath").set(cls.mesh_sop.path())

    def make(self, wired=True, with_mesh=False):
        node = self.net.createNode("AX_stylization")
        self.addCleanup(node.destroy)
        if wired:
            for index, source in enumerate(self.maps):
                node.setInput(index, source)
        if with_mesh:
            node.setInput(st.MESH_INPUT, self.sop_import)
        return node

    def read_layer(self, node, out_index=0):
        layer = node.layer(out_index)
        self.assertEqual(node.errors(), (), f"Node errors: {node.errors()}")
        self.assertIsNotNone(layer)
        data = numpy.frombuffer(layer.allBufferElements(), dtype=numpy.float32)
        self.assertTrue(numpy.isfinite(data).all())
        self.assertGreaterEqual(float(data.min()), -1e-5)
        self.assertLessEqual(float(data.max()), 1.0 + 1e-5)
        return data.reshape(-1, layer.channelCount()).copy()

    def cook_all(self, node):
        col = self.read_layer(node, 0)
        rgh = self.read_layer(node, 1)
        nrm = self.read_layer(node, 2)
        hgt = self.read_layer(node, 3)
        self.assertEqual(col.shape[1], 3)
        self.assertEqual(rgh.shape[1], 1)
        self.assertEqual(nrm.shape[1], 3)
        self.assertEqual(hgt.shape[1], 1)
        return col, rgh, nrm, hgt

    def select(self, node, token):
        node.parm("operation").set(token)
        node.parm("reapply").pressButton()

    def zero_all_modules(self, node):
        node.parm("operation").set(st.CUSTOM)
        for m in ("smoothness", "brush_strokes", "colorize", "gradient",
                  "baked_lighting", "edges_cavities"):
            node.parm(m).set(0.0)

    def test_new_node_has_default_preset_applied(self):
        node = self.make()
        self.assertEqual(node.parm("operation").evalAsString(), st.DEFAULT_PRESET)
        self.assertAlmostEqual(node.parm("stylization").eval(), 1.0)
        self.assertAlmostEqual(node.parm("brush_strokes").eval(), 0.75)

    def test_every_preset_cooks_all_four_outputs(self):
        node = self.make()
        base_col = numpy.frombuffer(
            self.maps[0].layer(0).allBufferElements(), dtype=numpy.float32
        ).reshape(-1, 3)
        for token in st.PRESETS:
            with self.subTest(preset=token):
                self.select(node, token)
                col, rgh, nrm, hgt = self.cook_all(node)
                self.assertGreater(float(col.std()), 0.01)
                self.assertGreater(float(numpy.abs(col - base_col).mean()), 0.01)
                self.assertGreater(float(rgh.std()), 0.005)
                self.assertGreater(float(nrm.std()), 0.005)

    def test_master_stylization_zero_is_identity(self):
        node = self.make()
        node.parm("stylization").set(0.0)
        col, rgh, nrm, hgt = self.cook_all(node)
        ref_col = numpy.frombuffer(self.maps[0].layer(0).allBufferElements(), dtype=numpy.float32).reshape(-1, 3)
        ref_rgh = numpy.frombuffer(self.maps[1].layer(0).allBufferElements(), dtype=numpy.float32).reshape(-1, 1)
        ref_nrm = numpy.frombuffer(self.maps[2].layer(0).allBufferElements(), dtype=numpy.float32).reshape(-1, 3)
        numpy.testing.assert_allclose(col, ref_col, atol=1e-4)
        numpy.testing.assert_allclose(rgh, ref_rgh, atol=1e-4)
        numpy.testing.assert_allclose(nrm, ref_nrm, atol=1e-3)
        numpy.testing.assert_allclose(hgt, 0.5, atol=1e-4)

    def test_each_module_has_independent_effect(self):
        node = self.make()
        self.zero_all_modules(node)
        baseline = self.read_layer(node, 0)
        for mod in ("smoothness", "brush_strokes", "colorize", "gradient",
                    "baked_lighting", "edges_cavities"):
            with self.subTest(module=mod):
                self.zero_all_modules(node)
                node.parm(mod).set(0.85)
                if mod == "colorize":
                    node.parm("warm_cool_shift").set(0.6)
                out = self.read_layer(node, 0)
                diff = float(numpy.abs(out - baseline).mean())
                self.assertGreater(diff, 0.002, f"Module {mod} produced negligible change ({diff})")

    def test_all_brush_modes_cook_and_differ(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.9)
        heights = []
        for mode in range(6):
            with self.subTest(mode=mode):
                node.parm("strokes_mode").set(mode)
                _, _, _, hgt = self.cook_all(node)
                self.assertGreater(float(hgt.std()), 0.005)
                heights.append(hgt)
        for i in range(len(heights)):
            for j in range(i + 1, len(heights)):
                self.assertFalse(
                    numpy.allclose(heights[i], heights[j], atol=1e-3),
                    f"Brush modes {i} and {j} produced identical height maps",
                )

    def test_preset_resets_edits_but_custom_does_not(self):
        node = self.make(wired=False)
        node.parm("smooth_radius").set(9.5)
        self.select(node, st.CUSTOM)
        self.assertAlmostEqual(node.parm("smooth_radius").eval(), 9.5)
        node.parm("seed").set(17)
        self.select(node, "comic_cel")
        self.assertAlmostEqual(node.parm("smooth_radius").eval(), 5.0)
        self.assertEqual(node.parm("seed").eval(), 17)

    def test_cooks_with_nothing_wired(self):
        node = self.make(wired=False)
        for token in st.PRESETS:
            with self.subTest(preset=token):
                self.select(node, token)
                self.cook_all(node)

    def test_mask_input_modulates_effect(self):
        node = self.make()
        node.setInput(7, self.mask_ramp)
        col = self.read_layer(node, 0).reshape(256, 256, 3)
        ref = numpy.frombuffer(
            self.maps[0].layer(0).allBufferElements(), dtype=numpy.float32
        ).reshape(256, 256, 3)
        left_diff = float(numpy.abs(col[:, :100, :] - ref[:, :100, :]).max())
        right_diff = float(numpy.abs(col[:, 156:, :] - ref[:, 156:, :]).mean())
        self.assertLess(left_diff, 1e-4)
        self.assertGreater(right_diff, 0.01)

    def test_bake_cable_matches_separate_wires(self):
        pack = self.net.createNode("cablepack", "test_bake_pack")
        self.addCleanup(pack.destroy)
        wires = (
            ("curvature", self.maps[3]),
            ("occlusion", self.maps[4]),
            ("worldnormal", self.maps[5]),
            ("position", self.maps[6]),
        )
        pack.parm("fields").set(len(wires))
        for idx, (fname, src) in enumerate(wires):
            pack.setInput(idx, src)
            pack.parm(f"fieldname{idx + 1}").set(fname)

        separate = self.make(wired=True)
        cabled = self.make(wired=False)
        # Wire PBR channels + bake cable
        for i in range(3):
            cabled.setInput(i, self.maps[i])
        cabled.setInput(8, pack)

        for token in ("painterly_oil", "stylized_game", "comic_cel"):
            with self.subTest(preset=token):
                self.select(separate, token)
                self.select(cabled, token)
                for out_i in range(4):
                    numpy.testing.assert_allclose(
                        self.read_layer(cabled, out_i),
                        self.read_layer(separate, out_i),
                        atol=1e-4,
                    )

    def test_mesh_input_adjacency_and_seam_padding(self):
        node = self.make(wired=False, with_mesh=True)
        node.setInput(0, self.maps[0])
        node.setInput(3, self.maps[3])
        node.setInput(4, self.maps[4])
        col, rgh, nrm, hgt = self.cook_all(node)
        self.assertGreater(float(col.std()), 0.01)
        # Fit to Position Map should succeed using mesh geometry alone
        node.parm("fit_position").pressButton()
        self.assertAlmostEqual(node.parm("height_min").eval(), 0.0, delta=0.05)
        self.assertAlmostEqual(node.parm("height_max").eval(), 2.0, delta=0.05)
        self.assertAlmostEqual(node.parm("obj_size").eval(), 2.0, delta=0.05)

    def test_fit_position(self):
        node = self.make()
        node.parm("fit_position").pressButton()
        self.assertAlmostEqual(node.parm("height_min").eval(), 0.0, delta=0.02)
        self.assertAlmostEqual(node.parm("height_max").eval(), 1.0, delta=0.02)
        self.assertAlmostEqual(node.parm("obj_size").eval(), 1.0, delta=0.02)
        node.setInput(st.POSITION_INPUT, None)
        with self.assertRaises(hou.NodeError):
            st.fit_position(node)

    def test_resolution_follows_first_wired_input(self):
        node = self.make(wired=False)
        small = self.net.createNode("resample", "small_res")
        self.addCleanup(small.destroy)
        small.setInput(0, self.maps[0])
        small.parm("sizecontrol").set("res")
        small.parm("resolution1").set(64)
        small.parm("resolution2").set(32)
        node.setInput(0, small)
        self.assertEqual(node.layer(0).bufferResolution(), small.layer(0).bufferResolution())


if __name__ == "__main__":
    unittest.main()
