# -*- coding: utf-8 -*-
import unittest

from pcb_artboard.planner import build_plan


class PlannerTest(unittest.TestCase):
    def test_gold_plan(self):
        plan = build_plan("gold", 1000, 1913)
        self.assertEqual(plan["preset"], "gold")
        self.assertEqual(plan["mode"], "two_tone")
        self.assertEqual(plan["board_mm"], [100.0, 191.3])
        self.assertEqual(plan["board_mil"], [3937, 7531])
        self.assertEqual([l["layer_id"] for l in plan["layers"]], [1, 5, 3])
        self.assertEqual([l["role"] for l in plan["layers"]],
                         ["copper_gold", "mask_opening", "silk_white"])
        self.assertEqual(plan["outline"]["layer_id"], 11)
        self.assertIsNone(plan["frame"])
        self.assertEqual(plan["warnings"], [])
        self.assertAlmostEqual(plan["art"]["start_y_mil"], 7531.0, delta=1.0)
        self.assertEqual(plan["art"]["start_x_mil"], 0.0)

    def test_color_plan(self):
        plan = build_plan("color", 1417, 2711)
        self.assertEqual(plan["mode"], "full_color")
        self.assertEqual(plan["board_mm"], [100.0, 187.667])
        self.assertEqual([l["role"] for l in plan["layers"]],
                         ["color_print", "copper_gold", "mask_opening"])
        self.assertEqual([l["layer_id"] for l in plan["layers"]], [3, 1, 5])
        self.assertIsNotNone(plan["frame"])
        self.assertEqual(plan["warnings"], [])
        self.assertGreater(plan["effective_dpi"], 300)
        self.assertEqual(plan["silk_opts"], {"defaultColor": "#000000", "baseColor": "#FFFFFF"})

    def test_low_resolution_warnings(self):
        color = build_plan("color", 200, 400)
        self.assertTrue(any("dpi" in w for w in color["warnings"]))
        gold = build_plan("gold", 300, 600)
        self.assertTrue(any("px" in w for w in gold["warnings"]))

    def test_overrides(self):
        plan = build_plan("gold", 1000, 1000, art_width_mm=80.0, corner_radius_mm=4.0)
        self.assertEqual(plan["board_mm"], [80.0, 80.0])
        self.assertEqual(plan["corner_radius_mm"], 4.0)
        # corner radius is clamped to half of the shorter side
        big = build_plan("gold", 1000, 1000, art_width_mm=80.0, corner_radius_mm=400.0)
        self.assertEqual(big["corner_radius_mm"], 40.0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            build_plan("gold", 0, 100)
        with self.assertRaises(ValueError):
            build_plan("gold", 100, 100, margin_mm=-1)
        with self.assertRaises(KeyError):
            build_plan("nope", 100, 100)


if __name__ == "__main__":
    unittest.main()
