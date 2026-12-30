"""Exposure verification for LCEDA absolute, metric linear Gerbers only."""
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import shapely as sh
from PIL import Image, ImageDraw


def region(points):
    if len(points) < 4 or points[0] != points[-1]:
        raise ValueError("填充轮廓未闭合")
    polygon = sh.Polygon(points)
    # LCEDA joins holes to the outer ring with a retraced segment.
    if not polygon.is_valid:
        polygon = sh.make_valid(polygon).buffer(0)
    return polygon


def parse_layer(text, *, allow_empty=False):
    """Read the limited subset used by artboard, rejecting unknown commands."""
    scale = None
    metric = ended = inside = False
    tools, shapes, points = {}, [], []
    width = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ended:
            raise ValueError("M02 后仍有数据")
        if re.fullmatch(r"G04[^*]*\*", line) or line in ("G75*", "%LPD*%"):
            continue
        if match := re.fullmatch(r"%FSLAX\d(\d)Y\d\1\*%", line):
            if scale is not None:
                raise ValueError("重复坐标格式")
            scale = 10 ** int(match[1])
        elif line == "%MOMM*%":
            metric = True
        elif match := re.fullmatch(r"%ADD(\d+)C,(\d+(?:\.\d+)?)\*%", line):
            tools[match[1]] = float(match[2])
        elif match := re.fullmatch(r"(?:G54)?D(\d+)\*", line):
            width = tools.get(match[1])
            if not width or inside:
                raise ValueError("无效光圈")
        elif line == "G36*" and not inside:
            inside, points = True, []
        elif line == "G37*" and inside:
            shapes.append(region(points))
            inside, points = False, []
        elif match := re.fullmatch(r"(?:G01)?X(-?\d+)Y(-?\d+)D0([12])\*", line):
            if not scale or not metric:
                raise ValueError("需要绝对毫米坐标格式")
            point = int(match[1]) / scale, int(match[2]) / scale
            if match[3] == "2":
                if inside and points:
                    raise ValueError("暂不支持多轮廓区域")
                points = [point]
            elif not points:
                raise ValueError("缺少起点")
            elif inside:
                points.append(point)
            elif width:
                shapes.append(sh.LineString([points[-1], point]).buffer(width / 2))
                points = [point]
            else:
                raise ValueError("线段缺少圆形光圈")
        elif line == "M02*" and not inside:
            ended = True
        else:
            raise ValueError(f"不支持的 Gerber 指令 {line[:48]}")
    if not ended or not shapes and not (allow_empty and metric and scale and not points):
        raise ValueError("图层为空或文件不完整")
    return sh.union_all(shapes)


def target(plan, folder):
    if plan["mode"] == "full_color":
        frame = plan["frame"]
        points = frame["points_mm"]
        if points[0] != points[-1]:
            points = points + [points[0]]
        return sh.LineString(points).buffer(frame["copper_line_mil"] * 0.0254 / 2)
    if plan["mode"] != "two_tone":
        raise ValueError("未知工艺")
    art = plan["art"]
    with Image.open(Path(folder) / "assets" / "gold.png") as image:
        if list(image.size) != plan["vector_px"]:
            raise ValueError("目标掩膜尺寸与计划不符")
        pixels = np.asarray(image.convert("L"))[::-1] > 127
    # Each foreground run is a rectangle in physical coordinates, bottom-up.
    rows, cols = np.where(np.diff(np.pad(pixels, ((0, 0), (1, 1))), axis=1))
    x = art["x_mm"] + cols * (art["w_mm"] / pixels.shape[1])
    dy = art["h_mm"] / pixels.shape[0]
    y = art["y_mm"] + rows[::2] * dy
    return sh.union_all(sh.box(x[::2], y, x[1::2], y + dy))


def compare(goal, copper, mask):
    if not goal.area:
        raise ValueError("目标露铜面积为零")
    exposed = copper & mask
    areas = {
        "correct": goal & exposed,
        "missing_copper": goal - copper,
        "blocked": (goal & copper) - mask,
        "extra": exposed - goal,
    }
    evidence = {"target_mm2": round(goal.area, 6),
                "coverage_pct": round(100 * areas["correct"].area / goal.area, 6)}
    for key, geom in areas.items():
        evidence[key] = {
            "area_mm2": round(geom.area, 6),
            "bbox_mm": [round(x, 5) for x in geom.bounds] if round(geom.area, 6) else None,
        }
    return evidence, areas


COLORS = dict(correct="#deba65", missing_copper="#36b6ff", blocked="#ff485a", extra="#cf77ff")


def polygons(shape):
    if shape.geom_type == "Polygon":
        yield shape
    elif hasattr(shape, "geoms"):
        for child in shape.geoms:
            yield from polygons(child)


def overlay(path, board, areas):
    left, bottom, right, top = sh.union_all([board, *areas.values()]).bounds
    scale = 1800 / max(right - left, top - bottom)
    image = Image.new("RGB", (round((right-left)*scale)+21, round((top-bottom)*scale)+21), "#101827")

    def coords(ring):
        return [(round((x-left)*scale)+10, round((top-y)*scale)+10) for x, y in ring.coords]

    ImageDraw.Draw(image).line(coords(board.exterior), fill="#718096", width=2)
    for key, shape in areas.items():
        layer = Image.new("1", image.size)
        draw = ImageDraw.Draw(layer)
        for poly in sorted(polygons(shape), key=lambda p: -p.area):
            if poly.area < 1e-10:
                continue
            draw.polygon(coords(poly.exterior), fill=1)
            for hole in poly.interiors:
                draw.polygon(coords(hole), fill=0)
        image.paste(COLORS[key], mask=layer)
    image.save(path)


def read_geometry(archive, *, include_silk=False):
    with ZipFile(archive) as z:
        def read(ext):
            files = [f for f in z.infolist() if f.filename.upper().endswith(ext)]
            if len(files) != 1:
                raise ValueError(f"需要唯一的 {ext} 层")
            return parse_layer(z.read(files[0]).decode("utf-8-sig"), allow_empty=ext in (".GTS", ".GTO"))
        copper, mask = read(".GTL"), read(".GTS")
        silk = read(".GTO") if include_silk else None
    return copper, mask, silk


def analyze(archive, plan, folder, output):
    copper, mask, _ = read_geometry(archive)
    goal = target(plan, folder)
    evidence, areas = compare(goal, copper, mask)
    board = sh.Polygon(plan["outline"]["points_mm"])
    evidence["outside_plan_mm2"] = round((copper - board).area, 6)
    evidence["colors"] = COLORS
    overlay(output, board, areas)
    return evidence


def geometry_failed(data):
    return (data["coverage_pct"] < 99 or data["extra"]["area_mm2"] > data["target_mm2"] * 0.01
            or data["blocked"]["area_mm2"] > 0 or data["outside_plan_mm2"] > 0)
