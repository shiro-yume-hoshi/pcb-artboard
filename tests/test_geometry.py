# -*- coding: utf-8 -*-
import math
import unittest

from pcb_artboard import geometry as geo


class GeometryTest(unittest.TestCase):
    def test_rect_without_radius(self):
        pts = geo.rounded_rect_points(50, 50, 50, 50, 0)
        self.assertEqual(pts, [(100, 0), (100, 100), (0, 100), (0, 0)])

    def test_rounded_rect_count_and_bounds(self):
        pts = geo.board_outline(100, 191.3, 3.0, seg=8)
        self.assertEqual(len(pts), 1 + 4 * (8 + 1))
        x0, y0, x1, y1 = geo.bbox(pts)
        self.assertAlmostEqual(x0, 0.0, places=6)
        self.assertAlmostEqual(x1, 100.0, places=6)
        self.assertAlmostEqual(y0, 0.0, places=6)
        self.assertAlmostEqual(y1, 191.3, places=6)

    def test_rounded_rect_area(self):
        pts = geo.board_outline(100, 191.3, 3.0, seg=16)
        expected = 100 * 191.3 - (4 - math.pi) * 3.0 ** 2
        self.assertAlmostEqual(geo.polygon_area(pts), expected, delta=expected * 0.001)

    def test_radius_is_clamped(self):
        pts = geo.rounded_rect_points(5, 5, 5, 5, 50, seg=4)
        x0, y0, x1, y1 = geo.bbox(pts)
        self.assertAlmostEqual(x0, 0.0, places=6)
        self.assertAlmostEqual(x1, 10.0, places=6)

    def test_frame_inset(self):
        pts = geo.frame_outline(100, 80, 2.0, 1.0)
        x0, y0, x1, y1 = geo.bbox(pts)
        self.assertAlmostEqual(x0, 2.0, places=6)
        self.assertAlmostEqual(x1, 98.0, places=6)
        self.assertAlmostEqual(y0, 2.0, places=6)
        self.assertAlmostEqual(y1, 78.0, places=6)

    def test_path_format(self):
        path = geo.points_to_path([(1, 2), (3, 4), (5, 6)])
        self.assertEqual(path, [39.3701, 78.7402, "L", 118.1102, 157.4803, 196.8504, 236.2205])
        self.assertEqual(path[2], "L")
        self.assertAlmostEqual(path[0], 39.3701, places=4)     # 1 mm in mil
        self.assertAlmostEqual(path[1], 78.7402, places=4)     # 2 mm in mil
        self.assertEqual([v for v in path if v == "L"], ["L"])


if __name__ == "__main__":
    unittest.main()
