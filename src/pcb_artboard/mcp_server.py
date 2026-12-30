"""Local stdio adapter. Tool arguments never select a CLI binary or an existing EDA session."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Lock
from typing import Any, Literal

from PIL import Image

from .planner import build_plan
from .presets import list_presets

Preset = Literal["gold", "color"]


def create_server(root: Path, enable_eda=False):
    from mcp.server.fastmcp import FastMCP

    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a workspace directory")
    server = FastMCP("PCB Artboard")
    lock = Lock()

    def source(value, *suffixes):
        path = (root / value).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() not in suffixes:
            raise ValueError("Expected a supported file inside the workspace")
        return path

    def output():
        base = (root / "artboard-runs").resolve()
        if not base.is_relative_to(root):
            raise ValueError("Output outside workspace")
        base.mkdir(exist_ok=True)
        return Path(tempfile.mkdtemp(dir=base))

    def invoke(*args):
        # Keep CLI stdout isolated from stdio MCP frames.
        with lock:
            result = subprocess.run(
                [sys.executable, "-m", "pcb_artboard.cli", *map(str, args)],
                capture_output=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"),
                stdin=subprocess.DEVNULL, check=False)
        if result.returncode not in (0, 2):
            raise ValueError((result.stderr or result.stdout)[-1200:])
        return result.stdout

    def inputs(gerber, plan, color_project):
        archive = source(gerber, ".zip")
        design = source(plan, ".json")
        folder = design.parent
        for asset in ("assets/art.png", "assets/gold.png", "build_result.json", "artboard_gerber.zip"):
            if not (folder / asset).resolve().is_relative_to(root):
                raise ValueError("Build assets outside workspace")
        args = [archive, "--plan", design]
        if color_project:
            project = source(color_project, ".eprj3")
            source(project.parent / "pcb/PCB1.epcb2", ".epcb2")
            args.extend(["--color-project", project])
        return args

    @server.tool()
    def artboard_presets() -> dict[str, Any]:
        """List process presets and whether real EDA builds are enabled."""
        return {"presets": list_presets(), "eda_enabled": enable_eda}

    @server.tool()
    def artboard_plan(image: str, preset: Preset, art_width_mm: float | None = None,
                      margin_mm: float | None = None, corner_radius_mm: float | None = None) -> dict[str, Any]:
        """Plan a board from a PNG or JPEG inside the workspace. No files are written."""
        with Image.open(source(image, ".png", ".jpg", ".jpeg")) as im:
            return build_plan(preset, *im.size, art_width_mm=art_width_mm, margin_mm=margin_mm,
                              corner_radius_mm=corner_radius_mm)

    @server.tool()
    def artboard_build(image: str, preset: Preset, dry_run: bool = True,
                       art_width_mm: float | None = None, margin_mm: float | None = None,
                       corner_radius_mm: float | None = None) -> dict[str, Any]:
        """Generate a new build. Real EDA creates a project only with --enable-eda and dry_run=false."""
        if not dry_run and not enable_eda:
            raise ValueError("Real builds require --enable-eda")
        path = source(image, ".png", ".jpg", ".jpeg")
        out = output()
        args = ["build", path, "--preset", preset, "--out", out]
        for key, value in (("--art-width-mm", art_width_mm), ("--margin-mm", margin_mm),
                           ("--corner-radius-mm", corner_radius_mm)):
            if value is not None:
                args.extend([key, str(value)])
        if dry_run:
            args.append("--dry-run")
        invoke(*args)
        data = {"dry_run": dry_run, "out": str(out), "plan": str(out / "build_plan.json"),
                "script": str(out / "build.js")}
        if not dry_run:
            data["gerber"] = str(out / "artboard_gerber.zip")
            data["initial_checks"] = json.loads((out / "dfm_report.json").read_text(encoding="utf-8"))
        return data

    @server.tool()
    def artboard_check(gerber: str, plan: str, color_project: str | None = None) -> dict[str, Any]:
        """Check actual Gerber geometry. Inspect ok and checks, including expected DFM failures."""
        args = inputs(gerber, plan, color_project)
        out = output()
        report = json.loads(invoke("check", *args, "--geometry-out", out, "--json"))
        report["out"] = str(out)
        return report

    @server.tool()
    def artboard_preview(gerber: str, plan: str, color_project: str | None = None) -> dict[str, Any]:
        """Create a standalone review page and PNG. Color requires the saved .eprj3 file."""
        args = inputs(gerber, plan, color_project)
        out = output()
        invoke("preview", *args, "--out", out)
        return {"page": str(out / "review.html"), "image": str(out / "preview.png"),
                "summary": json.loads((out / "preview.json").read_text(encoding="utf-8"))}

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--enable-eda", action="store_true")
    args = parser.parse_args()
    try:
        server = create_server(args.root, args.enable_eda)
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        parser.error('Install the optional SDK with python -m pip install "pcb-artboard[mcp]"')
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
