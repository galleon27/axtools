"""AX Smart Mask HDA checks. Run with hython."""
import os
import unittest

import hou
import numpy

import ax_smart_mask as sm

HDA = os.path.join(os.path.dirname(__file__), "..", "otls", "cop_AX_smart_mask.hdalc")

# Synthetic mesh maps, in the HDA's input order: (kernel type, expression of u).
MAPS = (
    ("float", "0.5f + 0.5f * sin(u.x * 37.0f) * cos(u.y * 29.0f)"),  # curvature
    ("float", "0.5f + 0.5f * sin(u.x * 11.0f + u.y * 17.0f)"),  # ao
    ("float3", "normalize((float3)(u.x - 0.5f, u.y - 0.5f, 0.3f))"),  # normal
    ("float3", "(float3)(u.x, u.y, 0.5f + 0.5f * sin(u.x * 6.0f))"),  # position
    ("float", "u.x"),  # thickness
)


class SmartMaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hda.installFile(os.path.abspath(HDA))
        cls.net = hou.node("/obj").createNode("geo").createNode("copnet")
        cls.net.parm("setres").set(1)
        cls.net.parm("res1").set(256)
        cls.net.parm("res2").set(256)
        size = cls.net.createNode("constant", "size")
        size.parm("signature").set("f1")
        cls.maps = []
        for kind, expr in MAPS:
            node = cls.net.createNode("opencl")
            node.parm("kernelcode").set(
                "#bind layer src? val=0\n#bind layer !&dst %s\n@KERNEL {\n"
                "float2 u = (convert_float2(@ixy) + 0.5f) / convert_float2(@res);\n"
                "@dst.set(%s); }\n" % (kind, expr))
            node.parm("inputs").set(1)
            node.parm("input1_name").set("src")
            node.parm("input1_type").set("float")
            node.setInput(0, size)
            node.parm("output1_name").set("dst")
            node.parm("output1_type").set(kind)
            cls.maps.append(node)

    def make(self, wired=True):
        node = self.net.createNode("AX_smart_mask")
        self.addCleanup(node.destroy)
        if wired:
            for index, source in enumerate(self.maps):
                node.setInput(index, source)
        return node

    def cook(self, node):
        layer = node.layer(0)
        self.assertEqual(node.errors(), ())
        self.assertIsNotNone(layer)
        data = numpy.frombuffer(layer.allBufferElements(), dtype=numpy.float32)
        self.assertTrue(numpy.isfinite(data).all())
        self.assertGreaterEqual(data.min(), 0.0)
        self.assertLessEqual(data.max(), 1.0)
        return data.copy()

    def select(self, node, token):
        node.parm("operation").set(token)
        node.parm("reapply").pressButton()

    def test_new_node_has_default_preset_applied(self):
        node = self.make()
        self.assertEqual(node.parm("operation").evalAsString(), sm.DEFAULT_PRESET)
        self.assertEqual(node.parm("w_edge").eval(), 1.0)
        self.assertAlmostEqual(node.parm("level").eval(), 0.6)

    def test_every_preset_gives_a_varied_mask(self):
        node = self.make()
        for token in sm.PRESETS:
            with self.subTest(preset=token):
                self.select(node, token)
                data = self.cook(node)
                self.assertGreater(float(data.std()), 0.01)

    def test_preset_resets_edits_but_custom_does_not(self):
        node = self.make(wired=False)
        node.parm("chips").set(0.7)
        self.select(node, sm.CUSTOM)
        self.assertAlmostEqual(node.parm("chips").eval(), 0.7)
        node.parm("seed").set(5)
        self.select(node, "cavity_dirt")
        self.assertEqual(node.parm("chips").eval(), 0.0)
        self.assertEqual(node.parm("seed").eval(), 5)

    def test_cooks_with_nothing_wired(self):
        node = self.make(wired=False)
        for token in sm.PRESETS:
            with self.subTest(preset=token):
                self.select(node, token)
                self.cook(node)
        # Flat curvature means no edges, not a concave surface.
        self.select(node, "edges_soft")
        self.assertEqual(float(self.cook(node).max()), 0.0)

    def test_invert(self):
        node = self.make()
        plain = self.cook(node)
        node.parm("invert").set(1)
        numpy.testing.assert_allclose(self.cook(node), 1.0 - plain, atol=1e-5)

    def test_seed_changes_noise(self):
        node = self.make()
        self.select(node, "grunge")
        first = self.cook(node)
        node.parm("seed").set(3)
        self.assertFalse(numpy.array_equal(first, self.cook(node)))

    def test_custom_mask_multiplies(self):
        node = self.make()
        plain = self.cook(node)
        node.setInput(5, self.maps[4])  # u.x ramp
        masked = self.cook(node)
        self.assertLess(float(masked.sum()), float(plain.sum()))
        self.assertTrue((masked <= plain + 1e-5).all())

    def test_resolution_follows_first_wired_input(self):
        node = self.make(wired=False)
        small = self.net.createNode("resample")
        self.addCleanup(small.destroy)
        small.setInput(0, self.maps[1])
        small.parm("sizecontrol").set("res")
        small.parm("resolution1").set(64)
        small.parm("resolution2").set(32)
        node.setInput(1, small)
        self.assertEqual(node.layer(0).bufferResolution(), small.layer(0).bufferResolution())

    def test_bake_cable_matches_separate_wires(self):
        pack = self.net.createNode("cablepack")
        self.addCleanup(pack.destroy)
        wires = ("curvature", "occlusion", "worldnormal", "position", "thickness")
        for index, source in enumerate(self.maps):
            pack.setInput(index, source)
        pack.parm("fields").set(len(wires))
        for index, name in enumerate(wires, 1):
            pack.parm("fieldname%d" % index).set(name)
        separate = self.make()
        cabled = self.make(wired=False)
        cabled.setInput(6, pack)
        for token in ("edge_wear_light", "cavity_dirt", "dust_top", "paint_peeling"):
            with self.subTest(preset=token):
                self.select(separate, token)
                self.select(cabled, token)
                numpy.testing.assert_allclose(self.cook(cabled), self.cook(separate), atol=1e-5)
        cabled.parm("fit_position").pressButton()
        self.assertAlmostEqual(cabled.parm("obj_size").eval(), 1.0, delta=0.02)

    def test_cable_with_missing_layers(self):
        pack = self.net.createNode("cablepack")
        self.addCleanup(pack.destroy)
        pack.setInput(0, self.maps[0])
        pack.parm("fields").set(1)
        pack.parm("fieldname1").set("curvature")
        node = self.make(wired=False)
        node.setInput(6, pack)
        self.select(node, "edges_soft")
        self.assertGreater(float(self.cook(node).max()), 0.5)
        self.select(node, "occlusion_dirt")
        self.assertEqual(float(self.cook(node).max()), 0.0)

    def test_fit_position(self):
        node = self.make()
        node.parm("fit_position").pressButton()
        self.assertAlmostEqual(node.parm("height_min").eval(), 0.0, delta=0.02)
        self.assertAlmostEqual(node.parm("height_max").eval(), 1.0, delta=0.02)
        self.assertAlmostEqual(node.parm("obj_size").eval(), 1.0, delta=0.02)
        node.setInput(3, None)
        with self.assertRaises(hou.NodeError):
            sm.fit_position(node)


if __name__ == "__main__":
    unittest.main()
