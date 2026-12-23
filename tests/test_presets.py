# -*- coding: utf-8 -*-
import unittest

from pcb_artboard.presets import PRESETS, get_preset, list_presets


class PresetsTest(unittest.TestCase):
    def test_registry_ids(self):
        self.assertEqual(set(PRESETS), {"gold", "color"})
        self.assertEqual([p["id"] for p in list_presets()], ["gold", "color"])

    def test_gold_is_full_bleed_two_tone(self):
        p = get_preset("gold")
        self.assertEqual(p.mode, "two_tone")
        self.assertEqual(p.margin_mm, 0.0)
        self.assertIsNone(p.frame)
        self.assertTrue(p.exposed_copper)

    def test_color_has_frame_and_margin(self):
        p = get_preset("color")
        self.assertEqual(p.mode, "full_color")
        self.assertEqual(p.margin_mm, 2.0)
        self.assertIsNotNone(p.frame)
        self.assertEqual(p.frame.inset_mm, 1.2)
        self.assertGreater(p.mask_line_mil, p.copper_line_mil)

    def test_unknown_preset(self):
        with self.assertRaises(KeyError) as ctx:
            get_preset("nope")
        self.assertIn("gold", str(ctx.exception))

    def test_json_friendly(self):
        for p in list_presets():
            for key in ("id", "title", "mode", "process", "art_width_mm"):
                self.assertIn(key, p)


if __name__ == "__main__":
    unittest.main()
