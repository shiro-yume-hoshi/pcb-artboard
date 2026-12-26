# -*- coding: utf-8 -*-
"""Image -> process layer masks / print artwork."""
from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

from .presets import Preset


def load_rgb(path) -> Image.Image:
    return Image.open(path).convert("RGB")


def _smooth(img: Image.Image, passes: int) -> Image.Image:
    out = img
    for _ in range(max(0, int(passes))):
        out = out.filter(ImageFilter.MedianFilter(3))
    return out


def _luma_sat(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    a = rgb.astype(np.float32)
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    sat = a.max(axis=2) - a.min(axis=2)
    return lum, sat


def _mask_to_rgb(mask: np.ndarray) -> Image.Image:
    """White shapes on a black RGB canvas -- the format the LCEDA image
    vectoriser expects (whiteAsBg + invert, as validated on the sample board)."""
    arr = np.zeros(mask.shape + (3,), np.uint8)
    arr[mask] = 255
    return Image.fromarray(arr)


def two_tone_masks(img: Image.Image, preset: Preset) -> Dict[str, Image.Image]:
    """Split an image into the gold (copper) and white-silkscreen masks.

    Everything brighter than ``ink_min_lum`` is ink; among it, neutral colours
    brighter than ``silk_min_lum`` become white silk, the rest becomes gold.
    The two masks are mutually exclusive by construction.
    """
    smoothed = _smooth(img.convert("RGB"), preset.denoise_passes)
    lum, sat = _luma_sat(np.asarray(smoothed))
    ink = lum >= preset.ink_min_lum
    silk = ink & (sat < preset.silk_max_sat) & (lum >= preset.silk_min_lum)
    gold = ink & ~silk
    return {"gold": _mask_to_rgb(gold), "silk": _mask_to_rgb(silk)}


def full_color_art(img: Image.Image, preset: Preset,
                   px_width: Optional[int] = None) -> Image.Image:
    """Resample the artwork for colour printing.

    Width defaults to the preset's nominal artwork width at 360 dpi. Aspect
    ratio is always preserved.
    """
    src = img.convert("RGB")
    if px_width is None:
        px_width = int(round(preset.art_width_mm / 25.4 * 360))
    px_width = max(16, int(px_width))
    px_height = max(1, int(round(px_width * src.size[1] / src.size[0])))
    return src.resize((px_width, px_height), Image.Resampling.LANCZOS)


def pixel_paths(mask_img):
    """Trace exact pixel edges in Cartesian coordinates, including interior rings."""
    import shapely as sh
    pixels = np.asarray(mask_img.convert("L"))[::-1] > 127
    rows, cols = np.where(np.diff(np.pad(pixels, ((0, 0), (1, 1))), axis=1))
    y = rows[::2]
    shape = sh.union_all(sh.box(cols[::2], y, cols[1::2], y + 1))
    paths = []
    for part in sh.get_parts(shape):
        for ring in sh.get_rings(part.simplify(0)):
            pts = np.asarray(ring.coords, dtype=int).ravel().tolist()
            paths.append(pts[:2] + ["L"] + pts[2:])
    return paths


def mask_stats(mask_img: Image.Image) -> dict:
    a = np.asarray(mask_img.convert("L"))
    on = int((a > 127).sum())
    total = int(a.size)
    return {"on_px": on, "total_px": total,
            "coverage": round(on / total, 4) if total else 0.0}


def effective_dpi(px_width: int, width_mm: float) -> float:
    return px_width / (width_mm / 25.4) if width_mm > 0 else 0.0
