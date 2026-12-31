"""AX Brushes COP HDA checks. Run with hython."""
import os
import unittest

import hou
import numpy

WORKTREE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HDA = os.path.join(WORKTREE, "otls", "cop_AX_brushes.hdalc")


def _read_layer(node, out_idx=0):
    node.cook(force=True)
    if node.errors():
        raise AssertionError(f"Cook errors on {node.path()}: {node.errors()}")
    lay = node.layer(out_idx)
    w, h = lay.bufferResolution()
    ch = lay.channelCount()
    dt = (
        numpy.float16
        if lay.storageType() == hou.imageLayerStorageType.Float16
        else numpy.float32
    )
    arr = numpy.frombuffer(lay.allBufferElements(), dtype=dt).astype(numpy.float32)
    return arr.reshape(h, w, ch) if ch > 1 else arr.reshape(h, w)


class BrushesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hou.hda.installFile(os.path.abspath(HDA), force_use_assets=True)
        cls.geo = hou.node("/obj").createNode("geo", "test_brushes_geo")
        cls.net = cls.geo.createNode("copnet", "test_brushes_copnet")

    @classmethod
    def tearDownClass(cls):
        cls.geo.destroy()

    def _make_node(self, res=128):
        n = self.net.createNode("AX_brushes")
        n.parmTuple("res").set((res, res))
        self.addCleanup(n.destroy)
        return n

    def test_all_four_outputs_alpha_height_edge_pool_packed(self):
        n = self._make_node(128)
        n.parm("mode").set("single")
        n.parm("single_select").set("stain")
        a = _read_layer(n, 0)
        h = _read_layer(n, 1)
        ep = _read_layer(n, 2)
        pk = _read_layer(n, 3)

        self.assertEqual(a.shape, (128, 128))
        self.assertEqual(h.shape, (128, 128))
        self.assertEqual(ep.shape, (128, 128))
        self.assertEqual(pk.shape, (128, 128, 4))
        for arr in (a, h, ep, pk):
            self.assertTrue(numpy.isfinite(arr).all())
        self.assertTrue(numpy.allclose(pk[..., 0], a, atol=1e-2))
        self.assertTrue(numpy.allclose(pk[..., 1], h, atol=1e-2))
        self.assertTrue(numpy.allclose(pk[..., 2], ep, atol=1e-2))
        self.assertGreater(float(a.max()), 0.5)
        self.assertGreater(float(ep.max()), 0.1)
        self.assertGreater(float(h.std()), 0.005)

    def test_all_25_single_brushes_cook_and_differ(self):
        n = self._make_node(96)
        n.parm("mode").set("single")
        items = n.parm("single_select").parmTemplate().menuItems()
        self.assertEqual(len(items), 25)

        imgs = {}
        for token in items:
            n.parm("single_select").set(token)
            a = _read_layer(n, 0)
            self.assertTrue(numpy.isfinite(a).all(), token)
            self.assertGreater(float(a.max()), 0.25, f"{token} produced empty brush")
            self.assertLess(float(a.mean()), 0.90, f"{token} filled entire tile")
            imgs[token] = a

        # Verify distinctness across all pairs
        tokens = list(imgs)
        for i in range(len(tokens)):
            for j in range(i + 1, len(tokens)):
                diff = float(numpy.abs(imgs[tokens[i]] - imgs[tokens[j]]).mean())
                self.assertGreater(
                    diff, 0.005,
                    f"Single brushes {tokens[i]} and {tokens[j]} are nearly identical",
                )

    def test_all_8_multiple_families_atlas_and_variants(self):
        n = self._make_node(128)
        n.parm("mode").set("multiple")
        n.parm("atlas_layout").set("atlas_2x2")
        fams = n.parm("multiple_select").parmTemplate().menuItems()
        self.assertEqual(len(fams), 8)

        atlases = {}
        for fam in fams:
            n.parm("multiple_select").set(fam)
            a = _read_layer(n, 0)
            self.assertTrue(numpy.isfinite(a).all(), fam)
            self.assertGreater(float(a.max()), 0.35, f"{fam} atlas empty")
            # Every quadrant of the 2x2 atlas must contain brush strokes
            q00 = a[:64, :64]
            q01 = a[:64, 64:]
            q10 = a[64:, :64]
            q11 = a[64:, 64:]
            for qi, q in enumerate((q00, q01, q10, q11)):
                self.assertGreater(float(q.max()), 0.25, f"{fam} quadrant {qi} empty")
            atlases[fam] = a

        # Each family atlas differs from every other family
        for i in range(len(fams)):
            for j in range(i + 1, len(fams)):
                diff = float(numpy.abs(atlases[fams[i]] - atlases[fams[j]]).mean())
                self.assertGreater(diff, 0.01, f"{fams[i]} vs {fams[j]} too similar")

        # Single Variant mode isolates distinct variants 0..3
        n.parm("multiple_select").set("strokes")
        n.parm("atlas_layout").set("single_variant")
        v_imgs = []
        for v in range(4):
            n.parm("variant").set(v)
            v_imgs.append(_read_layer(n, 0))
        for i in range(4):
            for j in range(i + 1, 4):
                self.assertGreater(
                    float(numpy.abs(v_imgs[i] - v_imgs[j]).mean()), 0.01,
                    f"Variant {i} and {j} identical",
                )

    def test_contact_sheet_5x5_cooks(self):
        n = self._make_node(256)
        n.parm("mode").set("contact_sheet")
        a = _read_layer(n, 0)
        self.assertEqual(a.shape, (256, 256))
        self.assertTrue(numpy.isfinite(a).all())
        self.assertGreater(float(a.max()), 0.5)
        self.assertGreater(float(a.mean()), 0.05)

    def test_shape_controls_hardness_bristle_roughness_rotation_flip(self):
        n = self._make_node(128)
        n.parm("mode").set("single")
        n.parm("single_select").set("strokes")
        base = _read_layer(n, 0)

        n.parm("hardness").set(0.95)
        hard = _read_layer(n, 0)
        self.assertGreater(float(numpy.abs(hard - base).mean()), 0.005)
        n.parm("hardness").set(0.5)

        n.parm("rotation").set(45.0)
        rot = _read_layer(n, 0)
        self.assertGreater(float(numpy.abs(rot - base).mean()), 0.02)
        n.parm("rotation").set(0.0)

        n.parm("flip_x").set(1)
        fx = _read_layer(n, 0)
        self.assertGreater(float(numpy.abs(fx - base).mean()), 0.01)
        n.parm("flip_x").set(0)

        n.parm("bristle_detail").set(0.0)
        h_lo = _read_layer(n, 1)
        n.parm("bristle_detail").set(1.0)
        h_hi = _read_layer(n, 1)
        self.assertGreater(float(numpy.abs(h_hi - h_lo).mean()), 0.002)

        n.parm("source").set("procedural")
        n.parm("roughness_edge").set(0.0)
        r_lo = _read_layer(n, 0)
        n.parm("roughness_edge").set(1.0)
        r_hi = _read_layer(n, 0)
        self.assertGreater(float(numpy.abs(r_hi - r_lo).mean()), 0.005)

    def test_resolution_and_optional_ref_input(self):
        n = self._make_node(192)
        self.assertEqual(_read_layer(n, 0).shape, (192, 192))

        ref = self.net.createNode("layer", "ref_layer")
        ref.parm("signature").set("f1")
        ref.parm("setres").set(1)
        ref.parm("resx").set(160)
        ref.parm("resy").set(160)
        self.addCleanup(ref.destroy)

        n.setInput(0, ref, 0)
        n.parm("use_input_res").set(1)
        self.assertEqual(_read_layer(n, 0).shape, (160, 160))

    def test_unused_parms_disabled(self):
        n = self._make_node(64)
        n.parm("mode").set("single")
        n.updateParmStates()
        self.assertTrue(n.parm("multiple_select").isDisabled())
        self.assertTrue(n.parm("atlas_layout").isDisabled())
        self.assertTrue(n.parm("variant").isDisabled())
        self.assertFalse(n.parm("single_select").isDisabled())

        n.parm("mode").set("multiple")
        n.parm("atlas_layout").set("atlas_2x2")
        n.updateParmStates()
        self.assertFalse(n.parm("multiple_select").isDisabled())
        self.assertFalse(n.parm("atlas_layout").isDisabled())
        self.assertTrue(n.parm("variant").isDisabled())
        self.assertTrue(n.parm("single_select").isDisabled())

        n.parm("atlas_layout").set("single_variant")
        n.updateParmStates()
        self.assertFalse(n.parm("variant").isDisabled())

        n.parm("use_input_res").set(1)
        n.updateParmStates()
        self.assertTrue(n.parm("resx").isDisabled())
        self.assertTrue(n.parm("resy").isDisabled())

    def test_procedural_only_parms_hidden_for_scanned_source(self):
        n = self._make_node(64)
        proc_only = ("seed", "roughness_edge", "padding")
        shared = ("hardness", "bristle_detail", "rotation", "flip_x", "flip_y")

        n.parm("source").set("texture")
        n.updateParmStates()
        for p in proc_only:
            self.assertTrue(n.parm(p).isHidden(), f"{p} should be hidden for scanned source")
        for p in shared:
            self.assertFalse(n.parm(p).isHidden(), f"{p} should stay visible for scanned source")

        n.parm("source").set("procedural")
        n.updateParmStates()
        for p in proc_only + shared:
            self.assertFalse(n.parm(p).isHidden(), f"{p} should be visible for procedural source")

    def test_scanned_2k_atlases_and_procedural_source_differ(self):
        n = self._make_node(128)
        n.parm("mode").set("multiple")
        n.parm("atlas_layout").set("atlas_2x2")
        for fam in ("knife", "strokes", "clouds", "spots"):
            with self.subTest(mode="multiple", family=fam):
                n.parm("multiple_select").set(fam)
                n.parm("source").set("texture")
                tex = _read_layer(n, 0)
                n.parm("source").set("procedural")
                proc = _read_layer(n, 0)
                self.assertGreater(float(tex.max()), 0.5)
                self.assertGreater(float(numpy.abs(tex - proc).mean()), 0.01)

        n.parm("mode").set("single")
        for token in ("stain", "tornado", "oil", "straight_waves"):
            with self.subTest(mode="single", brush=token):
                n.parm("single_select").set(token)
                n.parm("source").set("texture")
                tex = _read_layer(n, 0)
                n.parm("source").set("procedural")
                proc = _read_layer(n, 0)
                self.assertGreater(float(tex.max()), 0.5)
                self.assertGreater(float(numpy.abs(tex - proc).mean()), 0.01)


if __name__ == "__main__":
    unittest.main()
