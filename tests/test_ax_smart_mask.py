"""Preset table checks for AX Smart Mask. Runs without Houdini."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "python"))
import ax_smart_mask as sm


class PresetTableTest(unittest.TestCase):
    def test_count_and_names(self):
        self.assertEqual(len(sm.PRESETS), 18)
        self.assertIn(sm.DEFAULT_PRESET, sm.PRESETS)
        labels = [preset[0] for preset in sm.PRESETS.values()]
        self.assertEqual(len(labels), len(set(labels)))

    def test_defaults_are_in_range(self):
        for name, (_, default, low, high) in sm.SPECS.items():
            with self.subTest(parm=name):
                self.assertTrue(low <= default <= high)

    def test_presets_only_set_sliders_they_show(self):
        for token, (_, own, values) in sm.PRESETS.items():
            self.assertFalse(set(own) & set(sm.SHARED), token)
            for name in own:
                self.assertIn(name, sm.SPECS)
            for name, value in values.items():
                with self.subTest(preset=token, parm=name):
                    self.assertIn(name, sm.visible_sliders(token))
                    _, _, low, high = sm.SPECS[name]
                    self.assertTrue(low <= value <= high, value)

    def test_every_slider_is_used(self):
        used = set(sm.SHARED).union(*(preset[1] for preset in sm.PRESETS.values()))
        self.assertEqual(used, set(sm.SPECS))


if __name__ == "__main__":
    unittest.main()
