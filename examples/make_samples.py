#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate original, copyright-free sample artwork for tests and demos.

Run from the repository root:

    python examples/make_samples.py

Outputs (examples/samples/):
    card_900x1800.png     tarot-card proportion, gold sun + rays, white moon + stars
    banner_1200x800.png   landscape banner, gold rings + white band
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE / "samples"

GOLD = (214, 162, 66)
GOLD_LIGHT = (236, 196, 104)
GOLD_DARK = (150, 104, 38)
WHITE = (244, 243, 238)
NAVY = (14, 18, 36)
NAVY_LIGHT = (34, 30, 58)


def _gradient(w: int, h: int, top, bottom) -> Image.Image:
    img = Image.new("RGB", (w, h), top)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(round(top[i] * (1 - t) + bottom[i] * t)) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def card(w: int = 900, h: int = 1800) -> Image.Image:
    img = _gradient(w, h, NAVY, NAVY_LIGHT)
    d = ImageDraw.Draw(img)
    cx = w // 2

    # gold sun disc with rays in the upper half
    sy, r = int(h * 0.30), int(w * 0.24)
    for i in range(16):
        a = 2 * math.pi * i / 16
        wdt = 0.06
        p1 = (cx + r * 1.25 * math.cos(a - wdt), sy + r * 1.25 * math.sin(a - wdt))
        p2 = (cx + r * 1.25 * math.cos(a + wdt), sy + r * 1.25 * math.sin(a + wdt))
        p3 = (cx + r * 1.75 * math.cos(a), sy + r * 1.75 * math.sin(a))
        d.polygon([p1, p2, p3], fill=GOLD_LIGHT)
    d.ellipse([cx - r, sy - r, cx + r, sy + r], fill=GOLD)
    d.ellipse([cx - r * 0.68, sy - r * 0.68, cx + r * 0.68, sy + r * 0.68], fill=GOLD_DARK)
    d.ellipse([cx - r * 0.42, sy - r * 0.42, cx + r * 0.42, sy + r * 0.42], fill=GOLD)

    # white crescent moon in the lower half (white layer composited with a mask)
    moon = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(moon)
    my, mr = int(h * 0.70), int(w * 0.20)
    md.ellipse([cx - mr, my - mr, cx + mr, my + mr], fill=255)
    md.ellipse([cx - mr + int(mr * 0.55), my - mr - int(mr * 0.25),
                cx + mr + int(mr * 0.55), my + mr - int(mr * 0.25)], fill=0)
    img.paste(Image.new("RGB", (w, h), WHITE), (0, 0), moon)

    # white stars (small neutral dots) and a gold border
    rng = random.Random(7)
    for _ in range(46):
        x, y = rng.randint(30, w - 30), rng.randint(30, h - 30)
        rr = rng.choice((3, 4, 5, 6))
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=WHITE)
    d.rectangle([18, 18, w - 19, h - 19], outline=GOLD, width=6)
    d.rectangle([34, 34, w - 35, h - 35], outline=GOLD_LIGHT, width=3)

    # title band (white) with gold caption blocks
    band_y = int(h * 0.88)
    d.rectangle([w * 0.20, band_y, w * 0.80, band_y + 64], fill=WHITE)
    for i in range(7):
        bx = w * 0.24 + i * w * 0.076
        d.rectangle([bx, band_y + 20, bx + 26, band_y + 44], fill=NAVY)
    return img


def banner(w: int = 1200, h: int = 800) -> Image.Image:
    img = _gradient(w, h, (10, 22, 34), (28, 22, 44))
    d = ImageDraw.Draw(img)
    cx, cy = w // 2, h // 2
    for i, r in enumerate((330, 250, 170, 90)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=GOLD if i % 2 == 0 else GOLD_LIGHT, width=18)
    d.rectangle([0, cy - 24, w, cy + 24], fill=WHITE)
    d.rectangle([0, cy - 24, w, cy + 24], outline=NAVY, width=4)
    for x in range(60, w, 120):
        d.ellipse([x - 10, cy - 10, x + 10, cy + 10], fill=GOLD_DARK)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    items = {"card_900x1800.png": card(), "banner_1200x800.png": banner()}
    for name, im in items.items():
        p = OUT / name
        im.save(p, optimize=True)
        print(f"{p.relative_to(HERE.parent)}  {im.size[0]}x{im.size[1]}  {p.stat().st_size} B")


if __name__ == "__main__":
    main()
