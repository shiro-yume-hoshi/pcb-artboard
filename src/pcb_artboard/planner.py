# -*- coding: utf-8 -*-
"""Turn (image size, preset) into a complete, JSON-serialisable build plan."""
from __future__ import annotations

import math

from typing import Any, Dict, List, Optional

from . import geometry as geo
from .imaging import effective_dpi
from .presets import get_preset

DEFAULT_PRINT_PX_PER_MM = 360 / 25.4


def build_plan(preset_id: str, px_width: int, px_height: int, *,
               art_width_mm: Optional[float] = None,
               margin_mm: Optional[float] = None,
               corner_radius_mm: Optional[float] = None,
               px_per_mm_print: float = DEFAULT_PRINT_PX_PER_MM) -> Dict[str, Any]:
    if px_width <= 0 or px_height <= 0:
        raise ValueError("image has no pixels")
    preset = get_preset(preset_id)

    art_w = float(art_width_mm if art_width_mm is not None else preset.art_width_mm)
    margin = float(margin_mm if margin_mm is not None else preset.margin_mm)
    corner = float(corner_radius_mm if corner_radius_mm is not None else preset.corner_radius_mm)
    if not all(math.isfinite(v) for v in (art_w, margin, corner, px_per_mm_print)):
        raise ValueError("Dimensions must be finite")
    if art_w <= 0 or margin < 0 or corner < 0 or px_per_mm_print <= 0:
        raise ValueError("Width and resolution must be positive; margin and radius must be non-negative")

    art_h = round(art_w * px_height / px_width, 3)
    if art_h <= 0 or not math.isfinite(art_h):
        raise ValueError("Artwork height is outside supported precision")
    board_w = round(art_w + 2 * margin, 3)
    board_h = round(art_h + 2 * margin, 3)
    corner = min(corner, board_w / 2, board_h / 2)

    warnings: List[str] = []
    dpi = effective_dpi(px_width, art_w)
    if preset.mode == "full_color" and dpi < 300:
        warnings.append(
            f"源图有效分辨率约 {dpi:.0f} dpi（建议 ≥300 dpi），彩印细节可能偏软")
    if preset.mode == "two_tone" and px_width < 600:
        warnings.append(
            f"源图宽仅 {px_width} px，版画轮廓可能丢失细节（建议 ≥600 px）")

    outline_pts = geo.board_outline(board_w, board_h, corner)

    frame = None
    if preset.frame is not None:
        f = preset.frame
        inset = min(f.inset_mm, board_w / 2 - 0.1, board_h / 2 - 0.1)
        rad = min(f.radius_mm, board_w / 2 - inset, board_h / 2 - inset)
        fpts = geo.frame_outline(board_w, board_h, inset, rad)
        frame = {
            "inset_mm": round(inset, 4),
            "width_mm": f.width_mm,
            "radius_mm": round(rad, 4),
            "points_mm": [[round(x, 4), round(y, 4)] for x, y in fpts],
            "copper_line_mil": preset.copper_line_mil,
            "mask_line_mil": preset.mask_line_mil,
        }

    if preset.mode == "two_tone":
        layers = [
            {"role": "copper_gold", "layer_id": 1, "kind": "vector_image", "source": "gold"},
            {"role": "mask_opening", "layer_id": 5, "kind": "vector_image", "source": "gold"},
            {"role": "silk_white", "layer_id": 3, "kind": "vector_image", "source": "silk"},
        ]
    else:
        layers = [
            {"role": "color_print", "layer_id": 3, "kind": "object_image", "source": "art"},
        ]
        if frame is not None:
            layers += [
                {"role": "copper_gold", "layer_id": 1, "kind": "frame_ring", "source": "frame",
                 "line_mil": preset.copper_line_mil},
                {"role": "mask_opening", "layer_id": 5, "kind": "frame_ring", "source": "frame",
                 "line_mil": preset.mask_line_mil},
            ]

    art_px = max(16, int(round(art_w * px_per_mm_print)))
    art_px_h = max(1, int(round(art_px * px_height / px_width)))

    return {
        "preset": preset.id,
        "title": preset.title,
        "mode": preset.mode,
        "process": preset.process,
        "board_mm": [board_w, board_h],
        "board_mil": [round(board_w * geo.MIL_PER_MM), round(board_h * geo.MIL_PER_MM)],
        "art": {
            "x_mm": margin,
            "y_mm": margin,
            "w_mm": art_w,
            "h_mm": art_h,
            "start_x_mil": round(margin * geo.MIL_PER_MM, 4),
            "start_y_mil": round((margin + art_h) * geo.MIL_PER_MM, 4),  # top edge, y-up
            "w_mil": round(art_w * geo.MIL_PER_MM, 4),
            "h_mil": round(art_h * geo.MIL_PER_MM, 4),
            "print_px": [art_px, art_px_h],
        },
        "corner_radius_mm": corner,
        "outline": {
            "layer_id": 11,
            "line_mil": preset.outline_line_mil,
            "points_mm": [[round(x, 4), round(y, 4)] for x, y in outline_pts],
        },
        "frame": frame,
        "layers": layers,
        "exposed_copper": preset.exposed_copper,
        "trace": list(preset.trace),
        "silk_opts": ({"defaultColor": "#000000", "baseColor": "#FFFFFF"}
                      if preset.mode == "full_color" else None),
        "warnings": warnings,
        "source_px": [int(px_width), int(px_height)],
        "effective_dpi": round(dpi, 1),
    }
