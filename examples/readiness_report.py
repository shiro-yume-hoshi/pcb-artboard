"""Summarise recorded reads separately from end-to-end repair results."""
import argparse
import json
from pathlib import Path


def probe_status(path):
    if not path.exists():
        return "missing"
    data = json.loads(path.read_text("utf-8"))
    if data.get("ok"):
        ids = data.get("value")
        if ids == []:
            return "empty"
        if isinstance(ids, list) and len(ids) == 1 and ids[0]:
            return "loaded"
    return (data.get("error") or {}).get("code", "invalid")


def summarize(root):
    rows = json.loads((root / "summary.json").read_text("utf-8"))
    probes = []
    for row in rows:
        for stage in ("before", "after"):
            folder = root / f"case-{row['case']:02}" / "result" / stage
            first, second = [probe_status(folder / f"probe-{i}.json") for i in (1, 2)]
            # export.js is written only after the project identity check passes.
            accepted = (folder / "export.js").is_file()
            retry = second != "missing"
            recovered = accepted and first in ("REQUEST_TIMEOUT", "empty") and second == "loaded"
            direct = accepted and first == "loaded" and not retry
            probes.append(dict(case=row["case"], stage=stage, first=first, second=second,
                               direct=direct, retry=retry, recovered=recovered))
    return dict(cases=len(rows), verified=sum(r["ok"] for r in rows),
                no_retry_verified=sum(r["ok"] and all(p["direct"] for p in probes if p["case"] == r["case"])
                                      for r in rows),
                timeouts=sum(p[k] == "REQUEST_TIMEOUT" for p in probes for k in ("first", "second")),
                retries=sum(p["retry"] for p in probes),
                recovered=sum(p["recovered"] for p in probes),
                direct=sum(p["direct"] for p in probes), probes=probes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    result = summarize(args.folder)
    (args.folder / "readiness.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print({k: v for k, v in result.items() if k != "probes"})
