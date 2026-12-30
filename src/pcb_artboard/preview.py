"""Self-contained proof sheet. Physical colour and gloss are illustrative."""
import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw
from shapely import Polygon

from .color import check_color
from .dfm import check_gerber
from .exposure import geometry_failed, compare, polygons, read_geometry, target


def mask(shape, size, width, height):
    result = Image.new("L", size)
    draw = ImageDraw.Draw(result)

    def project(ring):
        return [(x * size[0] / width, (height-y) * size[1] / height) for x, y in ring.coords]

    for poly in sorted(polygons(shape), key=lambda p: -p.area):
        if poly.area < 1e-10:
            continue
        draw.polygon(project(poly.exterior), fill=255)
        for hole in poly.interiors:
            draw.polygon(project(hole), fill=0)
    return result


def encode(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def layers(archive, plan_path, project=None, longest=1800):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    run = plan_path.parent
    width, height = plan["board_mm"]
    if min(width, height) <= 0:
        raise ValueError("Invalid board dimensions")
    scale = longest / max(width, height)
    size = max(1, round(scale*width)), max(1, round(scale*height))
    board = Polygon(plan["outline"]["points_mm"])
    color = plan["mode"] == "full_color"
    if color:
        if not project:
            raise ValueError("Color preview requires --color-project FILE.eprj3")
        result = check_color(project, run, plan, archive)
        if result.level != "pass":
            raise ValueError(result.message)
    report = check_gerber(archive, plan)
    if any(c.level != "pass" and c.id in ("board_size", "outline_present", "color_print_layer")
           for c in report.checks) or not report.board_bbox_mm:
        raise ValueError("Board outline or color layer check failed")
    copper, opening, silk = read_geometry(archive, include_silk=True)
    goal = target(plan, run)
    metrics, areas = compare(goal, copper, opening)
    metrics["outside_plan_mm2"] = round((copper - board).area, 6)
    surfaces = {}

    def raster(geometry):
        return mask(geometry, size, width, height)

    clip = raster(board)
    base = Image.new("RGBA", size, "#f6f5ee" if color else "#171b22")
    base.putalpha(clip)
    surfaces["base"] = base
    for name, geometry, shade in (("copper", copper, "#c97944"), ("opening", opening, "#39d5ba")):
        layer = Image.new("RGBA", size, shade)
        layer.putalpha(raster(geometry & board).point(lambda a: a * .76))
        surfaces[name] = layer
    gold = Image.new("RGBA", size, "#e2be6c")
    gold.putalpha(raster((copper & opening) & board))
    surfaces["gold"] = gold
    ink = Image.new("RGBA", size)
    if color:
        art = plan["art"]
        x0 = round(art["x_mm"] * scale)
        y0 = round((height-art["y_mm"]-art["h_mm"]) * scale)
        with Image.open(run / "assets/art.png") as source:
            image = source.convert("RGBA").resize((max(1, round(art["w_mm"]*scale)),
                                                   max(1, round(art["h_mm"]*scale))), Image.Resampling.LANCZOS)
            ink.alpha_composite(image, (x0, y0))
    ink.paste("#fafafa", mask=raster(silk))
    clipped = Image.new("RGBA", size)
    clipped.paste(ink, mask=clip)
    surfaces["ink"] = clipped
    issues = Image.new("RGBA", size)
    for key, shade in (("missing_copper", "#36b6ff"), ("blocked", "#ff485a"), ("extra", "#cf77ff")):
        issues.paste(shade, mask=raster(areas[key]))
    surfaces["issues"] = issues
    checks = {c.id: c.level for c in report.checks}
    checks["geometry"] = "fail" if geometry_failed(metrics) else "pass"
    if color:
        checks["artwork"] = result.level
    return dict(color=color, width=width, height=height, metrics=metrics, checks=checks,
                ok=report.ok and checks["geometry"] == "pass"), surfaces


def preview(args):
    info, surfaces = layers(Path(args.gerber), Path(args.plan), args.color_project)
    previous = {}
    if getattr(args, "repair_dir", None):
        repair = Path(args.repair_dir)
        record = json.loads((repair / "repair.json").read_text(encoding="utf-8"))
        if (info["color"] or record.get("verified") is not True or
                Path(args.gerber).resolve() != (repair / "after/artboard_gerber.zip").resolve()):
            raise ValueError("需要已验证的黑金修复结果和对应的修复后制造包")
        before, previous = layers(repair / "before/artboard_gerber.zip", Path(args.plan))
        for stage, snapshot in (("before", before), ("after", info)):
            if any(record[stage][k] != value for k, value in snapshot["metrics"].items()):
                raise ValueError("修复记录与当前图案或制造包不匹配")
        info["before"] = before
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    image = Image.alpha_composite(surfaces["base"], surfaces["gold"])
    image = Image.alpha_composite(image, surfaces["ink"])
    image.save(folder / "preview.png")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    page = template.replace("__DATA__", json.dumps(info, allow_nan=False).replace("<", "\\u003c"))
    page = page.replace("__BEFORE__", json.dumps({k: encode(v) for k, v in previous.items()}))
    for key, layer in surfaces.items():
        page = page.replace("__" + key.upper() + "__", encode(layer))
    (folder / "review.html").write_text(page, encoding="utf-8")
    (folder / "preview.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(folder / "review.html")
    return 0
