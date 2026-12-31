"""Preset table checks for AX Stylization. Runs without Houdini."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "python"))
import ax_stylization as st


class PresetTableTest(unittest.TestCase):
    def test_count_and_names(self):
        self.assertEqual(len(st.PRESETS), 34)
        self.assertNotIn(st.CUSTOM, st.PRESETS)
        self.assertIn(st.DEFAULT_PRESET, st.PRESETS)
        labels = [label for label, _ in st.PRESETS.values()]
        self.assertEqual(len(labels), len(set(labels)))

    def test_overrides_are_known_and_in_range(self):
        for token, (_, values) in st.PRESETS.items():
            for name, value in values.items():
                with self.subTest(preset=token, parm=name):
                    self.assertIn(name, st.DEFAULTS)
                    default, low, high = st.SPECS[name]
                    if isinstance(default, tuple):
                        self.assertIsInstance(value, tuple)
                        self.assertEqual(len(value), len(default))
                        for ch in value:
                            self.assertTrue(low <= ch <= high, value)
                    else:
                        self.assertTrue(low <= value <= high, value)

    def test_defaults_in_range(self):
        for name, (default, low, high) in st.SPECS.items():
            with self.subTest(parm=name):
                if isinstance(default, tuple):
                    for ch in default:
                        self.assertTrue(low <= ch <= high, default)
                else:
                    self.assertTrue(low <= default <= high, default)

    def test_menu_lists_custom_first(self):
        menu = st.preset_menu(None)
        self.assertEqual(menu[:2], [st.CUSTOM, "Custom"])
        self.assertEqual(menu[2::2], list(st.PRESETS))

    def test_randomized_values_in_range(self):
        import random

        rng = random.Random(42)
        for trial in range(10):
            vals, seed = st.randomized_values(rng=rng, has_stamp=(trial % 2 == 0))
            self.assertTrue(1 <= seed <= 1000)
            self.assertEqual(set(vals.keys()), set(st.SPECS.keys()))
            for name, value in vals.items():
                default, low, high = st.SPECS[name]
                if isinstance(default, tuple):
                    self.assertEqual(len(value), len(default), name)
                    for ch in value:
                        self.assertTrue(low <= ch <= high, (name, value))
                else:
                    self.assertTrue(low <= value <= high, (name, value))


if __name__ == "__main__":
    unittest.main()
