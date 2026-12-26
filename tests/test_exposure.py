import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

import shapely as sh
from PIL import Image

from pcb_artboard.cli import main
from pcb_artboard.exposure import parse_layer, compare, target, region
from pcb_artboard.planner import build_plan


HEADER = "%FSLAX45Y45*%\n%MOMM*%\n"


def rectangle(dx=0, width=10):
    points = [(0, 0), (width, 0), (width, 10), (0, 10), (0, 0)]
    return HEADER + "G36*\n" + "".join(
        f"G01X{(x+dx)*100000}Y{y*100000}D0{1 if i else 2}*\n"
        for i, (x, y) in enumerate(points)) + "G37*\nM02*\n"


class ExposureTests(unittest.TestCase):
    def setUp(self):
        self.square = sh.box(0, 0, 10, 10)

    def test_equal_counts_displaced(self):
        evidence, _ = compare(self.square, parse_layer(rectangle()), parse_layer(rectangle(2)))
        self.assertEqual(evidence["coverage_pct"], 80)
        self.assertEqual(evidence["blocked"], {"area_mm2": 20, "bbox_mm": [0, 0, 2, 10]})

    def test_inverted_layers(self):
        negative = sh.box(-5, -5, 15, 15) - self.square
        data, _ = compare(self.square, negative, negative)
        self.assertEqual(data["coverage_pct"], 0)
        self.assertEqual(data["extra"]["area_mm2"], 300)

    def test_retraced_cutout(self):
        # A bridge out to an interior contour and back, as in LCEDA image exports.
        shape = region([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0),
                        (2, 2), (2, 8), (8, 8), (8, 2), (2, 2), (0, 0)])
        self.assertEqual(shape.area, 64)
        self.assertFalse(shape.contains(sh.Point(5, 5)))

    def test_mirrored_both_layers(self):
        intended = sh.box(1, 1, 4, 9)
        reflected = sh.box(6, 1, 9, 9)
        data, _ = compare(intended, reflected, reflected)
        self.assertEqual(data["missing_copper"]["area_mm2"], 24)
        self.assertEqual(data["blocked"]["area_mm2"], 0)
        self.assertEqual(data["extra"]["area_mm2"], 24)

    def test_invalid_contour(self):
        with self.assertRaises(ValueError):
            region([(0, 0), (1, 0), (1, 1), (0, 1)])

    def test_complete_empty_mask_is_measurable(self):
        mask = parse_layer(HEADER + "M02*", allow_empty=True)
        data, _ = compare(self.square, self.square, mask)
        self.assertEqual(data["blocked"]["area_mm2"], 100)
        with self.assertRaises(ValueError):
            parse_layer("M02*", allow_empty=True)

    def test_partial_missing_and_blocked(self):
        data, _ = compare(self.square, parse_layer(rectangle(width=9)), parse_layer(rectangle(2)))
        self.assertEqual(data["missing_copper"]["area_mm2"], 10)
        self.assertEqual(data["blocked"]["area_mm2"], 20)

    def test_wider_opening(self):
        def stroke(diameter):
            return parse_layer(HEADER + f"%ADD10C,{diameter}*%\nG54D10*\n"
                                "X0Y0D02*\nX1000000Y0D01*\nM02*")
        copper = stroke(0.4064)
        data, _ = compare(copper, copper, stroke(0.508))
        self.assertEqual(data["coverage_pct"], 100)
        self.assertEqual(data["extra"]["area_mm2"], 0)

    def test_unsupported_inputs(self):
        for command in ("%MOIN*%", "%LPC*%", "G02*", "X0Y0D03*"):
            with self.assertRaises(ValueError):
                parse_layer(rectangle().replace("%MOMM*%", command))
        with self.assertRaises(ValueError):
            compare(sh.Polygon(), self.square, self.square)

    def test_mask_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets"
            assets.mkdir()
            image = Image.new("L", (2, 2))
            image.putpixel((0, 0), 255)
            image.save(assets / "gold.png")
            plan = build_plan("gold", 2, 2)
            plan["vector_px"] = [2, 2]
            self.assertEqual(target(plan, tmp).bounds, (0, 50, 50, 100))

    def test_cli_recheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = build_plan("gold", 10, 10, art_width_mm=10)
            plan["vector_px"] = [10, 10]
            (folder / "assets").mkdir()
            Image.new("L", (10, 10), 255).save(folder / "assets/gold.png")
            path = folder / "build_plan.json"
            path.write_text(json.dumps(plan))
            archive = folder / "test.zip"
            for mask, status, code in [(rectangle(), "matched", 0), (rectangle(2), "mismatch", 2),
                                       ("M02*", "unknown", 2)]:
                with ZipFile(archive, "w") as z:
                    for ext in ("GKO", "GTL", "GTS"):
                        z.writestr("sample." + ext, mask if ext == "GTS" else rectangle())
                with redirect_stdout(StringIO()):
                    result = main(["check", str(archive), "--plan", str(path),
                                   "--geometry-out", str(folder)])
                self.assertEqual(result, code)
                report = json.loads((folder / "geometry_report.json").read_text(encoding="utf-8"))
                self.assertEqual(report["checks"][-1]["evidence"]["status"], status)
                if status != "unknown":
                    with Image.open(folder / "exposure.png") as img:
                        img.verify()
