"""AX Smart Mask HDA checks on a baked beveled box. Run with hython."""
import os
import unittest

import hou
import numpy

import ax_smart_mask as sm

HDA = os.path.join(os.path.dirname(__file__), "..", "otls", "cop_AX_smart_mask.hdalc")
RES = 512
WIRES = ("curvature", "occlusion", "worldnormal", "position", "thickness")
# Effects that still give a pattern with nothing wired.
NEEDS_NO_MAPS = ("paint_peeling", "scratches", "grunge")


def pixels(node, output=0):
    layer = node.layer(output)
    if layer is None:
        raise AssertionError("%s: %s" % (node.path(), node.errors()))
    kinds = {hou.imageLayerStorageType.Float16: numpy.float16,
             hou.imageLayerStorageType.Float32: numpy.float32}
    width, height = layer.bufferResolution()
    data = numpy.frombuffer(layer.allBufferElements(), dtype=kinds[layer.storageType()])
    return data.reshape(height, width, -1).astype(numpy.float32)


class SmartMaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hda.installFile(os.path.abspath(HDA))
        geo = hou.node("/obj").createNode("geo")

        def sop(kind, source=None, **parms):
            node = geo.createNode(kind)
            if source is not None:
                node.setInput(0, source)
            for name, value in parms.items():
                node.parm(name).set(value)
            return node

        # A recess in one side gives the box cavities and occlusion.
        inset = sop("polyextrude::2.0", sop("box"), group="0", inset=0.25)
        recess = sop("polyextrude::2.0", inset, group="0", dist=-0.25)
        bevel = sop("polybevel::3.0", recess, offset=0.04, divisions=4)
        mesh = sop("uvunwrap", sop("normal", bevel, cuspangle=60))
        cls.net = geo.createNode("copnet")
        cls.net.parm("setres").set(1)
        cls.net.parm("res1").set(RES)
        cls.net.parm("res2").set(RES)
        cls.mesh = cls.net.createNode("sopimport")
        cls.mesh.parm("usesoppath").set(1)
        cls.mesh.parm("soppath").set(mesh.path())
        cls.bake = cls.net.createNode("bakegeometrytextures::2.0")
        for index in (1, 2, 3):
            cls.bake.setInput(index, cls.mesh)
        for name in WIRES:
            cls.bake.parm("bake" + name).set(1)

    def make(self, cable=False, mesh=False, maps=False):
        node = self.net.createNode("AX_smart_mask")
        self.addCleanup(node.destroy)
        if maps:
            names = self.bake.outputNames()
            for index, name in enumerate(WIRES):
                node.setInput(index, self.bake, names.index(name))
        if cable:
            node.setInput(sm.BAKE_INPUT, self.bake, -1)
        if mesh:
            node.setInput(sm.MESH_INPUT, self.mesh)
        if cable or mesh or maps:
            sm.fit_position(node)
        return node

    def select(self, node, token, **parms):
        node.parm("operation").set(token)
        node.parm("reapply").pressButton()
        for name, value in parms.items():
            node.parm(name).set(value)

    def cook(self, node):
        data = pixels(node)[..., 0]
        self.assertEqual(node.errors(), ())
        self.assertTrue(numpy.isfinite(data).all())
        self.assertGreaterEqual(data.min(), 0.0)
        self.assertLessEqual(data.max(), 1.0)
        return data

    def test_new_node_has_default_preset_applied(self):
        node = self.make()
        self.assertEqual(node.parm("operation").evalAsString(), sm.DEFAULT_PRESET)
        for name, value in sm.PRESETS[sm.DEFAULT_PRESET][2].items():
            self.assertAlmostEqual(node.parm(name).eval(), value)

    def test_every_effect_cooks_with_any_wiring(self):
        for wiring in ({}, {"cable": True}, {"cable": True, "mesh": True}):
            node = self.make(**wiring)
            for token in sm.PRESETS:
                with self.subTest(wiring=sorted(wiring), effect=token):
                    self.select(node, token)
                    data = self.cook(node)
                    if wiring or token in NEEDS_NO_MAPS:
                        self.assertGreater(float(data.std()), 0.01)

    def test_level_runs_from_empty_to_full(self):
        node = self.make(cable=True, mesh=True)
        for token in sm.PRESETS:
            with self.subTest(effect=token):
                self.select(node, token, level=0.0)
                self.assertEqual(float(self.cook(node).max()), 0.0)
                node.parm("level").set(1.0)
                self.assertEqual(float(self.cook(node).min()), 1.0)

    def test_separate_wires_match_the_cable(self):
        separate, cabled = self.make(maps=True), self.make(cable=True)
        for token in sm.PRESETS:
            with self.subTest(effect=token):
                self.select(separate, token)
                self.select(cabled, token)
                numpy.testing.assert_allclose(self.cook(separate), self.cook(cabled), atol=1e-5)

    def test_only_own_sliders_are_shown(self):
        node = self.make()
        for token in sm.PRESETS:
            node.parm("operation").set(token)
            node.updateParmStates()
            shown = {name for name in sm.SPECS if not node.parm(name).isHidden()}
            self.assertEqual(shown, set(sm.visible_sliders(token)), token)

    def test_every_parm_has_a_tooltip(self):
        for template in self.make().parmTemplateGroup().entriesWithoutFolders():
            self.assertGreater(len(template.help()), 10, template.name())

    def test_preset_keeps_seed_and_mesh_maps(self):
        node = self.make()
        node.setParms({"seed": 5, "obj_size": 3.0, "cracks": 0.123})
        self.select(node, "paint_peeling")
        self.assertEqual(node.parm("seed").eval(), 5)
        self.assertEqual(node.parm("obj_size").eval(), 3.0)
        self.assertNotAlmostEqual(node.parm("cracks").eval(), 0.123)

    def _drip_reach(self, mesh):
        """Drip strength, seed strength and whether each pixel's island has seeds."""
        node = self.make(cable=True, mesh=mesh)
        self.select(node, "leaks", length=1.0, wobble=0.0, variation=0.0)
        self.cook(node)
        return (pixels(node.node("trace"))[..., 0], pixels(node.node("drip_start"), 1)[..., 0],
                pixels(node.node("prep"), 2))

    def test_drips_run_down_from_their_seeds(self):
        drip, seed, pos = self._drip_reach(mesh=True)
        self.assertTrue((drip >= seed - 1e-3).all())
        inside = pos[..., 3] > 0.5
        grown = inside & (drip > 0.3) & (seed < 0.01)
        self.assertGreater(int(grown.sum()), 100)
        # Nothing can drip above the highest seed.
        self.assertLessEqual(pos[..., 1][grown].max(), pos[..., 1][inside & (seed > 0.01)].max() + 0.01)
        # Strong drips lie below a seed of the same column (x and z).
        seeds = pos[inside & (seed > 0.25)][:, :3]
        picks = pos[grown][:, :3][:: max(int(grown.sum()) // 300, 1)]
        ok = 0
        for point in picks:
            near = numpy.linalg.norm(seeds[:, (0, 2)] - point[[0, 2]], axis=1) < 0.05
            ok += bool((near & (seeds[:, 1] > point[1] - 0.01)).any())
        self.assertGreater(ok / len(picks), 0.95)

    def test_mesh_carries_drips_across_seams(self):
        with_mesh, _, pos = self._drip_reach(mesh=True)
        without, _, _ = self._drip_reach(mesh=False)
        inside = pos[..., 3] > 0.5
        self.assertGreater(int((inside & (with_mesh > 0.3)).sum()),
                           1.02 * int((inside & (without > 0.3)).sum()))

    def test_scratches_are_as_dense_on_every_side(self):
        node = self.make(cable=True, mesh=True)
        self.select(node, "scratches", density=1.0, scale=3.0)
        mask, normal = self.cook(node), pixels(node.node("prep"), 1)
        inside = pixels(node.node("prep"), 2)[..., 3] > 0.5
        share = [float(mask[inside & (normal @ numpy.array(axis) > 0.95)].mean())
                 for axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
        self.assertLess(max(share), 2.0 * min(share), share)

    def test_blur_does_not_wrap_around_the_texture(self):
        node = self.make(cable=True, mesh=True)
        for name in ("edge_blur", "wide_blur", "stain"):
            blur = node.node(name)
            self.assertEqual(blur.type().name(), "opencl")
            # Every surface blur takes mesh adjacency inputs so it crosses seams
            # without bleeding across UV gutters or wrapping at image borders.
            names = [blur.parm(f"input{i}_name").evalAsString()
                     for i in range(1, blur.parm("inputs").eval() + 1)]
            self.assertIn("adj_uv", names, name)
            self.assertIn("adj_duv", names, name)
        # Final output pads UV gutters across seams via adjacency_extrapolate.
        self.assertEqual(node.node("pad_seams").type().name(), "adjacency_extrapolate")

    def test_dripping_rust_responds_to_occlusion_and_up_amount(self):
        node = self.make(cable=True, mesh=True)
        self.select(node, "dripping_rust", drips=0.0, up_amount=0.0, occlusion=0.0)
        no_ao = self.cook(node)
        node.parm("occlusion").set(1.0)
        with_ao = self.cook(node)
        self.assertGreater(float(with_ao.mean()), float(no_ao.mean()) + 0.02)

        self.select(node, "dripping_rust", drips=0.0, occlusion=0.0, up_amount=0.0)
        no_up = self.cook(node)
        node.parm("up_amount").set(1.0)
        with_up = self.cook(node)
        normal = pixels(node.node("prep"), 1)
        inside = pixels(node.node("prep"), 2)[..., 3] > 0.5
        up_faces = inside & (normal[..., 1] > 0.9)
        self.assertGreater(float(with_up[up_faces].mean()), float(no_up[up_faces].mean()) + 0.1)

    def test_oil_leaks_routes_through_drip_branch(self):
        node = self.make(cable=True, mesh=True)
        self.select(node, "oil_leaks")
        self.assertEqual(node.node("pick_effect").parm("input").eval(), 0)
        data = self.cook(node)
        self.assertGreater(float(data.std()), 0.05)

    def test_help_has_embedded_preset_previews(self):
        defn = hou.hda.definitionsInFile(os.path.abspath(HDA))[0]
        sections = defn.sections()
        help_text = sections["Help"].contents()
        for token in sm.PRESETS:
            sec = f"preview_{token}.png"
            with self.subTest(preset=token):
                self.assertIn(sec, sections)
                self.assertTrue(sections[sec].binaryContents().startswith(b"\x89PNG"))
                self.assertIn(f"[Image:opdef:.?{sec}]", help_text)

    def test_invert_seed_and_custom_mask(self):
        node = self.make(cable=True)
        self.select(node, "grunge")
        plain = self.cook(node)
        node.parm("invert").set(1)
        numpy.testing.assert_allclose(self.cook(node), 1.0 - plain, atol=1e-5)
        node.parm("invert").set(0)
        node.setInput(5, self.bake, self.bake.outputNames().index("occlusion"))
        masked = self.cook(node)
        self.assertTrue((masked <= plain + 1e-5).all())
        self.assertLess(float(masked.sum()), float(plain.sum()))
        node.setInput(5, None)
        node.parm("seed").set(3)
        self.assertFalse(numpy.array_equal(plain, self.cook(node)))

    def test_fit_position(self):
        node = self.make(mesh=True)
        self.assertAlmostEqual(node.parm("height_min").eval(), -0.5, delta=0.02)
        self.assertAlmostEqual(node.parm("height_max").eval(), 0.5, delta=0.02)
        self.assertAlmostEqual(node.parm("obj_size").eval(), 1.0, delta=0.02)
        node.setInput(sm.MESH_INPUT, None)
        with self.assertRaises(hou.NodeError):
            sm.fit_position(node)


if __name__ == "__main__":
    unittest.main()
