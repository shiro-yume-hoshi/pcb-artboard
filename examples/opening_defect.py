"""Make a deliberately defective local test copy. Never send it for production."""
import argparse
import json
import shutil
from pathlib import Path


def make_defect(project, destination, kind, dx=1, dy=0):
    project = project.resolve(strict=True)
    src = project.parent
    destination = destination.resolve()
    if destination.is_relative_to(src) or destination.exists() or project.suffix != ".eprj3":
        raise ValueError("Use a fresh destination outside the source project")
    path = Path("pcb/PCB1.epcb2")
    lines = (src / path).read_bytes().splitlines(keepends=True)
    candidates = []
    for i, line in enumerate(lines):
        head, raw = line.split(b"||", 1)
        if json.loads(head)["type"] != "IMAGE":
            continue
        data = json.loads(raw.rstrip(b"|\r\n"))
        if data["layerId"] == 5:
            candidates.append((i, head, data))
    if len(candidates) != 1:
        raise ValueError("Expected one generated opening")
    i, head, data = candidates[0]
    if kind == "missing":
        del lines[i]
    else:
        data["startX"] += dx / 0.0254
        data["startY"] += dy / 0.0254
        lines[i] = head + b"||" + json.dumps(data).encode() + b"|\n"
    copy = destination / src.name
    shutil.copytree(src, copy)
    (copy / path).write_bytes(b"".join(lines))
    return copy / project.name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("kind", choices=("shift", "missing"))
    args = parser.parse_args()
    print(make_defect(args.project, args.destination, args.kind))
