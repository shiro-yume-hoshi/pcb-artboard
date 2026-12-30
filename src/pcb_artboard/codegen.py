# -*- coding: utf-8 -*-
"""Generate the JavaScript that runs inside LCEDA Pro via ``invoke --code-file``."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from . import __version__
from .geometry import points_to_path


def _js(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def _dir(p: Any) -> str:
    s = str(p).replace("\\", "/")
    return s if s.endswith("/") else s + "/"


def path_arrays(plan: Dict[str, Any]) -> Tuple[list, Optional[list]]:
    """Outline / frame paths in the flat mil format eda.pcb_MathPolygon.createPolygon takes."""
    def closed_path(points):
        vertices = [tuple(p) for p in points]
        if vertices[-1] != vertices[0]:
            vertices.append(vertices[0])
        return points_to_path(vertices)

    outline = closed_path(plan["outline"]["points_mm"])
    frame = None
    if plan.get("frame"):
        frame = closed_path(plan["frame"]["points_mm"])
    return outline, frame


def render_build_js(plan: Dict[str, Any], *,
                    assets_dir: Any,
                    out_dir: Any,
                    image_names: Optional[Dict[str, str]] = None,
                    project_uuid: Optional[str] = None,
                    pcb_uuid: Optional[str] = None,
                    project_name: str = "ARTBOARD_AUTO",
                    board_png: str = "artboard.png",
                    gerber_zip: str = "artboard_gerber.zip",
                    gerber_name: str = "artboard_gerber") -> str:
    mode = plan["mode"]
    art = plan["art"]
    board_w_mil, board_h_mil = plan["board_mil"]
    outline_path, frame_path = path_arrays(plan)
    names = image_names or ({"gold": "gold.png", "silk": "silk.png"}
                            if mode == "two_tone" else {"art": "art.png"})

    art_block = ""
    vector_block = ""
    if mode == "full_color":
        art_block = f"""
  // ---- colour print artwork on TOP_SILK (image object -> colourful silk fab layer)
  out.step = 'art';
  const artUri = await readDataUri({_js(names["art"])});
  const artObj = await eda.pcb_PrimitiveObject.create(
      3, ART_X, ART_TOP, artUri, ART_W, ART_H, 0, false, {_js(names["art"])}, false);
  out.art = {{ id: artObj.getState_PrimitiveId(), layer: artObj.getState_Layer() }};
"""
    elif mode == "two_tone":
        bounds = plan.get("ink_bounds_px", {})
        vector_block = f"""
  // ---- two-tone masks: gold goes to copper (1) AND a matching mask opening (5)
  out.step = 'vector';
  const loadCp = async (name) => {{
    const f = await eda.sys_FileSystem.readFileFromFileSystem(ASSETS_DIR + name);
    return await eda.pcb_MathPolygon.convertImageToComplexPolygon(f, IMG_W, IMG_H, ...TRACE);
  }};
  // LCEDA fits the traced foreground to the requested rectangle.
  const bounds = {_js(bounds)};
  const place = async (cp, layer, box) => {{
    const [x, y, right, bottom] = box || [0, 0, IMG_W, IMG_H];
    return eda.pcb_PrimitiveImage.create(
      ART_X + ART_W*x/IMG_W, ART_TOP - ART_H*y/IMG_H, cp, layer,
      ART_W*(right-x)/IMG_W, ART_H*(bottom-y)/IMG_H, 0, false, false);
  }};
  const exact = {_js(plan.get("gold_paths"))};
  const goldCp = exact ? eda.pcb_MathPolygon.createComplexPolygon(
    JSON.parse(await (await eda.sys_FileSystem.readFileFromFileSystem(ASSETS_DIR + exact)).text()))
    : await loadCp({_js(names["gold"])});
  const goldPrim = await place(goldCp, 1, bounds.gold);
  const openingPrim = await place(goldCp, 5, bounds.gold);
  const silkPath = {_js(plan.get("silk_paths"))};
  const silkCp = silkPath ? eda.pcb_MathPolygon.createComplexPolygon(
    JSON.parse(await (await eda.sys_FileSystem.readFileFromFileSystem(ASSETS_DIR + silkPath)).text()))
    : await loadCp({_js(names["silk"])});
  const silkPrim = await place(silkCp, 3, bounds.silk);
  out.vector = {{
    gold: {{ id: goldPrim.getState_PrimitiveId(), layer: goldPrim.getState_Layer() }},
    opening: {{ id: openingPrim.getState_PrimitiveId(), layer: openingPrim.getState_Layer() }},
    silk: {{ id: silkPrim.getState_PrimitiveId(), layer: silkPrim.getState_Layer() }}
  }};
"""
    else:
        raise ValueError(f"unsupported preset mode: {mode}")

    frame_block = ""
    if frame_path is not None:
        frame_block = f"""
  // ---- ENIG hairline frame: copper ring + wider mask opening ring
  out.step = 'frame';
  const FRAME_PATH = {_js(frame_path)};
  const cuPoly = eda.pcb_MathPolygon.createPolygon(FRAME_PATH);
  const cu = await eda.pcb_PrimitivePolyline.create('', 1, cuPoly, {int(plan["frame"]["copper_line_mil"])}, false);
  const mkPoly = eda.pcb_MathPolygon.createPolygon(FRAME_PATH);
  const mk = await eda.pcb_PrimitivePolyline.create('', 5, mkPoly, {int(plan["frame"]["mask_line_mil"])}, false);
  out.frame = {{
    copper: {{ id: cu.getState_PrimitiveId(), layer: cu.getState_Layer() }},
    mask: {{ id: mk.getState_PrimitiveId(), layer: mk.getState_Layer() }}
  }};
"""

    img_sz = plan.get("vector_px") or plan["source_px"]

    js = f"""// generated by pcb-artboard {__version__} -- edit build_plan.json and regenerate instead of hand-editing
const NAME = {_js(project_name)};
const KNOWN = {{ projectUuid: {_js(project_uuid)}, pcbUuid: {_js(pcb_uuid)} }};
const ASSETS_DIR = {_js(_dir(assets_dir))};
const OUT_DIR = {_js(_dir(out_dir))};
const IMG_W = {int(img_sz[0])}, IMG_H = {int(img_sz[1])};
const W = {round(float(board_w_mil), 4)}, H = {round(float(board_h_mil), 4)};
const ART_X = {round(float(art["start_x_mil"]), 4)}, ART_TOP = {round(float(art["start_y_mil"]), 4)};
const ART_W = {round(float(art["w_mil"]), 4)}, ART_H = {round(float(art["h_mil"]), 4)};
const OUTLINE_PATH = {_js(outline_path)};
const TRACE = {_js(list(plan["trace"]))};

const sleep = ms => new Promise(r => setTimeout(r, ms));

const out = {{ step: 'init' }};
const bounded = async (work, ms) => {{
  let timer;
  try {{
    return await Promise.race([work, new Promise((_, reject) => {{
      timer = setTimeout(() => reject(new Error(out.step + ' timed out')), ms);
    }})]);
  }} finally {{ clearTimeout(timer); }}
}};
try {{
  let pcbUuid = null;
  let projectUuid = KNOWN.projectUuid || null;

  out.step = 'reopen';
  if (projectUuid) {{
    try {{
      await eda.dmt_Project.openProject(projectUuid);
      await sleep(3500);
      const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
      out.pcbs = pcbs;
      pcbUuid = pcbs?.find(p => p.parentProjectUuid === projectUuid && p.uuid === KNOWN.pcbUuid)?.uuid;
    }} catch (e) {{ out.reopenError = String((e && e.message) || e); }}
    if (!pcbUuid) throw new Error('Rebuild requires a matching project and PCB UUID');
  }}

  if (!pcbUuid) {{
    out.step = 'projectStorage';
    const ids = await bounded(eda.dmt_Project.getAllProjectsUuid(), 15000);
    if (!Array.isArray(ids)) throw new Error('Project storage unavailable');
    out.step = 'createProject';
    let uuid = undefined, projectName = NAME;
    uuid = await bounded(eda.dmt_Project.createProject(projectName, projectName, undefined, undefined,
          'decorative artboard generated by pcb-artboard', undefined, 'eprj3'), 30000);
    if (!uuid || ids.includes(uuid)) throw new Error('Expected a new project; check name and workspace');
    out.projectName = projectName;
    out.projectUuid = uuid;
    projectUuid = uuid;
    await sleep(2000);
    out.step = 'openProject';
    await bounded(eda.dmt_Project.openProject(uuid), 30000);
    out.step = 'waitForPCB';
    let pcbs;
    for (let i = 0; i < 40; i++) {{
      await sleep(1000);
      pcbs = await bounded(eda.dmt_Pcb.getAllPcbsInfo(), 5000);
      if (pcbs?.some(p => p.parentProjectUuid === uuid)) break;
    }}
    out.pcbs = pcbs;
    pcbUuid = pcbs?.find(p => p.parentProjectUuid === uuid)?.uuid;
  }}
  out.projectUuid = projectUuid;
  out.pcbUuid = pcbUuid;
  if (!pcbUuid) {{ out.fatal = 'no pcb'; return out; }}

  out.step = 'openDocument';
  const tabId = await bounded(eda.dmt_EditorControl.openDocument(pcbUuid), 20000);
  out.step = 'documentReady';
  out.ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId || pcbUuid, 90000);
  if (!out.ready) throw new Error('PCB document not ready');

  out.step = 'cleanup';
  let cleaned = 0;
  if (KNOWN.projectUuid) for (const api of ['pcb_PrimitiveObject', 'pcb_PrimitiveImage', 'pcb_PrimitivePolyline']) {{
    try {{
      const all = await eda[api].getAll();
      if (all.length) {{
        await eda[api].delete(all.map(o => o.getState_PrimitiveId()));
        cleaned += all.length;
      }}
    }} catch (e) {{ out['clean_' + api] = String((e && e.message) || e); }}
  }}
  out.cleaned = cleaned;

  const readDataUri = async (name) => {{
    const file = await eda.sys_FileSystem.readFileFromFileSystem(ASSETS_DIR + name);
    return await new Promise((resolve, reject) => {{
      const r = new FileReader();
      r.onload = () => resolve(String(r.result));
      r.onerror = () => reject(new Error('FileReader failed for ' + name));
      r.readAsDataURL(file);
    }});
  }};
{art_block}{vector_block}
  // ---- board outline on the OUTLINE layer (11)
  out.step = 'outline';
  const oPoly = eda.pcb_MathPolygon.createPolygon(OUTLINE_PATH);
  const oLine = await eda.pcb_PrimitivePolyline.create('', 11, oPoly, {int(plan["outline"]["line_mil"])}, false);
  out.outline = {{ id: oLine.getState_PrimitiveId(), layer: oLine.getState_Layer() }};
{frame_block}
  out.step = 'save';
  out.saved = await eda.pcb_Document.save();
  if (!out.saved) throw new Error('PCB save failed');
  await eda.dmt_EditorControl.zoomToAllPrimitives();
  await sleep(1500);
  const shot = await eda.dmt_EditorControl.getCurrentRenderedAreaImage();
  if (shot) await eda.sys_FileSystem.saveFileToFileSystem(OUT_DIR, shot, {_js(board_png)});
  out.shotOk = !!shot;

  out.step = 'gerber';
  const f = await eda.pcb_ManufactureData.getGerberFile({_js(gerber_name)}, true);
  out.gerber = f ? {{ name: f.name, size: f.size }} : null;
  if (f) await eda.sys_FileSystem.saveFileToFileSystem(OUT_DIR, f, {_js(gerber_zip)});
  out.step = 'done';
}} catch (e) {{
  out.error = String((e && e.message) || e);
  out.stack = e && e.stack ? String(e.stack).slice(0, 600) : undefined;
}}
return out;
"""
    return js


def write_build_js(plan: Dict[str, Any], path: Any, **kwargs) -> Path:
    p = Path(path)
    p.write_text(render_build_js(plan, **kwargs), encoding="utf-8")
    return p
