# -*- coding: utf-8 -*-
"""Process presets for decorative PCB artboards."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass(frozen=True)
class Frame:
    """A thin ENIG outline drawn as copper + matching solder-mask opening."""

    inset_mm: float      # distance from the board edge to the frame centre line
    width_mm: float      # copper line width
    radius_mm: float     # corner radius of the frame centre line


@dataclass(frozen=True)
class Preset:
    id: str
    title: str
    summary: str
    mode: str                    # "two_tone" | "full_color"
    process: str                 # one-line ordering note for the fab
    art_width_mm: float          # nominal artwork width
    margin_mm: float             # mask margin around the artwork
    corner_radius_mm: float
    exposed_copper: bool = True  # copper artwork exists and must be mask-opened
    frame: Optional[Frame] = None
    ink_min_lum: int = 95        # two_tone: anything brighter is "ink"
    silk_min_lum: int = 125      # two_tone: bright neutral pixels become white silk
    silk_max_sat: int = 55       # two_tone: saturation ceiling for "neutral"
    denoise_passes: int = 1      # 3x3 median passes before thresholding
    # Our masks are white foreground on black. Explicitly select and invert
    # the EDA white-background convention, or the entire background is traced.
    trace: tuple = (0.6, 0.4, 0.4, 2, True, True)
    copper_line_mil: int = 16
    mask_line_mil: int = 20      # mask opening is wider than copper so it always clears it
    outline_line_mil: int = 10


GOLD = Preset(
    id="gold",
    title="黑油沉金版画",
    summary="黑色阻焊打底；亮部做沉金图形（铜 + 同形阻焊开窗），中性高光做白色丝印，双色版画质感。",
    mode="two_tone",
    process="2 层 FR-4 · 1.6 mm · 黑油 · 沉金 · 白丝印",
    art_width_mm=100.0,
    margin_mm=0.0,
    corner_radius_mm=0.0,
)

COLOR = Preset(
    id="color",
    title="白油全彩丝印",
    summary="白阻焊做彩印底，整幅图走彩色丝印制造层；四周留白边并内嵌一圈沉金细框，圆角板。",
    mode="full_color",
    process="2 层 FR-4 · 1.6 mm · 白油黑字 · 彩色丝印 + 沉金",
    art_width_mm=96.0,
    margin_mm=2.0,
    corner_radius_mm=3.0,
    frame=Frame(inset_mm=1.2, width_mm=0.4, radius_mm=2.5),
)

PRESETS = {p.id: p for p in (GOLD, COLOR)}


def get_preset(preset_id: str) -> Preset:
    try:
        return PRESETS[preset_id]
    except KeyError:
        raise KeyError(f"unknown preset '{preset_id}', available: {', '.join(PRESETS)}") from None


def list_presets():
    """JSON-friendly description of every preset."""
    return [asdict(p) for p in PRESETS.values()]
