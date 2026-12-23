"""Verify saved artboard primitives in a new headless LCEDA session."""
import json
import sys
from pathlib import Path

from pcb_artboard.eda import close_session, find_cli, invoke_code_file, run_cli


def verify(cli, session, folder):
    saved = json.loads((folder / "build_result.json").read_text(encoding="utf-8"))["value"]
    expected = [saved["outline"]]
    if "vector" in saved:
        expected.extend(saved["vector"].values())
    else:
        expected.extend([saved["art"], *saved["frame"].values()])
    script = folder / "verify_reopen.js"
    script.write_text(f"""
const pcb = {json.dumps(saved["pcbUuid"])};
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
let ready = false;
for (let i = 0; i < 30 && !ready; i++) {{
  await sleep(1000);
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  ready = pcbs?.some(p => p.uuid === pcb);
}}
if (!ready) throw new Error('Wrong project or PCB');
const tab = await eda.dmt_EditorControl.openDocument(pcb);
if (!await eda.dmt_EditorControl.waitForDocumentReady(tab || pcb, 90000))
  throw new Error('Document not ready');
await sleep(2500);
const found = [];
for (const api of ['pcb_PrimitiveObject','pcb_PrimitiveImage','pcb_PrimitivePolyline']) {{
  for (const item of await eda[api].getAll()) {{
    found.push({{id:item.getState_PrimitiveId(),layer:item.getState_Layer()}});
  }}
}}
return found;
""", encoding="utf-8")
    result = invoke_code_file(cli, session, script.resolve())
    (folder / "reopen_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if not result.get("ok") or not all(item in (result.get("value") or []) for item in expected):
        raise RuntimeError(f"Saved primitives mismatch in {folder}, see reopen_result.json")
    print(f"{folder}: {len(expected)} saved primitives verified")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage: python examples/verify_reopen.py PROJECT_ROOT RUN_DIR [RUN_DIR ...]")
    cli = find_cli()
    for path in sys.argv[2:]:
        folder = Path(path)
        name = json.loads((folder / "build_result.json").read_text(encoding="utf-8"))["value"]["projectName"]
        project = (Path(sys.argv[1]) / name / (name + ".eprj3")).resolve(strict=True)
        opened = run_cli(cli, ["open", "--path", str(project), "--headless", "true"])
        session = opened["payload"]["value"]["sessionId"]
        try:
            verify(cli, session, folder)
        finally:
            close_session(cli, session)
