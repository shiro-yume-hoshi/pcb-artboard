# -*- coding: utf-8 -*-
"""Geometry helpers.

All coordinates are millimetres with the origin at the board's bottom-left
corner and y pointing up -- the same convention the LCEDA PCB editor uses.
"""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

MIL_PER_MM = 39.37007874015748
MM_PER_MIL = 0.0254

Point = Tuple[float, float]


def mm_to_mil(value: float) -> float:
    return value * MIL_PER_MM


def rounded_rect_points(cx: float, cy: float, hw: float, hh: float, r: float,
                        seg: int = 8) -> List[Point]:
    """Closed rounded-rectangle outline, clockwise in y-up space.

    Starts on the right edge just above the bottom-right corner, then walks
    top-right -> top-left -> bottom-left -> bottom-right. This is the vertex
    order the sample boards were verified with in LCEDA Pro.
    """
    r = max(0.0, min(r, hw, hh))
    if r <= 0.0:
        return [(cx + hw, cy - hh), (cx + hw, cy + hh),
                (cx - hw, cy + hh), (cx - hw, cy - hh)]
    pts: List[Point] = [(cx + hw, cy - hh + r)]

    def arc(ox: float, oy: float, a0: float, a1: float) -> None:
        for i in range(seg + 1):
            a = math.radians(a0 + (a1 - a0) * i / seg)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))

    arc(cx + hw - r, cy + hh - r, 0, 90)      # top-right
    arc(cx - hw + r, cy + hh - r, 90, 180)    # top-left
    arc(cx - hw + r, cy - hh + r, 180, 270)   # bottom-left
    arc(cx + hw - r, cy - hh + r, 270, 360)   # bottom-right
    return pts


def board_outline(width_mm: float, height_mm: float, corner_radius_mm: float = 0.0,
                  seg: int = 8) -> List[Point]:
    """Board outline (layer 11) centred on the board."""
    return rounded_rect_points(width_mm / 2, height_mm / 2,
                               width_mm / 2, height_mm / 2, corner_radius_mm, seg)


def frame_outline(width_mm: float, height_mm: float, inset_mm: float,
                  radius_mm: float, seg: int = 8) -> List[Point]:
    """Inset rounded rectangle used as the ENIG frame centre line."""
    return rounded_rect_points(width_mm / 2, height_mm / 2,
                               width_mm / 2 - inset_mm, height_mm / 2 - inset_mm,
                               radius_mm, seg)


def polygon_area(points: Sequence[Point]) -> float:
    if len(points) < 3:
        return 0.0
    s = 0.0
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def bbox(points: Sequence[Point]):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def points_to_path(points: Sequence[Point], decimals: int = 4) -> list:
    """Flat [x0, y0, 'L', x1, y1, x2, y2, ...] path in mil for
    eda.pcb_MathPolygon.createPolygon."""
    out: list = []
    for i, (x, y) in enumerate(points):
        out.append(round(mm_to_mil(x), decimals))
        out.append(round(mm_to_mil(y), decimals))
        if i == 0:
            out.append("L")
    return out
