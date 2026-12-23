# -*- coding: utf-8 -*-
"""Offline design-for-manufacture checks for an exported Gerber archive.

The checks are deliberately evidence-based: they look at what actually ended
up in each Gerber layer, not at what the editor was asked to draw. The headline
case is the one that bit us on a real board: copper art on the top layer with
no openings on the top solder-mask layer, which means the mask ink would cover
the ENIG gold completely.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

_COORD_RE = re.compile(r"X(-?\d+)Y(-?\d+)D0[123]\*")
_FS_RE = re.compile(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%")

LAYER_BY_SUFFIX = {
    ".GTL": ("copper_top", "顶层线路"),
    ".GBL": ("copper_bottom", "底层线路"),
    ".GTO": ("silk_top", "顶层丝印"),
    ".GBO": ("silk_bottom", "底层丝印"),
    ".GTS": ("mask_top", "顶层阻焊"),
    ".GBS": ("mask_bottom", "底层阻焊"),
    ".GKO": ("outline", "板框"),
    ".GDD": ("drill_drawing", "钻孔图"),
    ".FCTS": ("color_silk_top", "顶层彩色丝印"),
    ".FCBS": ("color_silk_bottom", "底层彩色丝印"),
    ".FCBO": ("color_outline", "彩色板框"),
    ".FCBM": ("color_outline_mark", "彩色板框标记"),
}

MIN_COLOR_BYTES = 20_000


@dataclass
class LayerStat:
    key: str
    name: str
    file: str
    suffix: str
    size: int
    coords: int
    regions: int
    populated: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Check:
    id: str
    level: str            # pass | warn | fail
    message: str
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DfmReport:
    gerber: str
    ok: bool
    checks: List[Check]
    layers: Dict[str, LayerStat]
    board_bbox_mm: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gerber": self.gerber,
            "ok": self.ok,
            "checks": [c.to_dict() for c in self.checks],
            "layers": {k: v.to_dict() for k, v in self.layers.items()},
            "board_bbox_mm": self.board_bbox_mm,
        }

    def to_markdown(self) -> str:
        lines = [f"# DFM 报告：{'通过' if self.ok else '未通过'}", "",
                 f"文件：`{self.gerber}`", "",
                 "| 检查项 | 结果 | 说明 |", "|---|---|---|"]
        mark = {"pass": "✅ pass", "warn": "⚠️ warn", "fail": "❌ fail"}
        for c in self.checks:
            lines.append(f"| `{c.id}` | {mark.get(c.level, c.level)} | {c.message} |")
        if self.board_bbox_mm:
            lines += ["", f"板框包围盒（mm）：{self.board_bbox_mm}"]
        return "\n".join(lines) + "\n"


def _suffix(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return "." + base.rsplit(".", 1)[1].upper() if "." in base else ""


def inspect_gerber(zip_path: Any) -> Dict[str, LayerStat]:
    layers: Dict[str, LayerStat] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            suffix = _suffix(info.filename)
            mapped = LAYER_BY_SUFFIX.get(suffix)
            if mapped is None:
                continue
            key, label = mapped
            raw = zf.read(info.filename)
            text = raw.decode("utf-8", "ignore")
            coords = len(_COORD_RE.findall(text))
            regions = text.count("G36*")
            layers[key] = LayerStat(
                key=key, name=label, file=info.filename, suffix=suffix,
                size=len(raw), coords=coords, regions=regions,
                populated=(coords > 0 or regions > 0),
            )
    return layers


def _bbox_mm(zip_path: Any, outline: LayerStat) -> Optional[List[float]]:
    with zipfile.ZipFile(zip_path) as zf:
        raw = zf.read(outline.file)
    text = raw.decode("utf-8", "ignore")
    m = _FS_RE.search(text)
    xdec = int(m.group(2)) if m else 5
    ydec = int(m.group(4)) if m else 5
    pts = _COORD_RE.findall(text)
    if not pts:
        return None
    xs = [int(x) / (10 ** xdec) for x, _ in pts]
    ys = [int(y) / (10 ** ydec) for _, y in pts]
    return [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)]


def check_gerber(zip_path: Any, plan: Optional[Dict[str, Any]] = None,
                 min_color_bytes: int = MIN_COLOR_BYTES) -> DfmReport:
    zip_path = Path(zip_path)
    if not zip_path.exists():
        raise FileNotFoundError(f"Gerber archive not found: {zip_path}")
    layers = inspect_gerber(zip_path)
    checks: List[Check] = []
    bbox: Optional[List[float]] = None

    # 1) outline
    outline = layers.get("outline")
    if outline is None or not outline.populated:
        checks.append(Check("outline_present", "fail",
                            "Gerber 包里没有可用的板框层（.GKO）",
                            {"present": outline is not None,
                             "size": outline.size if outline else 0}))
    else:
        bbox = _bbox_mm(zip_path, outline)
        checks.append(Check("outline_present", "pass",
                            f"板框层存在（{outline.coords} 个坐标图元）",
                            {"size": outline.size, "coords": outline.coords}))

    # 2) board size vs plan
    if bbox is not None and plan and plan.get("board_mm"):
        exp_w, exp_h = plan["board_mm"]
        got_w = round(bbox[2] - bbox[0], 3)
        got_h = round(bbox[3] - bbox[1], 3)
        diff = max(abs(got_w - exp_w), abs(got_h - exp_h))
        lvl = "pass" if diff <= 0.3 else "warn"
        checks.append(Check("board_size", lvl,
                            f"板框尺寸 {got_w} × {got_h} mm，计划 {exp_w} × {exp_h} mm",
                            {"got_mm": [got_w, got_h], "expected_mm": [exp_w, exp_h], "max_diff_mm": round(diff, 3)}))

    # 3) colour silkscreen layer (full-colour preset)
    expect_color = bool(plan and plan.get("mode") == "full_color")
    color = layers.get("color_silk_top")
    if expect_color:
        if color is None:
            checks.append(Check("color_print_layer", "fail",
                                "缺少顶层彩色丝印制造层（Fabrication_ColorfulTopSilkscreen.FCTS）", {}))
        elif color.size < min_color_bytes:
            checks.append(Check("color_print_layer", "fail",
                                f"顶层彩色丝印层过小（{color.size} B < {min_color_bytes} B），可能没有印上内容",
                                {"size": color.size}))
        else:
            checks.append(Check("color_print_layer", "pass",
                                f"顶层彩色丝印层存在（{color.size} B）",
                                {"size": color.size, "coords": color.coords}))
    elif plan is None and color is not None and color.size >= min_color_bytes:
        checks.append(Check("color_print_layer", "pass",
                            f"检测到顶层彩色丝印层（{color.size} B）", {"size": color.size}))

    # 4) exposed copper must be mask-opened
    copper = layers.get("copper_top")
    mask = layers.get("mask_top")
    if plan is not None:
        expect_copper = any(l.get("role") == "copper_gold" for l in plan.get("layers", []))
        need_open = bool(plan.get("exposed_copper", expect_copper))
    else:
        expect_copper = bool(copper and copper.populated)
        need_open = expect_copper

    if expect_copper:
        if copper is None or not copper.populated:
            checks.append(Check("exposed_copper", "fail",
                                "计划里有沉金铜图形，但顶层线路层（.GTL）为空",
                                {"copper_size": copper.size if copper else 0,
                                 "copper_coords": copper.coords if copper else 0}))
        elif mask is None or not mask.populated:
            checks.append(Check("exposed_copper", "fail",
                                "顶层阻焊层没有开窗（.GTS 只有文件头）：铜会被阻焊油完全盖住，沉金不会露出",
                                {"copper_coords": copper.coords, "copper_size": copper.size,
                                 "mask_size": mask.size if mask else 0,
                                 "mask_coords": mask.coords if mask else 0}))
        else:
            ratio = mask.coords / max(1, copper.coords)
            if ratio < 0.5:
                checks.append(Check("exposed_copper", "warn",
                                    f"阻焊开窗图元数（{mask.coords}）明显少于铜层（{copper.coords}），部分铜可能被阻焊覆盖",
                                    {"copper_coords": copper.coords, "mask_coords": mask.coords,
                                     "ratio": round(ratio, 3)}))
            else:
                checks.append(Check("exposed_copper", "pass",
                                    f"顶铜和阻焊层均有内容（GTS/GTL 坐标数比 {ratio:.2f}），尚未核对空间重叠",
                                    {"copper_coords": copper.coords, "mask_coords": mask.coords,
                                     "ratio": round(ratio, 3)}))
    elif mask is not None and mask.populated and not (copper and copper.populated):
        checks.append(Check("exposed_copper", "warn",
                            "阻焊层有开窗但铜层为空，请确认是否有意露出基材",
                            {"mask_coords": mask.coords}))

    ok = all(c.level != "fail" for c in checks)
    return DfmReport(gerber=str(zip_path), ok=ok, checks=checks, layers=layers, board_bbox_mm=bbox)
