"""Verify saved artboard primitives in a new headless LCEDA session."""
import json
import sys
from pathlib import Path

from pcb_artboard.eda import close_session, find_cli, invoke_code_file, open_headless


def verify(cli, session, folder):
    saved = json.loads((folder / "build_result.json").read_text(encoding="utf-8"))["value"]
    expected = [saved["outline"]]
    if "vector" in saved:
        expected.extend(saved["vector"].values())
    else:
        expected.extend([saved["art"], *saved["frame"].values()])
    script = folder / "verify_reopen.js"
    script.write_text(f"""
const project = {json.dumps(saved["projectUuid"])};
const pcb = {json.dumps(saved["pcbUuid"])};
await eda.dmt_Project.openProject(project);
await eda.dmt_Project.waitForReady(project);
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
if (!pcbs.some(p => p.uuid === pcb && p.parentProjectUuid === project))
  throw new Error('Wrong project or PCB');
const tab = await eda.dmt_EditorControl.openDocument(pcb);
if (!await eda.dmt_EditorControl.waitForDocumentReady(tab || pcb, 90000))
  throw new Error('Document not ready');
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
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python examples/verify_reopen.py RUN_DIR [RUN_DIR ...]")
    cli = find_cli()
    session = open_headless(cli)
    try:
        for path in sys.argv[1:]:
            verify(cli, session, Path(path))
    finally:
        close_session(cli, session)
