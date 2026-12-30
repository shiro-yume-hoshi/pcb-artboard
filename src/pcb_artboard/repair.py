"""Copy-only repair of a single generated gold mask. Never edit the input."""
import json
import re
import shutil
from pathlib import Path
from zipfile import ZipFile

from .eda import EdaCliError, close_session, find_cli, invoke_code_file, run_cli


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def fix_records(source, saved):
    """Accept only the dedicated artwork PCB and its recorded primitive IDs."""
    permitted = set("DOCHEAD META CANVAS ACTIVE_LAYER LAYER LAYER_PHYS RULE RULE_TEMPLATE "
                    "D3_ATTRIBUTE PREFERENCE PANELIZE SILK_OPTS PRIMITIVE IMAGE POLY".split())
    lines = source.splitlines(keepends=True)
    found = {}
    expected = {1: saved["vector"]["gold"]["id"], 3: saved["vector"]["silk"]["id"],
                5: saved["vector"]["opening"]["id"], 11: saved["outline"]["id"]}
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        head, raw = line.split("||", 1)
        meta = json.loads(head)
        kind = meta["type"]
        if kind not in permitted:
            raise ValueError(f"Unsupported PCB record: {kind}")
        if kind not in ("DOCHEAD", "IMAGE", "POLY"):
            continue
        data = json.loads(raw.rstrip("|\r\n"))
        layer = 0 if kind == "DOCHEAD" else data["layerId"]
        if layer in found:
            raise ValueError("Ambiguous artwork")
        if layer == 0:
            if kind != "DOCHEAD" or data["uuid"] != saved["pcbUuid"]:
                raise ValueError("Wrong PCB")
        elif (layer not in expected or meta["id"] != expected[layer]
              or (kind == "POLY") != (layer == 11) or data.get("locked")):
            raise ValueError("Unexpected or locked primitive")
        found[layer] = i, data
    if not {0, 1, 3, 11} <= found.keys():
        raise ValueError("Required board, copper or silk missing")
    copper = found[1][1]
    desired = dict(copper, layerId=5)
    if 5 in found:
        index, current = found[5]
        if desired == current:
            raise ValueError("Opening already matches copper")
        other = dict(current)
        for key in ("startX", "startY"):
            other[key] = desired[key]
        if other != desired:
            raise ValueError("Only translated openings can be corrected")
        lines[index] = lines[index].split("||")[0] + "||" + json.dumps(desired) + "|\n"
        action = "realign"
    else:
        index = found[1][0] + 1
        ticket = max(json.loads(line.split("||")[0]).get("ticket", 0)
                     for line in lines if line.strip()) + 1
        meta = dict(type="IMAGE", ticket=ticket, id=expected[5])
        lines.insert(index, json.dumps(meta) + "||" + json.dumps(desired) + "|\n")
        action = "restore"
    return action, "".join(lines)


def open_verified(cli, project, pcb, folder):
    """Retry only a read-only load timeout and only after confirmed close."""
    probe = folder / "probe.js"
    probe.write_text("""
const until = Date.now() + 50000;
while (Date.now() < until) {
  await new Promise(r => setTimeout(r, 1000));
  const boards = await eda.dmt_Pcb.getAllPcbsInfo();
  if (boards?.length) return boards.map(p => p.uuid);
}
return [];
""", encoding="utf-8")
    for attempt in (1, 2):
        opened = run_cli(cli, ["open", "--headless", "true", "--path", str(project)])
        payload = opened["payload"]
        session = (payload.get("value") or {}).get("sessionId")
        if not payload.get("ok") or not session:
            raise EdaCliError(f"open failed: {payload.get('error')}")
        try:
            result = invoke_code_file(cli, session, probe, timeout_ms=60000)
            write(folder / f"probe-{attempt}.json", result)
            if result.get("ok") and result.get("value") == [pcb]:
                return session
            timeout = ((result.get("error") or {}).get("code") == "REQUEST_TIMEOUT"
                       or (result.get("ok") and result.get("value") == []))
        except BaseException:
            close_session(cli, session)
            raise
        closed = close_session(cli, session)
        if not timeout or not closed or attempt == 2:
            raise EdaCliError(f"PCB readiness check failed; see {folder}/probe-{attempt}.json")


def export(cli, project, pcb, folder):
    session = open_verified(cli, project, pcb, folder)
    try:
        script = folder / "export.js"
        script.write_text(f"""
const pcb = {json.dumps(pcb)};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const deadline = async (stage, operation, ms) => {{
  let timer;
  try {{
    return await Promise.race([operation, new Promise((_, reject) => {{
      timer = setTimeout(() => reject(new Error(stage + " timed out")), ms);
    }})]);
  }} finally {{ clearTimeout(timer); }}
}};
const boards = await deadline("getAllPcbsInfo", eda.dmt_Pcb.getAllPcbsInfo(), 25000);
if (boards?.length !== 1 || boards[0].uuid !== pcb) throw new Error("Unexpected project");
const tab = await deadline("openDocument", eda.dmt_EditorControl.openDocument(pcb), 25000);
if (!await eda.dmt_EditorControl.waitForDocumentReady(tab || pcb, 90000))
  throw new Error("PCB not ready");
await sleep(2500);
const file = await deadline("getGerberFile", eda.pcb_ManufactureData.getGerberFile("repair",true), 60000);
if (!file?.size) throw new Error("Gerber missing");
await eda.sys_FileSystem.saveFileToFileSystem({json.dumps(folder.as_posix() + "/")}, file, "artboard_gerber.zip");
return file.size;
""", encoding="utf-8")
        result = invoke_code_file(cli, session, script)
        write(folder / "export.json", result)
        archive = folder / "artboard_gerber.zip"
        if not result.get("ok") or not archive.exists() or archive.stat().st_size != result["value"]:
            raise ValueError(f"Export failed: {folder}")
        return archive
    finally:
        close_session(cli, session)


def unchanged_layers(archive):
    # Exclude comments and unused random aperture definitions. Compare the
    # drawing commands and every selected aperture, including its diameter.
    result = {}
    with ZipFile(archive) as z:
        for name in z.namelist():
            ext = Path(name).suffix.upper()
            if ext not in (".GTL", ".GBL", ".GKO", ".GTO", ".GBO", ".GBS"):
                continue
            if ext in result:
                raise ValueError("Duplicate layer")
            lines = z.read(name).decode("utf-8-sig").splitlines()
            used = {m[1] for line in lines if (m := re.fullmatch(r"(?:G54)?D(\d+)\*", line))}
            result[ext] = [line for line in lines if line and not line.startswith("G04")
                           and not ((m := re.match(r"%ADD(\d+)", line)) and m[1] not in used)]
    if not {".GTL", ".GKO", ".GTO"} <= result.keys():
        raise ValueError("Missing reference layer")
    return result


def matches_saved_reference(expected, actual):
    """Only initial disk reload may round coordinates by one 4.5 mm format unit."""
    if expected.keys() != actual.keys():
        return False
    for ext, commands in expected.items():
        if len(commands) != len(actual[ext]):
            return False
        for left, right in zip(commands, actual[ext]):
            if left == right:
                continue
            if "%FSLAX45Y45*%" not in commands or "%MOMM*%" not in commands:
                return False
            a, b = (re.fullmatch(r"G01X(-?\d+)Y(-?\d+)(D0[12]\*)", s) for s in (left, right))
            if not a or not b or a[3] != b[3] or any(abs(int(a[i])-int(b[i])) > 1 for i in (1, 2)):
                return False
    return True


def repair(args):
    from .cli import main
    from .exposure import compare, overlay, target
    from shapely import Polygon
    from shapely.affinity import translate
    run = Path(args.run).resolve()
    project = Path(args.project).resolve(strict=True)
    out = Path(args.out).resolve()
    plan = run / "build_plan.json"
    saved = read(run / "build_result.json")["value"]
    if (read(plan)["mode"] != "two_tone" or not saved.get("saved") or "vector" not in saved
            or project.suffix != ".eprj3" or project.stem != saved["projectName"]):
        raise ValueError("Requires a matching generated gold artboard")
    src = project.parent
    if out.is_relative_to(src) or out.exists():
        raise ValueError("Choose a fresh output directory outside the project")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in src.rglob("*")):
        raise ValueError("Linked project content unsupported")
    pcb = Path("pcb/PCB1.epcb2")
    original = (src / pcb).read_bytes()
    source = original.decode("utf-8")
    action, corrected = fix_records(source, saved)
    design = read(plan)
    goal = target(design, run)
    offset = None
    opening = Polygon()
    if action == "realign":
        def position(text):
            for line in text.splitlines():
                if not line.strip():
                    continue
                head, raw = line.split("||", 1)
                if json.loads(head).get("id") == saved["vector"]["opening"]["id"]:
                    item = json.loads(raw.rstrip("|"))
                    return item["startX"], item["startY"]
            raise ValueError("Opening missing")
        offset = [round((a-b)*0.0254, 6) for a, b in zip(position(source), position(corrected))]
        opening = translate(goal, *offset)
    estimate, areas = compare(goal, goal, opening)
    out.mkdir(parents=True)
    overlay(out / "preview.png", Polygon(design["outline"]["points_mm"]), areas)
    status = dict(action=action, layer=5, status="unverified" if args.apply else "preview",
                  estimated_before=estimate, opening_offset_mm=offset, verified=False)
    report = out / "repair.json"
    write(report, status)
    if not args.apply:
        print(json.dumps(status))
        return 0
    cli = find_cli(args.cli)
    before, after = out / "before", out / "after"
    reference = unchanged_layers(run / "artboard_gerber.zip")
    for folder in (before, after):
        copy = folder / src.name
        shutil.copytree(src, copy)
        if (copy / pcb).read_bytes() != original:
            raise ValueError("Source changed during repair")
        if folder == after:
            (copy / pcb).write_bytes(corrected.encode("utf-8"))
        archive = export(cli, copy / project.name, saved["pcbUuid"], folder)
        actual = unchanged_layers(archive)
        if folder == before and matches_saved_reference(reference, actual):
            reference = actual
        if actual != reference:
            raise ValueError(f"Non-target layers changed in {folder}")
        rc = main(["check", str(archive), "--plan", str(plan), "--geometry-out", str(folder)])
        evidence = read(folder / "geometry_report.json")["checks"][-1]["evidence"]
        status[folder.name] = evidence
        if folder == before:
            missing = any(c["id"] == "exposed_copper" and c["level"] == "fail"
                          for c in read(folder / "geometry_report.json")["checks"])
            confirmed = missing if action == "restore" else evidence.get("blocked", {}).get("area_mm2")
            if rc != 2 or not confirmed:
                raise ValueError("Opening defect not confirmed")
        elif rc != 0 or evidence.get("status") != "matched":
            raise ValueError("Repair failed recheck")
    if original != (src / pcb).read_bytes():
        raise ValueError("Source PCB changed")
    status.update(status="verified", verified=True, unchanged=sorted(reference))
    write(report, status)
    return 0
