"""Preset table checks for AX Smart Mask. Runs without Houdini."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "python"))
import ax_smart_mask as sm


class PresetTableTest(unittest.TestCase):
    def test_count_and_names(self):
        self.assertEqual(len(sm.PRESETS), 24)
        self.assertNotIn(sm.CUSTOM, sm.PRESETS)
        self.assertIn(sm.DEFAULT_PRESET, sm.PRESETS)
        labels = [label for label, _ in sm.PRESETS.values()]
        self.assertEqual(len(labels), len(set(labels)))

    def test_overrides_are_known_and_in_range(self):
        for token, (_, values) in sm.PRESETS.items():
            for name, value in values.items():
                with self.subTest(preset=token, parm=name):
                    self.assertIn(name, sm.DEFAULTS)
                    _, low, high = sm.SPECS[name]
                    self.assertTrue(low <= value <= high, value)

    def test_menu_lists_custom_first(self):
        menu = sm.preset_menu(None)
        self.assertEqual(menu[:2], [sm.CUSTOM, "Custom"])
        self.assertEqual(menu[2::2], list(sm.PRESETS))


if __name__ == "__main__":
    unittest.main()
