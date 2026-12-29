"""Run ten real LCEDA repair trials in fresh copies of closed projects."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from opening_defect import make_defect

CASES = [(0, 0), (0.1, 0), (-0.25, 0), (0, 0.5), (0, -0.75),
         (1, 0), (-1, 1), (0.3, -0.6), (-0.4, -0.2), (0.5, 0.5)]


def trial(root, project, run, index):
    dx, dy = CASES[index]
    case = root / f"case-{index:02}"
    row = dict(case=index, kind="missing" if index == 0 else "shift", dx=dx, dy=dy, ok=False)
    case.mkdir()
    try:
        src = project.parent / "pcb/PCB1.epcb2"
        initial = src.read_bytes()
        damaged = make_defect(project, case / "input", row["kind"], dx, dy)
        with (case / "log.txt").open("w", encoding="utf-8") as log:
            result = subprocess.run([sys.executable, "-m", "pcb_artboard.cli", "repair",
                                     "--run", str(run), "--project", str(damaged),
                                     "--out", str(case / "result"), "--apply"],
                                    stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise ValueError(f"exit {result.returncode}, see log.txt")
        report = json.loads((case / "result/repair.json").read_text(encoding="utf-8"))
        row.update(before=report["before"]["coverage_pct"], after=report["after"]["coverage_pct"],
                   blocked=report["after"]["blocked"]["area_mm2"])
        row["ok"] = (report["verified"] and row["after"] >= 99 and row["blocked"] == 0
                     and row["after"] > row["before"] and src.read_bytes() == initial
                     and len(report["unchanged"]) == 6)
    except (OSError, ValueError, KeyError) as error:
        row["error"] = str(error)
    (case / "metrics.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
    print(row, flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", nargs=2, action="append", required=True,
                        metavar=("PROJECT_FILE", "BUILD_DIR"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cases", type=int, choices=range(len(CASES)), nargs="+",
                        help="re-run selected indices into a fresh output directory")
    args = parser.parse_args()
    sources = [(Path(p).resolve(strict=True), Path(r).resolve(strict=True)) for p, r in args.source]
    if len(sources) > 2 or len({p for p, _ in sources}) != len(sources):
        parser.error("Use one or two distinct closed projects")
    if any(args.out.resolve().is_relative_to(p.parent) for p, _ in sources):
        parser.error("Output must be outside projects")
    selected = args.cases or list(range(len(CASES)))
    if len(set(selected)) != len(selected):
        parser.error("Duplicate case number")
    args.out.mkdir(parents=True)

    # LCEDA sessions share a desktop server. Never start two cold editors together.
    rows = []
    for index in selected:
        rows.append(trial(args.out, *sources[index % len(sources)], index))
        if len(rows) >= 2 and not any(r["ok"] for r in rows[-2:]):
            print("Two consecutive failures. Stopping to preserve diagnostics.")
            break
    (args.out / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0 if len(rows) == len(selected) and all(row["ok"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
