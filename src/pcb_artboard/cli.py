# -*- coding: utf-8 -*-
"""Command line entry point: pcb-art presets | plan | build | check."""
from __future__ import annotations

import argparse
import json
import sys
from uuid import uuid4
from pathlib import Path

from PIL import Image

from . import __version__
from .codegen import write_build_js
from .dfm import check_gerber
from .eda import EdaCliError, close_session, find_cli, invoke_code_file, open_headless
from .imaging import full_color_art, load_rgb, mask_stats, two_tone_masks, pixel_paths
from .planner import build_plan
from .presets import get_preset, list_presets

MAX_VECTOR_W = 1400


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_presets(args) -> int:
    presets = list_presets()
    if args.json:
        _print_json(presets)
        return 0
    for p in presets:
        print(f"{p['id']:<6} {p['title']}  [{p['mode']}]")
        print(f"       {p['summary']}")
        print(f"       工艺: {p['process']}  |  默认图宽 {p['art_width_mm']} mm, 留白 {p['margin_mm']} mm, 圆角 R{p['corner_radius_mm']}")
    return 0


def cmd_plan(args) -> int:
    with Image.open(args.image) as im:
        w, h = im.size
    plan = build_plan(args.preset, w, h,
                      art_width_mm=args.art_width_mm,
                      margin_mm=args.margin_mm,
                      corner_radius_mm=args.corner_radius_mm)
    if args.json:
        _print_json(plan)
        return 0
    print(f"预设 {plan['preset']}（{plan['title']}）  {plan['process']}")
    print(f"源图 {w} × {h} px，有效分辨率约 {plan['effective_dpi']} dpi")
    print(f"板子 {plan['board_mm'][0]} × {plan['board_mm'][1]} mm（{plan['board_mil'][0]} × {plan['board_mil'][1]} mil）")
    print(f"图幅 {plan['art']['w_mm']} × {plan['art']['h_mm']} mm，四边留白 {plan['art']['x_mm']} mm，圆角 R{plan['corner_radius_mm']} mm")
    if plan.get("frame"):
        f = plan["frame"]
        print(f"沉金框 内缩 {f['inset_mm']} mm，线宽 {f['width_mm']} mm，圆角 R{f['radius_mm']} mm（铜 {f['copper_line_mil']} mil / 开窗 {f['mask_line_mil']} mil）")
    print("图层:")
    for l in plan["layers"]:
        print(f"  - {l['role']:<13} layer {l['layer_id']:<2} {l['kind']:<12} <- {l['source']}")
    print(f"  - {'outline':<13} layer {plan['outline']['layer_id']:<2} polyline")
    for wmsg in plan["warnings"]:
        print(f"警告: {wmsg}")
    return 0


def _materialise(image_path: str, preset_id: str, out_dir: Path, args) -> tuple[dict, dict]:
    preset = get_preset(preset_id)
    img = load_rgb(image_path)
    w, h = img.size
    plan = build_plan(preset_id, w, h,
                      art_width_mm=args.art_width_mm,
                      margin_mm=args.margin_mm,
                      corner_radius_mm=args.corner_radius_mm)
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    images: dict = {}
    box = getattr(args, "detail_box", None)
    if box and plan["mode"] != "two_tone":
        raise ValueError("--detail-box requires gold")
    if plan["mode"] == "two_tone":
        if box:
            from .imaging import relief_masks
            masks = relief_masks(img, preset, box, plan["art"]["w_mm"])
            plan["detail_box_px"] = box
        else:
            masks = two_tone_masks(img, preset)
        vw, vh = masks["gold"].size
        if vw > MAX_VECTOR_W:
            vh = max(1, round(MAX_VECTOR_W * h / w))
            vw = MAX_VECTOR_W
            masks = {k: m.resize((vw, vh), Image.Resampling.NEAREST) for k, m in masks.items()}
        for role in ("gold", "silk"):
            name = f"{role}.png"
            masks[role].save(assets / name, optimize=True)
            images[role] = name
        plan["mask_stats"] = {r: mask_stats(m) for r, m in masks.items()}
        plan["vector_px"] = [vw, vh]
        plan["ink_bounds_px"] = {role: mask.getbbox() for role, mask in masks.items()}
        if plan["ink_bounds_px"]["gold"]:
            (assets / "gold_paths.json").write_text(json.dumps(pixel_paths(masks["gold"])), encoding="utf-8")
            plan["gold_paths"] = "gold_paths.json"
        if box and plan["ink_bounds_px"]["silk"]:
            (assets / "silk_paths.json").write_text(json.dumps(pixel_paths(masks["silk"])), encoding="utf-8")
            plan["silk_paths"] = "silk_paths.json"
        total_cov = sum(s["coverage"] for s in plan["mask_stats"].values())
        if total_cov < 0.005:
            plan["warnings"].append("掩膜几乎为空：源图可能过暗，检查阈值或换图")
    else:
        art = full_color_art(img, preset, plan["art"]["print_px"][0])
        art.save(assets / "art.png", optimize=True)
        images["art"] = "art.png"
        plan["art"]["print_px"] = [art.size[0], art.size[1]]
    plan["artifacts"] = images
    return plan, images


def cmd_build(args) -> int:
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    plan, images = _materialise(args.image, args.preset, out_dir, args)
    plan_path = out_dir / "build_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    name = args.project_name or f"ARTBOARD_{args.preset.upper()}"
    if not (args.project_name or args.dry_run or args.project_uuid):
        name = f"Artboard-{args.preset}-{uuid4().hex[:10]}"
    js_path = write_build_js(
        plan, out_dir / "build.js",
        assets_dir=out_dir / "assets", out_dir=out_dir, image_names=images,
        project_uuid=args.project_uuid, pcb_uuid=args.pcb_uuid, project_name=name,
        board_png="artboard.png",
        gerber_zip="artboard_gerber.zip", gerber_name=f"{name.lower()}_gerber",
    )

    summary = {
        "preset": plan["preset"],
        "board_mm": plan["board_mm"],
        "layers": plan["layers"],
        "warnings": plan["warnings"],
        "out_dir": str(out_dir),
        "plan": str(plan_path),
        "build_js": str(js_path),
        "dry_run": bool(args.dry_run),
    }
    if plan.get("mask_stats"):
        summary["mask_stats"] = plan["mask_stats"]

    if args.dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    outputs = [out_dir / name for name in ("artboard.png", "artboard_gerber.zip")]
    before = [p.stat().st_mtime_ns if p.exists() else None for p in outputs]
    try:
        cli = find_cli(args.cli)
        opened_here = not args.session
        session = args.session or open_headless(cli)
        try:
            payload = invoke_code_file(cli, session, js_path, timeout_ms=args.timeout)
        finally:
            if opened_here and not args.keep_session:
                close_session(cli, session)
    except EdaCliError as exc:
        summary["error"] = str(exc)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    (out_dir / "build_result.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    value = payload.get("value") if isinstance(payload, dict) else None
    ok_run = bool(payload.get("ok") and isinstance(value, dict) and value.get("step") == "done"
                  and value.get("saved") and value.get("shotOk") and value.get("gerber")
                  and (out_dir / "artboard.png").is_file())
    summary["eda"] = {"ok": bool(payload.get("ok")), "step": value.get("step") if isinstance(value, dict) else None,
                      "error": value.get("error") if isinstance(value, dict) else payload.get("error")}
    if ok_run and any(not p.is_file() or not p.stat().st_size or p.stat().st_mtime_ns == previous
                      for p, previous in zip(outputs, before)):
        summary["eda"]["error"] = "Screenshot or Gerber missing, empty or stale"
        ok_run = False
    if not ok_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    gerber = out_dir / "artboard_gerber.zip"
    if gerber.exists():
        report = check_gerber(gerber, plan)
        (out_dir / "dfm_report.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        print(report.to_markdown())
        return 0 if report.ok else 2
    summary["warn"] = "EDA 已完成但未找到 artboard_gerber.zip"
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1


def cmd_check(args) -> int:
    plan = None
    if args.plan:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    report = check_gerber(args.gerber, plan)
    if args.color_project:
        from .color import check_color
        if not plan or plan.get("mode") != "full_color":
            raise ValueError("--color-project requires --plan from a color build")
        color = check_color(args.color_project, Path(args.plan).parent, plan, args.gerber)
        report.checks.append(color)
        report.ok = report.ok and color.level == "pass"
    if args.geometry_out:
        from shapely.errors import GEOSException
        from .dfm import Check
        from .exposure import analyze, geometry_failed

        if not plan:
            raise ValueError("--geometry-out requires --plan")
        folder = Path(args.geometry_out)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            data = analyze(args.gerber, plan, Path(args.plan).parent, folder / "exposure.png")
        except (ValueError, KeyError, TypeError, OSError, GEOSException) as exc:
            result = Check("geometry", "fail", f"无法判定露铜几何：{exc}", {"status": "unknown"})
        else:
            coverage = data["coverage_pct"]
            blocked = data["blocked"]["area_mm2"]
            extra = data["extra"]["area_mm2"]
            failed = geometry_failed(data)
            data["status"] = "mismatch" if failed else "matched"
            data["overlay"] = "exposure.png"
            result = Check("geometry", "fail" if failed else "pass",
                           f"目标覆盖 {coverage:.3f}%，阻焊遮挡 {blocked:.4f} mm²，"
                           f"缺铜 {data['missing_copper']['area_mm2']:.4f} mm²，额外露铜 {extra:.4f} mm²", data)
        report.checks.append(result)
        report.ok = report.ok and result.level == "pass"
        (folder / "geometry_report.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        _print_json(report.to_dict())
    else:
        print(report.to_markdown(), end="")
    return 0 if report.ok else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pcb-art",
                                description="pcb-artboard: picture -> manufacturable decorative PCB artboard")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("presets", help="list process presets")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_presets)

    sp = sub.add_parser("plan", help="compute a build plan without touching EDA")
    sp.add_argument("image")
    sp.add_argument("--preset", required=True)
    sp.add_argument("--art-width-mm", type=float, default=None)
    sp.add_argument("--margin-mm", type=float, default=None)
    sp.add_argument("--corner-radius-mm", type=float, default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("build", help="materialise layers and (unless --dry-run) build in LCEDA Pro")
    sp.add_argument("image")
    sp.add_argument("--preset", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--art-width-mm", type=float, default=None)
    sp.add_argument("--margin-mm", type=float, default=None)
    sp.add_argument("--corner-radius-mm", type=float, default=None)
    sp.add_argument("--dry-run", action="store_true", help="only write assets/plan/build.js, do not start EDA")
    sp.add_argument("--cli", default=None, help="path to lceda-pro executable")
    sp.add_argument("--session", default=None, help="use an existing EDA session instead of opening a headless one")
    sp.add_argument("--detail-box", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                    help="Gold: enhance portrait contrast in source pixels and use a 0.16 mm minimum grid")
    sp.add_argument("--project-name", default=None)
    sp.add_argument("--project-uuid", default=None, help="rebuild a dedicated artboard with --pcb-uuid; replaces objects, images and polylines")
    sp.add_argument("--pcb-uuid", default=None)
    sp.add_argument("--timeout", type=int, default=300_000, help="invoke timeout in ms")
    sp.add_argument("--keep-session", action="store_true")
    sp.set_defaults(func=cmd_build)

    sp = sub.add_parser("check", help="offline DFM checks on a Gerber archive")
    sp.add_argument("gerber")
    sp.add_argument("--plan", default=None, help="build_plan.json for extra expectations")
    sp.add_argument("--geometry-out", help="compare GTL/GTS to planned artwork and save report + overlay")
    sp.add_argument("--color-project", help="verify the saved .eprj3 artwork against the color build assets")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_check)
    from .preview import preview
    sp = sub.add_parser("preview", help="render a local interactive Gerber proof sheet")
    sp.add_argument("gerber")
    sp.add_argument("--plan", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--color-project", help="required saved .eprj3 for color boards")
    sp.add_argument("--repair-dir", help="verified repair result containing before/after archives")
    sp.set_defaults(func=preview)
    from .repair import repair
    sp = sub.add_parser("repair", help="preview a generated gold opening repair in a fresh directory")
    sp.add_argument("--run", required=True, help="original build output")
    sp.add_argument("--project", required=True, help="closed .eprj3 project file")
    sp.add_argument("--out", required=True)
    sp.add_argument("--cli")
    sp.add_argument("--apply", action="store_true", help="repair a copy and re-export both copies")
    sp.set_defaults(func=repair)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except KeyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 64
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 64
    except EdaCliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
