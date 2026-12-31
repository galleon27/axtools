"""AX Stylization HDA checks. Run with hython."""
import os
import sys
import unittest
from unittest import mock

import hou
import numpy

WORKTREE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(WORKTREE, "scripts", "python"))
import ax_stylization as st

HDA = os.path.join(WORKTREE, "otls", "cop_AX_stylization.hdalc")
BRUSHES_HDA = os.path.join(WORKTREE, "otls", "cop_AX_brushes.hdalc")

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
        hou.hda.installFile(os.path.abspath(BRUSHES_HDA), force_use_assets=True)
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
        if out_index == 4:
            limit = max(abs(node.parm("height_scale").eval()), 0.0) * 0.5 + 1e-5
            self.assertGreaterEqual(float(data.min()), -limit)
            self.assertLessEqual(float(data.max()), limit)
        else:
            self.assertGreaterEqual(float(data.min()), -1e-5)
            self.assertLessEqual(float(data.max()), 1.0 + 1e-5)
        return data.reshape(-1, layer.channelCount()).copy()

    def cook_all(self, node):
        col = self.read_layer(node, 0)
        rgh = self.read_layer(node, 2)
        nrm = self.read_layer(node, 3)
        hgt = self.read_layer(node, 4)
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
                uniform_rgh = (
                    node.parm("stroke_rgh_custom").eval() == 1
                    and node.parm("roughness_variation").eval() == 0.0
                    and node.parm("edges_cavities").eval() == 0.0
                )
                if not uniform_rgh:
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
        numpy.testing.assert_allclose(hgt, 0.0, atol=1e-5)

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
        node.parm("strokes_mode").set("multiple")
        heights = []
        fams = node.parm("multiple_strokes_select").parmTemplate().menuItems()
        self.assertEqual(len(fams), 8)
        for fam in fams:
            with self.subTest(family=fam):
                node.parm("multiple_strokes_select").set(fam)
                _, _, _, hgt = self.cook_all(node)
                self.assertGreater(float(hgt.std()), 5e-5)
                heights.append(hgt)
        for i in range(len(heights)):
            for j in range(i + 1, len(heights)):
                self.assertFalse(
                    numpy.allclose(heights[i], heights[j], atol=1e-5),
                    f"Multi families {fams[i]} and {fams[j]} produced identical height maps",
                )

    def test_all_25_single_strokes_cook_and_differ(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.9)
        node.parm("strokes_mode").set("single")
        brushes = node.parm("single_stroke_select").parmTemplate().menuItems()
        self.assertEqual(len(brushes), 25)
        alphas = {}
        for token in brushes:
            with self.subTest(brush=token):
                node.parm("single_stroke_select").set(token)
                a = self.read_inner(node, "brush_strokes", 3)[..., 0]
                self.assertTrue(numpy.isfinite(a).all())
                self.assertGreater(float(a.max()), 0.15)
                alphas[token] = a
        # Sample representative pairs across categories
        for a_tok, b_tok in (("stain", "cut"), ("cloudy", "straight_lines"),
                             ("oil", "tornado"), ("scribble", "droplet")):
            self.assertGreater(
                float(numpy.abs(alphas[a_tok] - alphas[b_tok]).mean()), 0.005,
                f"{a_tok} vs {b_tok} too similar",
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

    def test_fit_position_without_source_warns(self):
        empty = self.make_map("float3", "(float3)(0.0f)")
        names = ("height_min", "height_max", "obj_size", "obj_centerx")
        for source, expected in ((None, "Wire a float position map"), (empty, "is empty")):
            node = self.make()
            node.setInput(st.POSITION_INPUT, source)
            before = [node.parm(name).eval() for name in names]
            with mock.patch.object(st, "_show_warning") as warning:
                node.parm("fit_position").pressButton()  # must not raise
                self.assertFalse(st.fit_position(node))
            self.assertIn(expected, warning.call_args[0][0])
            self.assertEqual([node.parm(name).eval() for name in names], before)

    def test_smoothness_affects_bake_only_output(self):
        pack = self.net.createNode("cablepack", "test_smooth_bake")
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

        node = self.make(wired=False)
        node.setInput(8, pack)

        node.parm("smoothness").set(0.0)
        col0, rgh0, nrm0, hgt0 = self.cook_all(node)

        node.parm("smoothness").set(0.85)
        node.parm("smooth_radius").set(6.0)
        col1, rgh1, nrm1, hgt1 = self.cook_all(node)
        self.assertGreater(float(numpy.abs(col1 - col0).mean()), 0.001)
        self.assertGreater(float(numpy.abs(rgh1 - rgh0).mean()), 1e-4)
        self.assertGreater(float(numpy.abs(nrm1 - nrm0).mean()), 1e-4)
        self.assertGreater(float(numpy.abs(hgt1 - hgt0).mean()), 1e-5)

        node.parm("smooth_radius").set(12.0)
        col2, _, _, _ = self.cook_all(node)
        self.assertGreater(float(numpy.abs(col2 - col1).mean()), 0.001)

    def test_stroke_relief_variation_modulates_height_and_normal(self):
        node = self.make()
        node.parm("stroke_nrm_custom").set(1)
        node.parm("stroke_relief_var").set(0.0)
        _, _, nrm0, hgt0 = self.cook_all(node)
        node.parm("stroke_relief_var").set(1.0)
        _, _, nrm1, hgt1 = self.cook_all(node)
        self.assertFalse(numpy.allclose(hgt0, hgt1, atol=1e-5))
        self.assertFalse(numpy.allclose(nrm0, nrm1, atol=1e-4))

    def test_height_scale_controls_height_output(self):
        node = self.make()
        self.assertAlmostEqual(node.parm("height_scale").eval(), 0.01)
        h_default = self.read_layer(node, 4)
        self.assertGreater(float(h_default.std()), 1e-4)
        self.assertLessEqual(float(numpy.abs(h_default).max()), 0.005 + 1e-5)

        node.parm("height_scale").set(0.05)
        h_scaled = self.read_layer(node, 4)
        numpy.testing.assert_allclose(h_scaled, h_default * 5.0, atol=1e-5)

        node.parm("height_scale").set(0.0)
        h_zero = self.read_layer(node, 4)
        numpy.testing.assert_allclose(h_zero, 0.0, atol=1e-6)

        # Switching presets preserves height_scale
        node.parm("height_scale").set(0.025)
        self.select(node, "impasto_knife")
        self.assertAlmostEqual(node.parm("height_scale").eval(), 0.025)

    def test_cable_output_has_named_pbr_fields(self):
        pack = self.net.createNode("cablepack", "test_cable_bake")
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

        for with_mesh in (False, True):
            with self.subTest(with_mesh=with_mesh):
                node = self.make(wired=False, with_mesh=with_mesh)
                node.setInput(8, pack)
                cu = self.net.createNode("cableunpack", f"test_unpack_{int(with_mesh)}")
                self.addCleanup(cu.destroy)
                cu.setInput(0, node, -1)
                cu.parm("setfields").pressButton()
                fields = [
                    cu.parm(f"fieldname{i}").eval()
                    for i in range(1, cu.parm("fields").eval() + 1)
                ]
                self.assertEqual(
                    fields,
                    [
                        "basecolor", "metalness", "roughness", "normal", "height", "ao",
                        "strokes_mask", "strokes_ws", "strokes_pos",
                        "grunge_mask", "gradient_mask", "baked_lighting",
                        "edges_mask", "cavities_mask",
                    ],
                )

    def test_metalness_input_and_output(self):
        node = self.make()
        met_default = self.read_layer(node, 1)
        self.assertEqual(met_default.shape[1], 1)

        # Wire a varying metalness map into input 10
        node.setInput(st.METALNESS_INPUT, self.maps[1])
        met_wired = self.read_layer(node, 1)
        self.assertGreater(float(met_wired.std()), 0.01)

        # Custom brush metallic override shifts output toward target
        node.parm("stroke_met_custom").set(1)
        node.parm("stroke_metallic").set(0.95)
        node.parm("affect_metallic").set(1.0)
        met_custom = self.read_layer(node, 1)
        self.assertGreater(float(met_custom.mean()), float(met_wired.mean()) + 0.05)

    def test_custom_brush_stamp_input(self):
        # Create a 64x64 circular dot stamp
        stamp = self.net.createNode("opencl", "test_stamp")
        self.addCleanup(stamp.destroy)
        stamp.parm("kernelcode").set(
            "#bind layer src? val=0\n#bind layer !&dst float\n@KERNEL {\n"
            "float2 u = (convert_float2(@ixy) + 0.5f) / convert_float2(@res) - (float2)(0.5f);\n"
            "@dst.set(smoothstep(0.45f, 0.25f, length(u))); }\n"
        )
        stamp.parm("inputs").set(1)
        stamp.parm("input1_name").set("src")
        stamp.parm("input1_type").set("float")
        small = self.net.createNode("resample", "stamp_res")
        self.addCleanup(small.destroy)
        small.setInput(0, self.maps[1])
        small.parm("sizecontrol").set("res")
        small.parm("resolution1").set(64)
        small.parm("resolution2").set(64)
        stamp.setInput(0, small)
        stamp.parm("output1_name").set("dst")
        stamp.parm("output1_type").set("float")

        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.9)
        node.parm("strokes_mode").set("custom")
        # Without stamp wired, falls back gracefully without errors
        h_fallback = self.read_layer(node, 4)
        self.assertGreater(float(h_fallback.std()), 1e-4)

        # With stamp wired, uses the custom stamp
        node.setInput(st.STAMP_INPUT, stamp)
        h_stamp = self.read_layer(node, 4)
        self.assertGreater(float(h_stamp.std()), 1e-4)
        self.assertFalse(numpy.allclose(h_fallback, h_stamp, atol=1e-5))

    def test_brush_stroke_effects_custom_color_roughness_normal_blend(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.9)
        col0, rgh0, nrm0, _ = self.cook_all(node)

        node.parm("stroke_color_custom").set(1)
        node.parm("stroke_color_opacity").set(0.85)
        node.parmTuple("stroke_color").set((0.95, 0.10, 0.10))
        node.parm("stroke_color_rand").set(0.0)
        node.parm("stroke_rgh_custom").set(1)
        node.parm("stroke_roughness").set(0.95)
        node.parm("stroke_nrm_custom").set(1)
        node.parm("stroke_nrm_blend").set("replace")
        col1, rgh1, nrm1, _ = self.cook_all(node)
        self.assertGreater(float((col1[:, 0] - col0[:, 0]).mean()), 0.05)
        self.assertGreater(float((rgh1 - rgh0).mean()), 0.05)
        self.assertFalse(numpy.allclose(nrm0, nrm1, atol=1e-4))

        # Color Random varies custom color across strokes
        node.parm("stroke_color_rand").set(1.0)
        col_rand = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(col_rand - col1).mean()), 0.01)

        # Weighted Average and Alpha Blend both cook and differ from Replace
        node.parm("stroke_nrm_blend").set("weighted")
        nrm_w = self.read_layer(node, 3)
        node.parm("stroke_nrm_blend").set("alpha_blend")
        nrm_a = self.read_layer(node, 3)
        self.assertFalse(numpy.allclose(nrm_w, nrm1, atol=1e-4))
        self.assertFalse(numpy.allclose(nrm_a, nrm1, atol=1e-4))

    def test_per_channel_smoothness_and_ao(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("smoothness").set(1.0)
        node.parm("smooth_radius").set(8.0)
        node.parm("smooth_color").set(0.0)
        node.parm("smooth_roughness").set(0.0)
        node.parm("smooth_normal").set(0.0)
        node.parm("smooth_height").set(0.0)
        col_off, rgh_off, _, _ = self.cook_all(node)

        node.parm("smooth_color").set(1.0)
        col_on, rgh_still_off, _, _ = self.cook_all(node)
        self.assertGreater(float(numpy.abs(col_on - col_off).mean()), 0.005)
        numpy.testing.assert_allclose(rgh_still_off, rgh_off, atol=1e-5)

        node.parm("smooth_roughness").set(1.0)
        _, rgh_on, _, _ = self.cook_all(node)
        self.assertGreater(float(numpy.abs(rgh_on - rgh_off).mean()), 0.002)

    def test_colorize_override_and_all_grunge_patterns(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("colorize").set(1.0)
        node.parm("colorize_sat").set(0.0)
        node.parm("colorize_contrast").set(0.0)
        node.parm("warm_cool_shift").set(0.0)
        node.parm("grunge_opacity").set(0.0)

        # Base color override
        node.parm("colorize_color_opacity").set(1.0)
        node.parmTuple("colorize_color").set((0.2, 0.7, 0.4))
        c_ovr = self.read_layer(node, 0)
        numpy.testing.assert_allclose(c_ovr.mean(axis=0), (0.2, 0.7, 0.4), atol=0.02)

        # Grunge None leaves color untouched
        node.parm("grunge_opacity").set(0.85)
        node.parmTuple("grunge_color").set((0.9, 0.2, 0.1))
        node.parm("grunge_variation").set("none")
        numpy.testing.assert_allclose(self.read_layer(node, 0), c_ovr, atol=1e-4)

        # Representative brush-stamp grunges + 3D procedural patterns cook and differ
        patterns = []
        for pat in ("stain", "cloudy", "hatched", "straight_waves",
                    "canvas_weave", "vertical_wash", "fine_scratches"):
            with self.subTest(pattern=pat):
                node.parm("grunge_variation").set(pat)
                out = self.read_layer(node, 0)
                self.assertGreater(float(out.std()), 0.005)
                patterns.append(out)
        for i in range(len(patterns)):
            for j in range(i + 1, len(patterns)):
                self.assertFalse(
                    numpy.allclose(patterns[i], patterns[j], atol=1e-3),
                    f"Grunge patterns {i} and {j} produced identical outputs",
                )

    def test_gradient_modes_rotation_invert_offset_contrast(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("gradient").set(1.0)

        for mode in (0, 1, 2):
            with self.subTest(grad_mode=mode):
                node.parm("grad_mode").set(mode)
                c0 = self.read_layer(node, 0)
                node.parm("grad_invert").set(1)
                c_inv = self.read_layer(node, 0)
                node.parm("grad_invert").set(0)
                self.assertGreater(float(numpy.abs(c_inv - c0).mean()), 0.005)

        node.parm("grad_mode").set(1)
        c_base = self.read_layer(node, 0)
        node.parm("grad_rot_v").set(60.0)
        node.parm("grad_rot_h").set(45.0)
        c_rot = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_rot - c_base).mean()), 0.005)

        node.parm("grad_offset").set(0.35)
        node.parm("grad_contrast").set(0.75)
        c_oc = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_oc - c_rot).mean()), 0.005)

    def test_baked_lighting_strokes_contrast_and_sharpen(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.8)
        node.parm("baked_lighting").set(0.9)
        node.parm("light_brush_strokes").set(0.0)
        node.parm("light_contrast").set(0.0)
        node.parm("color_sharpen").set(0.0)
        node.parm("surface_sharpen").set(0.0)
        c0 = self.read_layer(node, 0)

        node.parm("light_brush_strokes").set(1.0)
        c_bs = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_bs - c0).mean()), 0.002)

        node.parm("light_contrast").set(0.85)
        c_lc = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_lc - c_bs).mean()), 0.005)

        # Color/Surface Sharpen are gated by Edges and Cavities (matching Substance Painter)
        node.parm("color_sharpen").set(0.8)
        node.parm("surface_sharpen").set(0.8)
        c_no_ec = self.read_layer(node, 0)
        numpy.testing.assert_allclose(c_no_ec, c_lc, atol=1e-5)

        # Enabling edges_cavities with ec_mode=none applies sharpen even with baked_lighting=0
        node.parm("baked_lighting").set(0.0)
        node.parm("edges_cavities").set(1.0)
        node.parm("ec_mode").set("none")
        node.parm("color_sharpen").set(0.0)
        node.parm("surface_sharpen").set(0.0)
        c_unsharp = self.read_layer(node, 0)
        node.parm("color_sharpen").set(0.8)
        node.parm("surface_sharpen").set(0.8)
        c_sharp = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_sharp - c_unsharp).mean()), 0.005)

    def test_edges_cavities_independent_spread_and_stroke_breakup(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.8)
        node.parm("edges_cavities").set(0.9)
        node.parm("ec_mode").set("cavities")
        node.parm("cavity_spread").set(0.0)
        node.parm("cavity_stroke_breakup").set(0.0)
        c0 = self.read_layer(node, 0)

        node.parm("cavity_spread").set(1.0)
        c_sp = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_sp - c0).mean()), 0.0005)

        node.parm("cavity_stroke_breakup").set(1.0)
        c_br = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_br - c_sp).mean()), 0.002)

    def test_display_helpers_all_modes(self):
        node = self.make()
        final_col = self.read_layer(node, 0)
        helpers = {}
        for mode in range(1, 10):
            with self.subTest(display_helper=mode):
                node.parm("display_helper").set(mode)
                helper = self.read_layer(node, 0)
                self.assertFalse(numpy.allclose(helper, final_col, atol=1e-3))
                helpers[mode] = helper
        # World Space (2) and Position/ID (3) helpers are distinct RGB fields
        self.assertGreater(float(numpy.abs(helpers[2] - helpers[3]).mean()), 0.02)
        # Resetting presets leaves display_helper untouched (outside SPECS)
        node.parm("display_helper").set(2)
        self.select(node, "comic_cel")
        self.assertEqual(node.parm("display_helper").eval(), 2)

    def test_height_input_and_ao_output(self):
        node = self.make()
        self.zero_all_modules(node)
        # AO output (index 5) starts from input AO and smooths when smoothness > 0
        ao0 = self.read_layer(node, 5)
        self.assertEqual(ao0.shape[1], 1)
        node.parm("smoothness").set(1.0)
        node.parm("smooth_ao").set(1.0)
        node.parm("smooth_radius").set(8.0)
        ao_sm = self.read_layer(node, 5)
        self.assertGreater(float(numpy.abs(ao_sm - ao0).mean()), 0.002)

        # Height input (index 12) flows into height output (index 4)
        self.zero_all_modules(node)
        h_unwired = self.read_layer(node, 4)
        numpy.testing.assert_allclose(h_unwired, 0.0, atol=1e-5)
        node.setInput(st.HEIGHT_INPUT, self.maps[1])
        h_wired = self.read_layer(node, 4)
        self.assertGreater(float(h_wired.std()), 1e-4)

    def test_planar_faceting_impasto_and_substance_lighting(self):
        # 1. Impasto Emboss is cleanly separated from planar normal faceting:
        #    on a flat face (constant world normal), impasto=0 leaves normal flat,
        #    while impasto>0 adds embossed relief.
        node = self.make(wired=False)
        node.setInput(0, self.make_map("float3", "(float3)(0.5f)"))
        node.setInput(5, self.make_map("float3", "(float3)(0.0f, 0.0f, 1.0f)"))
        node.setInput(6, self.make_map("float3", "(float3)(u.x, u.y, 0.0f)"))
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(1.0)
        node.parm("stroke_relief").set(1.0)
        node.parm("impasto_strength").set(0.0)
        n_flat = self.read_layer(node, 3)
        self.assertLess(float(n_flat.std(axis=0).max()), 0.01)

        node.parm("impasto_strength").set(0.8)
        n_imp = self.read_layer(node, 3)
        self.assertGreater(float(n_imp.std(axis=0).max()), 0.02)

        # 2. Substance Baked Lighting with diffuse=0 and specular=0 preserves Base Color
        #    (no forced dark shadows), and specular>0 adds sheen.
        node2 = self.make()
        self.zero_all_modules(node2)
        node2.parm("baked_lighting").set(1.0)
        node2.parm("lighting_blend_mode").set("substance")
        node2.parm("light_intensity").set(0.0)
        node2.parm("spec_intensity").set(0.0)
        node2.parm("ao_shadow_strength").set(0.0)
        c_zero = self.read_layer(node2, 0)
        ref = numpy.frombuffer(
            self.maps[0].layer(0).allBufferElements(), dtype=numpy.float32
        ).reshape(-1, 3)
        numpy.testing.assert_allclose(c_zero, ref, atol=1e-3)

        node2.parm("spec_intensity").set(1.0)
        node2.parmTuple("spec_color").set((0.4, 0.5, 0.6))
        c_spec = self.read_layer(node2, 0)
        self.assertGreater(float((c_spec - c_zero).mean()), 0.002)
        self.assertGreater(float((c_spec - c_zero).max()), 0.03)

    def test_randomize_button_changes_style_and_preserves_calibration(self):
        node = self.make()
        node.parm("height_min").set(-0.25)
        node.parm("height_max").set(1.75)
        node.parm("obj_size").set(2.5)
        node.parm("height_scale").set(0.03)
        node.parm("display_helper").set(0)
        col_before = self.read_layer(node, 0)

        node.parm("randomize").pressButton()
        self.assertEqual(node.parm("operation").evalAsString(), st.CUSTOM)
        # Calibration and scene parms stay untouched
        self.assertAlmostEqual(node.parm("height_min").eval(), -0.25)
        self.assertAlmostEqual(node.parm("height_max").eval(), 1.75)
        self.assertAlmostEqual(node.parm("obj_size").eval(), 2.5)
        self.assertAlmostEqual(node.parm("height_scale").eval(), 0.03)
        self.assertEqual(node.parm("display_helper").eval(), 0)

        col_r1, _, _, _ = self.cook_all(node)
        self.assertFalse(numpy.allclose(col_r1, col_before, atol=1e-3))

        # Second randomize click produces another valid distinct look
        st.randomize(node, seed=123)
        col_r2, _, _, _ = self.cook_all(node)
        st.randomize(node, seed=456)
        col_r3, _, _, _ = self.cook_all(node)
        self.assertFalse(numpy.allclose(col_r2, col_r3, atol=1e-3))

    def test_smoothness_parms_visibly_change_output(self):
        # Verify smoothness, radius, anisotropy, sharpness and preserve_detail
        # each produce measurable differences (including at larger radii).
        node = self.make()
        self.zero_all_modules(node)
        node.parm("smoothness").set(1.0)
        node.parm("smooth_preserve_detail").set(0.0)

        node.parm("smooth_radius").set(2.0)
        r2 = self.read_layer(node, 0)
        node.parm("smooth_radius").set(6.0)
        r6 = self.read_layer(node, 0)
        node.parm("smooth_radius").set(12.0)
        r12 = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(r6 - r2).mean()), 0.005)
        self.assertGreater(float(numpy.abs(r12 - r6).mean()), 0.003)

        node.parm("smooth_radius").set(8.0)
        node.parm("smooth_anisotropy").set(0.0)
        a0 = self.read_layer(node, 0)
        node.parm("smooth_anisotropy").set(1.0)
        a1 = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(a1 - a0).mean()), 0.003)

        node.parm("smooth_sharpness").set(1.0)
        q1 = self.read_layer(node, 0)
        node.parm("smooth_sharpness").set(14.0)
        q14 = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(q14 - q1).mean()), 0.005)

        node.parm("smooth_preserve_detail").set(1.0)
        pd1 = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(pd1 - q14).mean()), 0.005)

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

    # --- Regressions: stroke direction, UV independence, mesh borders, gradient center

    def make_map(self, kind, expr):
        """A map COP evaluating an OpenCL expression of the 0-1 coordinate `u`."""
        node = self.net.copyItems([self.maps[0]])[0]
        self.addCleanup(node.destroy)
        node.parm("kernelcode").set(
            "#bind layer src? val=0\n#bind layer !&dst %s\n@KERNEL {\n"
            "float2 u = (convert_float2(@ixy) + 0.5f) / convert_float2(@res);\n"
            "@dst.set(%s); }\n" % (kind, expr)
        )
        node.parm("output1_type").set(kind)
        return node

    def read_inner(self, node, name, out_index=0):
        """Output of a node inside the HDA as a (rows, columns, channels) array."""
        inner = node.node(name)
        layer = inner.layer(out_index)
        self.assertEqual(inner.errors(), ())
        width, height = layer.bufferResolution()
        data = numpy.frombuffer(layer.allBufferElements(), dtype=numpy.float32)
        return data.reshape(height, width, -1).copy()

    def test_follow_surface_matches_on_opposite_faces(self):
        position = self.make_map("float3", "(float3)(u.x, u.y, 0.0001f)")
        for follow in (0.25, 0.75, 1.0):
            heights = []
            for sign in ("1.0f", "-1.0f"):
                node = self.make(wired=False)
                node.setInput(5, self.make_map("float3", "(float3)(0.0f, 0.0f, %s)" % sign))
                node.setInput(6, position)
                node.parm("strokes_follow_surface").set(follow)
                heights.append(self.read_inner(node, "brush_strokes", 1))
            self.assertGreater(float(heights[0].std()), 0.01)
            self.assertLess(float(numpy.abs(heights[0] - heights[1]).mean()), 1e-3,
                            f"follow={follow}")

    def test_strokes_do_not_depend_on_uv_rotation(self):
        # The same colored plane, unwrapped twice with the UVs turned 90 degrees.
        color = "(float3)(0.5f + 0.4f * sin(40.0f * (%s)))"
        layouts = (
            ("(float3)(u.x, u.y, 0.0001f)", color % "u.x + 0.5f * u.y"),
            ("(float3)(1.0f - u.y, u.x, 0.0001f)", color % "1.0f - u.y + 0.5f * u.x"),
        )
        normal = self.make_map("float3", "(float3)(0.0f, 0.0f, 1.0f)")
        heights = []
        for position, basecolor in layouts:
            node = self.make(wired=False)
            node.setInput(0, self.make_map("float3", basecolor))
            node.setInput(5, normal)
            node.setInput(6, self.make_map("float3", position))
            node.parm("strokes_follow_surface").set(0.75)
            heights.append(self.read_inner(node, "brush_strokes", 1)[..., 0])
        realigned = heights[1].T[:, ::-1]
        self.assertGreater(float(heights[0].std()), 0.01)
        self.assertLess(float(numpy.abs(heights[0] - realigned).mean()), 2e-3)

    def test_mesh_only_excludes_texels_off_the_islands(self):
        node = self.make(wired=False, with_mesh=True)
        on_mesh = self.read_inner(node, "mesh_mask")[..., 0] > 0.5
        self.assertTrue(on_mesh.any() and not on_mesh.all())
        inside = self.read_inner(node, "prep", 5)[..., 3]
        numpy.testing.assert_array_equal(inside > 0.5, on_mesh)
        self.assertEqual(float(self.read_inner(node, "brush_strokes", 3)[..., 0][~on_mesh].max()), 0.0)
        # Without a mesh or position map the whole image is still surface.
        flat = self.make(wired=False)
        self.assertTrue((self.read_inner(flat, "prep", 5)[..., 3] > 0.5).all())

    def test_tilted_gradient_is_centered_on_the_model(self):
        def gradient(node):
            node.parm("display_helper").set("gradient")
            node.parm("grad_rot_h").set(90.0)
            node.parm("grad_rot_v").set(90.0)
            return self.read_inner(node, "color_light_edge", 2)[..., 0]

        moved = self.make(wired=False)
        moved.setInput(6, self.make_map("float3", "(float3)(u.x + 5.0f, u.y, 3.0f)"))
        moved.parm("fit_position").pressButton()
        for value, expected in zip(moved.parmTuple("obj_center").eval(), (5.5, 0.5, 3.0)):
            self.assertAlmostEqual(value, expected, delta=0.02)
        for ramp in (gradient(moved), gradient(self.make(wired=False))):
            columns = ramp.mean(axis=0)
            self.assertLess(float(columns[0]), 0.02)
            self.assertAlmostEqual(float(columns[len(columns) // 2]), 0.5, delta=0.02)
            self.assertGreater(float(columns[-1]), 0.98)

    def test_color_only_strokes_vary_in_both_directions(self):
        for up_axis in ("y", "z"):
            node = self.make(wired=False)
            node.setInput(0, self.make_map("float3", "(float3)(0.5f, 0.4f, 0.3f)"))
            node.parm("up_axis").set(up_axis)
            height = self.read_inner(node, "brush_strokes", 1)[..., 0]
            along_v = float(numpy.abs(numpy.diff(height, axis=0)).mean())
            along_u = float(numpy.abs(numpy.diff(height, axis=1)).mean())
            self.assertGreater(along_v, 0.25 * along_u, f"up_axis={up_axis}")
            self.assertGreater(along_u, 0.25 * along_v, f"up_axis={up_axis}")

    def assert_varies_both_ways(self, image, message):
        along_v = float(numpy.abs(numpy.diff(image, axis=0)).mean())
        along_u = float(numpy.abs(numpy.diff(image, axis=1)).mean())
        self.assertGreater(along_v, 0.2 * along_u, message)
        self.assertGreater(along_u, 0.2 * along_v, message)

    def test_position_only_strokes_vary_in_both_directions(self):
        for label, expr in (("facing Z", "(float3)(u.x, u.y, 0.0001f)"),
                            ("facing X", "(float3)(0.0001f, u.y, 1.0f - u.x)"),
                            ("facing Y", "(float3)(u.x, 0.0001f, 1.0f - u.y)")):
            node = self.make(wired=False)
            node.setInput(6, self.make_map("float3", expr))
            self.assert_varies_both_ways(self.read_inner(node, "brush_strokes", 1)[..., 0], label)

    def test_normal_only_strokes_and_weave_vary_in_both_directions(self):
        for normal in ("1.0f, 0.0f, 0.0f", "0.0f, 1.0f, 0.0f"):
            node = self.make(wired=False)
            node.setInput(5, self.make_map("float3", "(float3)(%s)" % normal))
            self.assert_varies_both_ways(self.read_inner(node, "brush_strokes", 1)[..., 0], normal)
            node.parm("grunge_variation").set("canvas_weave")
            node.parm("display_helper").set("grunge")
            self.assert_varies_both_ways(
                self.read_inner(node, "color_light_edge", 2)[..., 0], "weave " + normal)

    def test_normal_derived_from_position(self):
        # Two abutting islands: a wavy wall facing Z and a flat wall facing X.
        node = self.make(wired=False)
        node.setInput(6, self.make_map(
            "float3", "u.x < 0.5f ? (float3)(u.x, u.y, 2.0f + 0.1f * sin(12.0f * u.x)) "
                      ": (float3)(7.0f, u.y, 3.0f - u.x)"))
        found = self.read_inner(node, "resolve_normal")
        size = found.shape[1]
        u = (numpy.arange(size) + 0.5) / size
        slope = 1.2 * numpy.cos(12.0 * u)
        wavy = numpy.stack([-slope, 0 * u, 1 + 0 * u], -1)
        wavy /= numpy.linalg.norm(wavy, axis=-1, keepdims=True)
        expected = numpy.where((u < 0.5)[:, None], wavy, (1.0, 0.0, 0.0))
        self.assertGreater(float((found * expected[None]).sum(-1).min()), 0.999)

    def test_wired_normal_is_not_replaced(self):
        node = self.make()
        numpy.testing.assert_array_equal(self.read_inner(node, "resolve_normal"),
                                         self.read_inner(node, "prep", 4))

    def test_long_strokes_are_not_cut_at_cell_borders(self):
        node = self.make(wired=False)
        node.parmTuple("strokes_size").set((3.5, 0.45))
        for name, value in (("strokes_scale", 1.0), ("strokes_rotation", 0.0),
                            ("strokes_rot_rand", 0.0), ("projection_hardness", 0.0),
                            ("strokes_follow_surface", 0.0), ("brush_strokes", 1.0)):
            node.parm(name).set(value)
        height = self.read_inner(node, "brush_strokes", 1)[..., 0]
        jumps = numpy.abs(numpy.diff(height, axis=1)).mean(axis=0)
        # Six stroke cells across the image, across strata offsets.
        x = (numpy.arange(height.shape[1]) + 0.5) / height.shape[1] * 6.0
        border = numpy.zeros(len(jumps), bool)
        for offset in (0.0, 0.47, 0.73):
            cells = numpy.floor(x + offset)
            border |= cells[1:] != cells[:-1]
        self.assertLess(float(jumps[border].mean()), 1.6 * float(jumps[~border].mean()))

    def test_non_metals_stay_non_metal(self):
        node = self.make(wired=False)
        node.parm("metallic_variation").set(1.0)
        self.assertEqual(float(self.read_layer(node, 1).max()), 0.0)
        node.setInput(st.METALNESS_INPUT, self.make_map("float", "0.5f"))
        self.assertGreater(float(self.read_layer(node, 1).std()), 0.005)

    def test_one_color_gradient_starts_at_the_bottom(self):
        node = self.make(wired=False)
        node.setInput(0, self.make_map("float3", "(float3)(1.0f)"))
        self.zero_all_modules(node)
        node.parm("gradient").set(1.0)
        node.parm("grad_mode").set("one_color")
        node.parm("grad_low_blend").set("mix")
        node.parm("grad_low_opacity").set(1.0)
        node.parmTuple("grad_low_col").set((0.0, 0.0, 0.0))
        rows = self.read_inner(node, "color_light_edge")[..., 0].mean(axis=1)
        self.assertLess(float(rows[0]), 0.02)
        self.assertGreater(float(rows[-1]), 0.98)

    def test_smoothing_keeps_normals_across_rotated_uv_seam(self):
        # Right island's UVs, and world +X as seen in that island's own frame.
        self.check_seam_normals("0.75 - 0.35 * @P.y, 0.325 + 0.35 * @P.x", (0.0, 0.6, 0.8))

    def test_smoothing_keeps_normals_across_half_turn_uv_seam(self):
        self.check_seam_normals("0.925 - 0.35 * @P.x, 0.5 - 0.35 * @P.y", (-0.6, 0.0, 0.8))

    def check_seam_normals(self, right_uv, right_normal):
        # Two quads sharing an edge, with the right one's UVs turned.
        grid = self.geo.createNode("grid")
        self.addCleanup(grid.destroy)
        grid.parm("orient").set("xy")
        grid.parmTuple("size").set((2.0, 1.0))
        grid.parm("rows").set(2)
        grid.parm("cols").set(3)
        unwrap = self.geo.createNode("attribwrangle")
        self.addCleanup(unwrap.destroy)
        unwrap.setInput(0, grid)
        unwrap.parm("class").set("vertex")
        unwrap.parm("snippet").set(
            "v@uv = @primnum == 0 ? set(0.1 + 0.35 * (@P.x + 1), 0.5 + 0.35 * @P.y, 0)"
            " : set(%s, 0);" % right_uv)
        source = self.net.createNode("sopimport")
        self.addCleanup(source.destroy)
        source.parm("usesoppath").set(1)
        source.parm("soppath").set(unwrap.path())
        # One constant lean toward world +X, written in each island's own frame.
        node = self.make(wired=False)
        node.setInput(0, self.make_map("float3", "(float3)(0.5f)"))
        node.setInput(2, self.make_map(
            "float3", "(u.x < 0.5f ? (float3)(0.6f, 0.0f, 0.8f) : (float3)(%s)) * 0.5f + 0.5f"
            % ", ".join("%.1ff" % v for v in right_normal)))
        node.setInput(st.MESH_INPUT, source)
        self.zero_all_modules(node)
        for name, value in (("smoothness", 1.0), ("smooth_normal", 1.0), ("smooth_radius", 12.0)):
            node.parm(name).set(value)
        found = self.read_inner(node, "smoothness", 2)
        on_mesh = self.read_inner(node, "mesh_mask")[..., 0] > 0.5
        left = numpy.zeros_like(on_mesh)
        left[:, :on_mesh.shape[1] // 2] = True
        self.assertTrue((on_mesh & left).any() and (on_mesh & ~left).any())
        expected = numpy.where(left[..., None], (0.6, 0.0, 0.8), right_normal)
        match = (found * expected).sum(-1)
        # Past an island corner there is no surface to sample, so allow a small
        # error within 3 pixels of one. Everywhere else, seam included, must match.
        corner = numpy.zeros_like(on_mesh)
        for side in (on_mesh & left, on_mesh & ~left):
            rows, cols = numpy.nonzero(side)
            for row in (rows.min(), rows.max()):
                for col in (cols.min(), cols.max()):
                    corner[max(row - 3, 0):row + 4, max(col - 3, 0):col + 4] = True
        self.assertGreater(float(match[on_mesh & ~corner].min()), 0.999)
        self.assertGreater(float(match[on_mesh].min()), 0.98)

    def make_flat_strokes(self, base=None, normal=None, world_normal=None, curvature=None):
        """Strokes only, on a flat Z-facing plane, with all per-stroke jitter off."""
        node = self.make(wired=False)
        node.setInput(0, base or self.make_map("float3", "(float3)(0.5f)"))
        if normal is not None:
            node.setInput(2, normal)
        if curvature is not None:
            node.setInput(3, curvature)
        node.setInput(5, world_normal or self.make_map("float3", "(float3)(0.0f, 0.0f, 1.0f)"))
        node.setInput(6, self.make_map("float3", "(float3)(u.x + 0.001f, u.y + 0.001f, 0.0f)"))
        self.zero_all_modules(node)
        for name in ("stroke_color_var", "stroke_val_var", "impasto_strength",
                     "stroke_nrm_custom", "strokes_scale_rand"):
            node.parm(name).set(0)
        for name in ("brush_strokes", "strokes_amount", "affect_normal"):
            node.parm(name).set(1.0)
        return node

    BUMPS = ("normalize((float3)(0.5f * sin(u.x * 200.0f), "
             "0.5f * cos(u.y * 200.0f), 1.0f)) * 0.5f + 0.5f")

    def test_large_strokes_take_one_color_sample(self):
        ramp = self.make_map("float3", "(float3)(u.x, u.y, 0.5f)")
        node = self.make_flat_strokes(base=ramp)
        node.parm("projection_hardness").set(1.0)
        node.parm("strokes_non_uniform").set(0)
        flat = {}
        for scale in (0.75, 3.0):
            node.parm("strokes_scale").set(scale)
            red = self.read_layer(node, 0)[:, 0].reshape(256, 256)
            flat[scale] = float((numpy.abs(numpy.diff(red, axis=1)) * 256 < 0.1).mean())
        self.assertGreater(flat[0.75], 0.9 * flat[3.0])

    def test_replace_keeps_base_normal_between_strokes(self):
        bumps = self.make_map("float3", self.BUMPS)
        node = self.make_flat_strokes(normal=bumps)
        node.parm("strokes_amount").set(0.1)
        node.parm("stroke_nrm_custom").set(1)
        node.parm("stroke_nrm_blend").set("replace")
        node.parm("stroke_relief").set(0.5)
        out = self.read_layer(node, 3)
        node.parm("display_helper").set("strokes")
        alpha = self.read_layer(node, 0)[:, 0]
        base = self.read_layer(bumps, 0)
        gaps, paint = alpha < 1e-4, alpha > 0.99
        self.assertTrue(gaps.any() and paint.any())
        numpy.testing.assert_allclose(out[gaps], base[gaps], atol=1e-3)
        self.assertLess(float(out[paint][:, :2].std()), 0.02)

    def test_normal_strength_is_linear(self):
        curved = self.make_map("float3", "normalize((float3)(0.7f * sin(u.x * 12.0f), "
                                         "0.7f * cos(u.y * 12.0f), 1.0f))")
        for name in ("stroke_relief", "brush_strokes"):
            node = self.make_flat_strokes(world_normal=curved)
            node.parm("stroke_relief").set(1.0)
            change = []
            for value in (0.5, 1.0):
                node.parm(name).set(value)
                normal = self.read_layer(node, 3) - numpy.array([0.5, 0.5, 1.0])
                change.append(float(numpy.abs(normal).mean()))
            self.assertAlmostEqual(change[0] / change[1], 0.5, delta=0.08, msg=name)

    def test_impasto_keeps_base_normal_detail(self):
        node = self.make_flat_strokes(normal=self.make_map("float3", self.BUMPS))
        node.parm("stroke_relief").set(0.0)
        before = float(self.read_layer(node, 3)[:, :2].std())
        node.parm("impasto_strength").set(0.5)
        self.assertGreater(float(self.read_layer(node, 3)[:, :2].std()), 0.98 * before)

    def test_breakup_ignored_without_strokes(self):
        for off in ("brush_strokes", "strokes_amount"):
            for mode, breakup, curvature in (
                ("edges", "ec_stroke_breakup", "0.9f"),
                ("cavities", "cavity_stroke_breakup", "0.1f"),
            ):
                node = self.make_flat_strokes(curvature=self.make_map("float", curvature))
                node.parm(off).set(0.0)
                node.parm("edges_cavities").set(1.0)
                node.parm("ec_mode").set(mode)
                node.parm("display_helper").set(mode)
                node.parm(breakup).set(0.0)
                without = self.read_layer(node, 0)
                self.assertGreater(float(without.mean()), 0.1)
                node.parm(breakup).set(1.0)
                numpy.testing.assert_allclose(self.read_layer(node, 0), without, atol=1e-5)

    def test_sparse_strokes_are_not_darker(self):
        node = self.make_flat_strokes()
        node.parm("strokes_scale").set(4.0)
        node.parm("strokes_amount").set(0.15)
        node.parm("stroke_val_var").set(1.0)
        value = self.read_layer(node, 0)[:, 0]
        node.parm("display_helper").set("strokes")
        painted = self.read_layer(node, 0)[:, 0] > 0.9
        self.assertAlmostEqual(float(value[painted].mean()), 0.5, delta=0.03)

    def test_grunge_pattern_scale_works_over_its_whole_range(self):
        node = self.make_flat_strokes()
        node.parm("brush_strokes").set(0.0)
        node.parm("colorize").set(1.0)
        node.parm("grunge_variation").set("strokes")
        node.parm("grunge_tiling").set(4.0)
        node.parm("display_helper").set("grunge")
        detail = {}
        for scale in (0.1, 0.2, 2.0, 4.0, 8.0):
            node.parm("grunge_scale").set(scale)
            mask = self.read_layer(node, 0)[:, 0].reshape(256, 256)
            self.assertLess(float(mask.mean()), 0.9)
            detail[scale] = float(numpy.abs(numpy.diff(mask, axis=1)).mean())
        # Tiny stamps get sparser; stamps past the old limit keep growing, so detail drops.
        self.assertLess(detail[0.1], 0.8 * detail[0.2])
        self.assertLess(detail[4.0], 0.8 * detail[2.0])
        self.assertLess(detail[8.0], 0.9 * detail[4.0])

    def test_custom_input_without_stamp_warns(self):
        node = self.make()
        single = node.parm("single_stroke_select")

        def state():
            self.read_layer(node, 0)
            node.updateParmStates()
            return any("No stamp wired" in w for w in node.warnings()), single.isDisabled()

        node.parm("strokes_mode").set("custom")
        self.assertEqual(state(), (True, False))
        node.setInput(st.STAMP_INPUT, self.maps[1])
        self.assertEqual(state(), (False, True))
        node.setInput(st.STAMP_INPUT, None)
        self.assertEqual(state(), (True, False))
        node.parm("strokes_mode").set("multiple")
        self.assertEqual(state(), (False, True))

    def test_unused_parms_are_disabled(self):
        node = self.make(wired=False)
        for name, value, target, disabled in (
            ("strokes_mode", "multiple", "single_stroke_select", True),
            ("strokes_mode", "multiple", "multiple_strokes_select", False),
            ("strokes_mode", "single", "multiple_strokes_select", True),
            ("strokes_mode", "single", "single_stroke_select", False),
            ("stroke_color_custom", 0, "stroke_colorr", True),
            ("stroke_color_custom", 0, "stroke_color_rand", True),
            ("stroke_color_custom", 1, "stroke_colorr", False),
            ("stroke_color_custom", 1, "stroke_color_rand", False),
            ("stroke_nrm_custom", 0, "stroke_relief_var", True),
            ("stroke_nrm_custom", 0, "stroke_nrm_blend", True),
            ("stroke_nrm_custom", 1, "stroke_nrm_blend", False),
            ("grunge_variation", "none", "grunge_opacity", True),
            ("grunge_variation", "cloudy", "grunge_opacity", False),
            ("grad_mode", "three_stops", "grad_low_opacity", True),
            ("grad_mode", "three_stops", "grad_mid_pos", False),
            ("grad_mode", "one_color", "grad_low_opacity", False),
            ("grad_mode", "one_color", "grad_high_colr", True),
            ("grad_mode", "two_colors", "grad_high_blend", False),
            ("grad_rot_v", 0.0, "grad_rot_h", True),
            ("grad_rot_v", 30.0, "grad_rot_h", False),
            ("ec_mode", "none", "edge_intensity", True),
            ("ec_mode", "none", "cavity_intensity", True),
            ("ec_mode", "cavities", "edge_intensity", True),
            ("ec_mode", "both", "edge_intensity", False),
            ("ec_mode", "edges", "cavity_spread", True),
            ("lighting_blend_mode", "overlay", "shadow_colorr", True),
            ("lighting_blend_mode", "lit", "shadow_colorr", False),
            ("colorize_color_opacity", 0.0, "colorize_colorr", True),
            ("colorize_color_opacity", 0.5, "colorize_colorr", False),
            ("lighting_blend_mode", "substance", "sky_colorr", True),
            ("lighting_blend_mode", "substance", "ground_colorr", True),
            ("lighting_blend_mode", "substance", "ambient_intensity", True),
            ("lighting_blend_mode", "lit", "sky_colorr", False),
            ("lighting_blend_mode", "lit", "ground_colorr", False),
            ("lighting_blend_mode", "lit", "ambient_intensity", False),
        ):
            node.parm(name).set(value)
            node.updateParmStates()
            self.assertEqual(node.parm(target).isDisabled(), disabled, f"{name}={value}: {target}")

    def test_all_folders_are_collapsible(self):
        node = self.make(wired=False)
        folders = []

        def collect(entries):
            for entry in entries:
                if entry.type() == hou.parmTemplateType.Folder:
                    folders.append(entry)
                    collect(entry.parmTemplates())

        collect(node.parmTemplateGroup().entries())
        self.assertGreaterEqual(len(folders), 10)
        for folder in folders:
            self.assertEqual(
                folder.folderType(),
                hou.folderType.Collapsible,
                f"Folder {folder.name()!r} is {folder.folderType()}",
            )

    def test_exposed_brush_parms_wire_and_hide_procedural_only(self):
        node = self.make()
        node.parm("brush_source").set("texture")
        node.updateParmStates()
        self.assertTrue(node.parm("brush_roughness_edge").isHidden())
        self.assertTrue(node.parm("brush_padding").isHidden())
        self.assertFalse(node.parm("brush_hardness").isHidden())
        self.assertFalse(node.parm("brush_bristle_detail").isHidden())
        tex_out = self.read_layer(node, 0)

        node.parm("brush_hardness").set(0.95)
        hard_out = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(hard_out - tex_out).mean()), 1e-4)

        node.parm("brush_hardness").set(0.5)
        node.parm("brush_source").set("procedural")
        node.updateParmStates()
        self.assertFalse(node.parm("brush_roughness_edge").isHidden())
        self.assertFalse(node.parm("brush_padding").isHidden())
        proc_out = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(proc_out - tex_out).mean()), 1e-3)

    def test_helper_maps_exposed_as_output_ports(self):
        node = self.make()
        node.parm("grunge_variation").set(26)
        labels = node.outputLabels()
        expected = (
            "basecolor", "metalness", "roughness", "normal", "height", "ao",
            "strokes_mask", "strokes_ws", "strokes_pos",
            "grunge_mask", "gradient_mask", "baked_lighting",
            "edges_mask", "cavities_mask",
        )
        self.assertEqual(labels, expected)

        node.cook(force=True)
        self.assertEqual(node.errors(), ())
        # Check channel counts and finite non-constant data on every helper output
        expected_ch = {
            6: 1,   # strokes_mask
            7: 3,   # strokes_ws
            8: 3,   # strokes_pos
            9: 1,   # grunge_mask
            10: 1,  # gradient_mask
            11: 3,  # baked_lighting
            12: 1,  # edges_mask
            13: 1,  # cavities_mask
        }
        for idx, ch in expected_ch.items():
            lay = node.layer(idx)
            self.assertEqual(lay.channelCount(), ch, f"output {labels[idx]} channels")
            arr = numpy.frombuffer(lay.allBufferElements(), dtype=numpy.float32)
            self.assertTrue(numpy.isfinite(arr).all(), labels[idx])
            self.assertGreater(float(arr.std()), 1e-3, f"output {labels[idx]} is flat")

    def test_helper_outputs_zeroed_off_mesh(self):
        node = self.make(wired=False, with_mesh=True)
        node.parm("grunge_variation").set(26)
        node.cook(force=True)
        self.assertEqual(node.errors(), ())

        on_mesh = self.read_inner(node, "mesh_mask")[..., 0].reshape(-1) > 0.5
        self.assertTrue(on_mesh.any() and not on_mesh.all())
        labels = node.outputLabels()
        for idx in range(6, 14):
            lay = node.layer(idx)
            arr = numpy.frombuffer(lay.allBufferElements(), dtype=numpy.float32).reshape(
                -1, lay.channelCount()
            )
            off = arr[~on_mesh]
            self.assertTrue(numpy.isfinite(off).all(), labels[idx])
            target = 0.5 if idx == 7 else 0.0
            numpy.testing.assert_allclose(off, target, atol=1e-5, err_msg=labels[idx])

    def test_uv_fallback_z_up_gradient_matches_y_up(self):
        node = self.make(wired=False)
        node.parm("display_helper").set("gradient")

        for rot_v, rot_h in ((0.0, 0.0), (90.0, 90.0)):
            node.parm("grad_rot_v").set(rot_v)
            node.parm("grad_rot_h").set(rot_h)
            node.parm("up_axis").set("y")
            gy = self.read_layer(node, 0)[..., 0]
            node.parm("up_axis").set("z")
            gz = self.read_layer(node, 0)[..., 0]
            self.assertGreater(float(gz.std()), 0.2)
            numpy.testing.assert_allclose(gz, gy, atol=1e-5)

    def test_edges_cavities_spread_and_helpers_when_inactive(self):
        node = self.make()
        node.parm("edge_spread").set(1.0)
        node.parm("cavity_spread").set(1.0)

        node.parm("edges_cavities").set(0.5)
        edges_on = numpy.frombuffer(node.layer(12).allBufferElements(), dtype=numpy.float32).copy()
        cavs_on = numpy.frombuffer(node.layer(13).allBufferElements(), dtype=numpy.float32).copy()

        node.parm("edges_cavities").set(0.0)
        edges_off = numpy.frombuffer(node.layer(12).allBufferElements(), dtype=numpy.float32).copy()
        cavs_off = numpy.frombuffer(node.layer(13).allBufferElements(), dtype=numpy.float32).copy()

        numpy.testing.assert_allclose(edges_off, edges_on, atol=1e-5)
        numpy.testing.assert_allclose(cavs_off, cavs_on, atol=1e-5)

        node.parm("ec_mode").set("none")
        for helper in ("edges", "cavities"):
            node.parm("display_helper").set(helper)
            preview = self.read_layer(node, 0)
            self.assertGreater(float(preview.max()), 0.1, helper)

    def test_fit_position_float16_large_coordinates(self):
        pos16 = self.make_map("float3", "(float3)(40000.0f + u.x * 100.0f, 40000.0f + u.y * 200.0f, 40000.0f)")
        pos16.parm("output1_precision").set("16")
        self.assertEqual(pos16.layer(0).storageType(), hou.imageLayerStorageType.Float16)

        node = self.make(wired=False)
        node.setInput(st.POSITION_INPUT, pos16)
        self.assertTrue(st.fit_position(node))
        center = node.parmTuple("obj_center").eval()
        self.assertTrue(numpy.isfinite(center).all(), center)
        self.assertAlmostEqual(center[0], 40050.0, delta=35.0)
        self.assertAlmostEqual(center[1], 40100.0, delta=35.0)
        self.assertGreater(node.parm("obj_size").eval(), 150.0)

    def test_no_stale_expressions_on_inactive_opencl_bindings(self):
        node = self.make(wired=False)
        all_suffixes = (
            "intval", "fval",
            "v2val1", "v2val2",
            "v3val1", "v3val2", "v3val3",
            "v4val1", "v4val2", "v4val3", "v4val4",
        )
        active_for_type = {
            "int": ("intval",),
            "float": ("fval",),
            "float2": ("v2val1", "v2val2"),
            "float3": ("v3val1", "v3val2", "v3val3"),
            "float4": ("v4val1", "v4val2", "v4val3", "v4val4"),
        }
        for child in node.children():
            if child.type().name() != "opencl":
                continue
            nb = child.parm("bindings").eval()
            for i in range(1, nb + 1):
                btype = child.parm(f"bindings{i}_type").evalAsString()
                active = active_for_type.get(btype, ())
                for suf in all_suffixes:
                    if suf in active:
                        continue
                    p = child.parm(f"bindings{i}_{suf}")
                    if p is None:
                        continue
                    with self.assertRaises(
                        hou.OperationFailed,
                        msg=f"{child.name()}.bindings{i}_{suf} (type={btype}) has stale expression",
                    ):
                        p.expression()


if __name__ == "__main__":
    unittest.main()
