# -*- coding: utf-8 -*-
import unittest

import numpy as np
from PIL import Image, ImageDraw

from pcb_artboard.imaging import (effective_dpi, full_color_art, mask_stats,
                                  relief_masks, two_tone_masks)
from pcb_artboard.presets import get_preset


class PixelPathsTest(unittest.TestCase):
    def test_hole_and_disjoint_regions(self):
        from pcb_artboard.imaging import pixel_paths
        from shapely import Polygon
        mask = Image.new("L", (10, 10))
        d = ImageDraw.Draw(mask)
        d.rectangle((0, 0, 4, 4), fill=255)
        d.rectangle((1, 1, 3, 3), fill=0)
        d.point((8, 8), fill=255)
        shapes = []
        for path in pixel_paths(mask):
            self.assertEqual(path.pop(2), "L")
            shapes.append(Polygon(list(zip(path[::2], path[1::2]))))
        self.assertEqual(sorted(p.area for p in shapes), [1, 9, 25])
        self.assertIn((8, 1, 9, 2), [p.bounds for p in shapes])


def sample_image() -> Image.Image:
    im = Image.new("RGB", (100, 100), (10, 10, 10))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 40, 40], fill=(230, 230, 230))   # bright neutral -> silk
    d.rectangle([60, 10, 90, 40], fill=(200, 60, 30))     # bright saturated -> gold
    d.rectangle([10, 60, 40, 90], fill=(60, 60, 60))      # dark grey -> nothing
    d.rectangle([60, 60, 90, 90], fill=(90, 200, 220))    # bright saturated -> gold
    return im


class ImagingTest(unittest.TestCase):
    def test_relief_preserves_dark_eye_line_and_highlights(self):
        source = Image.new("RGB", (100, 100), (235, 175, 125))
        ImageDraw.Draw(source).rectangle((32, 48, 66, 51), fill=(160, 100, 70))
        masks = relief_masks(source, get_preset("gold"), (10, 10, 90, 90), 8)
        gold, silk = [np.asarray(masks[k])[..., 0] > 0 for k in ("gold", "silk")]
        self.assertEqual(gold.shape, (50, 50))
        self.assertFalse((gold & silk).any())
        self.assertTrue(gold[0, 0])
        self.assertTrue(silk[20, 25])
        self.assertFalse((gold | silk)[24, 25])
        near_ink = np.lib.stride_tricks.sliding_window_view(np.pad(silk, 1), (3, 3)).any(axis=(-1, -2))
        self.assertFalse((gold & near_ink).any())
        a, b, c, d = gold[:-1, :-1], gold[:-1, 1:], gold[1:, :-1], gold[1:, 1:]
        self.assertFalse(((a == d) & (b == c) & (a != b)).any())

    def test_relief_rejects_bad_box(self):
        for box in ((1, 0, 1, 90), (0, -1, 80, 60), (0, 1, 80, 101)):
            with self.assertRaises(ValueError):
                relief_masks(sample_image(), get_preset("gold"), box, 50)

    def test_two_tone_split(self):
        masks = two_tone_masks(sample_image(), get_preset("gold"))
        gold = np.asarray(masks["gold"])[..., 0] > 127
        silk = np.asarray(masks["silk"])[..., 0] > 127
        # bright neutral block -> silk only
        self.assertTrue(silk[25, 25])
        self.assertFalse(gold[25, 25])
        # bright saturated blocks -> gold only
        self.assertTrue(gold[25, 75])
        self.assertFalse(silk[25, 75])
        self.assertTrue(gold[75, 75])
        self.assertFalse(silk[75, 75])
        # dark neutral block and background -> neither
        self.assertFalse(gold[75, 25] or silk[75, 25])
        self.assertFalse(gold[5, 5] or silk[5, 5])

    def test_masks_are_exclusive_and_cover(self):
        masks = two_tone_masks(sample_image(), get_preset("gold"))
        g = np.asarray(masks["gold"])[..., 0] > 127
        s = np.asarray(masks["silk"])[..., 0] > 127
        self.assertFalse((g & s).any())
        self.assertAlmostEqual(float((g | s).mean()), float(g.mean() + s.mean()), places=9)
        self.assertGreater(mask_stats(masks["gold"])["coverage"], 0.1)
        self.assertGreater(mask_stats(masks["silk"])["coverage"], 0.05)

    def test_masks_are_white_on_black_rgb(self):
        masks = two_tone_masks(sample_image(), get_preset("gold"))
        a = np.asarray(masks["gold"])
        self.assertEqual(a.shape, (100, 100, 3))
        self.assertEqual(int(a[5, 5].max()), 0)
        self.assertEqual(int(a[25, 75].min()), 255)

    def test_full_color_keeps_aspect(self):
        src = Image.new("RGB", (100, 200), (10, 20, 30))
        out = full_color_art(src, get_preset("color"), px_width=200)
        self.assertEqual(out.size, (200, 400))
        out_default = full_color_art(src, get_preset("color"))
        self.assertEqual(out_default.size[0], round(96.0 / 25.4 * 360))
        self.assertEqual(out_default.size[1], out_default.size[0] * 2)

    def test_effective_dpi(self):
        self.assertAlmostEqual(effective_dpi(960, 96.0), 254.0, places=6)
        self.assertEqual(effective_dpi(100, 0), 0.0)


if __name__ == "__main__":
    unittest.main()
