"""Generate an offline alignment challenge. Synthetic files are not for production."""
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from pcb_artboard.cli import main
from pcb_artboard.planner import build_plan


def square(x, y, width):
    edges = [(x, y), (x+width, y), (x+width, y+width), (x, y+width), (x, y)]
    return "%FSLAX45Y45*%\n%MOMM*%\nG36*\n" + "".join(
        f"G01X{a*100000}Y{b*100000}D0{1 if i else 2}*\n"
        for i, (a, b) in enumerate(edges)) + "G37*\nM02*\n"


def demo(root):
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    Image.new("L", (100, 100), 255).save(assets / "gold.png")
    plan = build_plan("gold", 100, 100, art_width_mm=10, margin_mm=3)
    plan["vector_px"] = [100, 100]
    path = root / "build_plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    for name, offset, expected in (("aligned", 0, 100), ("shifted", 2, 80)):
        folder = root / name
        folder.mkdir(exist_ok=True)
        archive = folder / "synthetic.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("demo.GKO", square(0, 0, 16))
            z.writestr("demo.GTL", square(3, 3, 10))
            z.writestr("demo.GTS", square(3+offset, 3, 10))
            z.writestr("demo.GTO", "%FSLAX45Y45*%\n%MOMM*%\nM02*")
        code = main(["check", str(archive), "--plan", str(path), "--geometry-out", str(folder)])
        report = json.loads((folder / "geometry_report.json").read_text(encoding="utf-8"))
        data = report["checks"][-1]["evidence"]
        if code != (2 if offset else 0) or data["coverage_pct"] != expected or data["blocked"]["area_mm2"] != offset*10:
            raise RuntimeError(f"Unexpected geometry in {name}")


if __name__ == "__main__":
    demo(Path("runs/exposure-demo"))
