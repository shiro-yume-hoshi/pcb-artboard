"""Verify artwork in the saved LCEDA project, independently of FCTS presence."""
import base64
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

from .dfm import Check


def records(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            header, raw = line.split("||", 1)
            meta = json.loads(header)
            if meta["type"] in ("DOCHEAD", "SILK_OPTS", "BLOB", "OBJ"):
                yield meta, json.loads(raw.rstrip("|\r\n"))


def inspect_project(project, run, plan, archive):
    project = Path(project)
    run = Path(run)
    saved = json.loads((run / "build_result.json").read_text(encoding="utf-8"))["value"]
    if not saved["saved"] or saved["step"] != "done" or plan["mode"] != "full_color":
        raise ValueError("需要已保存的彩印构建记录")
    if project.suffix != ".eprj3" or project.stem != saved["projectName"]:
        raise ValueError("工程名与构建记录不符")
    index = json.loads(project.read_text(encoding="utf-8-sig"))
    if index["profile"]["pcbs"][saved["pcbUuid"]]["title"] != "PCB1":
        raise ValueError("工程索引中的 PCB 不匹配")
    if Path(archive).read_bytes() != (run / "artboard_gerber.zip").read_bytes():
        raise ValueError("待查 Gerber 与构建目录内的导出包不同")
    with ZipFile(archive) as z:
        if sum(n.upper().endswith(".FCTS") for n in z.namelist()) != 1:
            raise ValueError("需要唯一的顶层 FCTS 文件")

    blobs, objects, options, boards = {}, [], [], []
    for meta, data in records(project.parent / "pcb" / "PCB1.epcb2"):
        kind = meta["type"]
        if kind == "DOCHEAD" and data["docType"] == "PCB":
            boards.append(data["uuid"])
        elif kind == "BLOB":
            key = "blob:" + meta["id"]
            if key in blobs:
                raise ValueError("重复的图像资源 ID")
            blobs[key] = data["content"]
        elif kind == "OBJ" and data["layerId"] == 3:
            objects.append((meta["id"], data))
        elif kind == "SILK_OPTS" and json.loads(meta["id"]) == ["SILK_OPTS", 3]:
            options.append(data)

    if boards != [saved["pcbUuid"]] or len(objects) != 1 or objects[0][0] != saved["art"]["id"]:
        raise ValueError("PCB 或顶层彩印图元与构建记录不匹配")
    obj = objects[0][1]
    if len(options) != 1 or not all(options[0].get(k) == v for k, v in plan["silk_opts"].items()):
        raise ValueError("顶层丝印底色或默认色不匹配")
    if obj["mirror"] or obj["angle"] != 0:
        raise ValueError("彩印图像被镜像或旋转")
    art = plan["art"]
    fields = {"startX": "start_x_mil", "startY": "start_y_mil", "width": "w_mil", "height": "h_mil"}
    for field, key in fields.items():
        if not math.isclose(obj[field], art[key], abs_tol=0.0001, rel_tol=0):
            raise ValueError(f"彩印位置或尺寸不匹配：{field}")

    content = blobs.get(obj["path"], "")
    prefix = "data:image/png;base64,"
    if not content.startswith(prefix):
        raise ValueError("未找到彩印对象引用的 PNG")
    raw = base64.b64decode(content[len(prefix):], validate=True)
    with Image.open(run / "assets/art.png") as target, Image.open(io.BytesIO(raw)) as actual:
        if actual.format != "PNG" or actual.size != target.size or list(actual.size) != art["print_px"]:
            raise ValueError("嵌入 PNG 尺寸与计划不符")
        diff = np.asarray(actual.convert("RGBA")) != np.asarray(target.convert("RGBA"))
        changed = int(np.any(diff, axis=2).sum())
    return {"different_pixels": changed, "print_px": art["print_px"], "base_color": options[0]["baseColor"],
            "placement_mil": {k: obj[k] for k in fields}, "fcts_pixels_verified": False}


def check_color(project, run, plan, archive):
    try:
        data = inspect_project(project, run, plan, archive)
    except (KeyError, TypeError, ValueError, OSError, Image.DecompressionBombError) as exc:
        return Check("color_project", "fail", f"工程彩印核验失败：{exc}", {"fcts_pixels_verified": False})
    count = data["different_pixels"]
    return Check("color_project", "fail" if count else "pass",
                 f"工程内 PNG 差异 {count} 像素，位置、尺寸和底色匹配。FCTS 像素未核验", data)
