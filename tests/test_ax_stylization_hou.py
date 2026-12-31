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
        if out_index == 3:
            limit = max(abs(node.parm("height_scale").eval()), 0.0) * 0.5 + 1e-5
            self.assertGreaterEqual(float(data.min()), -limit)
            self.assertLessEqual(float(data.max()), limit)
        else:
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
        heights = []
        for mode in range(6):
            with self.subTest(mode=mode):
                node.parm("strokes_mode").set(mode)
                _, _, _, hgt = self.cook_all(node)
                self.assertGreater(float(hgt.std()), 5e-5)
                heights.append(hgt)
        for i in range(len(heights)):
            for j in range(i + 1, len(heights)):
                self.assertFalse(
                    numpy.allclose(heights[i], heights[j], atol=1e-5),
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
        self.assertGreater(float(numpy.abs(col1 - col0).mean()), 0.0015)
        self.assertGreater(float(numpy.abs(rgh1 - rgh0).mean()), 1e-4)
        self.assertGreater(float(numpy.abs(nrm1 - nrm0).mean()), 1e-4)
        self.assertGreater(float(numpy.abs(hgt1 - hgt0).mean()), 1e-5)

        node.parm("smooth_radius").set(12.0)
        col2, _, _, _ = self.cook_all(node)
        self.assertGreater(float(numpy.abs(col2 - col1).mean()), 0.0015)

    def test_stroke_relief_variation_modulates_height_and_normal(self):
        node = self.make()
        node.parm("stroke_relief_var").set(0.0)
        _, _, nrm0, hgt0 = self.cook_all(node)
        node.parm("stroke_relief_var").set(1.0)
        _, _, nrm1, hgt1 = self.cook_all(node)
        self.assertFalse(numpy.allclose(hgt0, hgt1, atol=1e-5))
        self.assertFalse(numpy.allclose(nrm0, nrm1, atol=1e-4))

    def test_height_scale_controls_height_output(self):
        node = self.make()
        self.assertAlmostEqual(node.parm("height_scale").eval(), 0.01)
        h_default = self.read_layer(node, 3)
        self.assertGreater(float(h_default.std()), 1e-4)
        self.assertLessEqual(float(numpy.abs(h_default).max()), 0.005 + 1e-5)

        node.parm("height_scale").set(0.05)
        h_scaled = self.read_layer(node, 3)
        numpy.testing.assert_allclose(h_scaled, h_default * 5.0, atol=1e-5)

        node.parm("height_scale").set(0.0)
        h_zero = self.read_layer(node, 3)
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
                    fields, ["basecolor", "roughness", "normal", "height", "metalness"]
                )

    def test_metalness_input_and_output(self):
        node = self.make()
        met_default = self.read_layer(node, 4)
        self.assertEqual(met_default.shape[1], 1)

        # Wire a varying metalness map into input 10
        node.setInput(st.METALNESS_INPUT, self.maps[1])
        met_wired = self.read_layer(node, 4)
        self.assertGreater(float(met_wired.std()), 0.01)

        # Custom brush metallic override shifts output toward target
        node.parm("stroke_met_custom").set(1)
        node.parm("stroke_metallic").set(0.95)
        node.parm("affect_metallic").set(1.0)
        met_custom = self.read_layer(node, 4)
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
        node.parm("strokes_mode").set(6)
        # Without stamp wired, falls back gracefully without errors
        h_fallback = self.read_layer(node, 3)
        self.assertGreater(float(h_fallback.std()), 1e-4)

        # With stamp wired, uses the custom stamp
        node.setInput(st.STAMP_INPUT, stamp)
        h_stamp = self.read_layer(node, 3)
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
        node.parm("stroke_rgh_custom").set(1)
        node.parm("stroke_roughness").set(0.95)
        node.parm("stroke_nrm_blend").set(2)  # Replace
        col1, rgh1, nrm1, _ = self.cook_all(node)
        self.assertGreater(float((col1[:, 0] - col0[:, 0]).mean()), 0.05)
        self.assertGreater(float((rgh1 - rgh0).mean()), 0.05)
        self.assertFalse(numpy.allclose(nrm0, nrm1, atol=1e-4))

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

        # All 6 3D grunge patterns cook and differ from each other
        node.parm("grunge_opacity").set(0.85)
        node.parmTuple("grunge_color").set((0.9, 0.2, 0.1))
        patterns = []
        for pat in range(6):
            with self.subTest(pattern=pat):
                node.parm("grunge_variation").set(pat)
                out = self.read_layer(node, 0)
                self.assertGreater(float(out.std()), 0.01)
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

        node.parm("color_sharpen").set(0.8)
        node.parm("surface_sharpen").set(0.8)
        c_sh = self.read_layer(node, 0)
        self.assertGreater(float(numpy.abs(c_sh - c_lc).mean()), 0.005)

    def test_edges_cavities_independent_spread_and_stroke_breakup(self):
        node = self.make()
        self.zero_all_modules(node)
        node.parm("brush_strokes").set(0.8)
        node.parm("edges_cavities").set(0.9)
        node.parm("ec_mode").set(2)  # Cavities only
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
        for mode in range(1, 8):
            with self.subTest(display_helper=mode):
                node.parm("display_helper").set(mode)
                helper = self.read_layer(node, 0)
                self.assertFalse(numpy.allclose(helper, final_col, atol=1e-3))
        # Resetting presets leaves display_helper untouched (outside SPECS)
        node.parm("display_helper").set(2)
        self.select(node, "comic_cel")
        self.assertEqual(node.parm("display_helper").eval(), 2)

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


if __name__ == "__main__":
    unittest.main()
