# -*- coding: utf-8 -*-
import unittest

import numpy as np
from PIL import Image, ImageDraw

from pcb_artboard.imaging import (effective_dpi, full_color_art, mask_stats,
                                  two_tone_masks)
from pcb_artboard.presets import get_preset


def sample_image() -> Image.Image:
    im = Image.new("RGB", (100, 100), (10, 10, 10))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 40, 40], fill=(230, 230, 230))   # bright neutral -> silk
    d.rectangle([60, 10, 90, 40], fill=(200, 60, 30))     # bright saturated -> gold
    d.rectangle([10, 60, 40, 90], fill=(60, 60, 60))      # dark grey -> nothing
    d.rectangle([60, 60, 90, 90], fill=(90, 200, 220))    # bright saturated -> gold
    return im


class ImagingTest(unittest.TestCase):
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
