import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from pcb_artboard.cli import main
from pcb_artboard.planner import build_plan
from pcb_artboard.preview import layers
from tests.test_exposure import rectangle


class PreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / "build_plan.json"
        spec = build_plan("gold", 10, 10, art_width_mm=10)
        spec["vector_px"] = [10, 10]
        self.plan.write_text(json.dumps(spec))
        (self.root / "assets").mkdir()
        Image.new("L", (10, 10), 255).save(self.root / "assets/gold.png")
        self.archive = self.root / "board.zip"
        with ZipFile(self.archive, "w") as z:
            z.writestr("demo.GTL", rectangle())
            z.writestr("demo.GKO", rectangle())
            z.writestr("demo.GTS", rectangle(2))
            z.writestr("demo.GTO", "%FSLAX45Y45*%\n%MOMM*%\nM02*")

    def test_preview_uses_real_mask(self):
        info, images = layers(self.archive, self.plan, longest=100)
        self.assertEqual(info["metrics"]["coverage_pct"], 80)
        self.assertFalse(info["ok"])
        self.assertGreater(images["copper"].getpixel((10, 50))[-1], 0)
        self.assertEqual(images["opening"].getpixel((10, 50))[-1], 0)
        self.assertEqual(images["gold"].getpixel((10, 50))[-1], 0)
        self.assertEqual(images["gold"].getpixel((50, 50))[-1], 255)
        self.assertEqual(images["issues"].getpixel((10, 50)), (255, 72, 90, 255))
        self.assertEqual(images["issues"].getpixel((50, 50))[-1], 0)

    def test_standalone_output(self):
        out = self.root / "preview"
        with redirect_stdout(io.StringIO()):
            code = main(["preview", str(self.archive), "--plan", str(self.plan), "--out", str(out)])
        self.assertEqual(code, 0)
        page = (out / "review.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("data:image/png;base64,"), 6)
        self.assertNotIn("__DATA__", page)
        self.assertNotIn("https://", page)
        self.assertNotIn(str(self.root), page)
        with Image.open(out / "preview.png") as image:
            image.verify()

    def test_compare_verified_pair_and_reject_stale_record(self):
        from pcb_artboard.studio import review
        result = self.root / "result"
        for stage in ("before", "after"):
            (result / stage).mkdir(parents=True)
        before = result / "before/artboard_gerber.zip"
        after = result / "after/artboard_gerber.zip"
        before.write_bytes(self.archive.read_bytes())
        with ZipFile(after, "w") as z:
            for ext in ("GKO", "GTL", "GTS"):
                z.writestr("demo." + ext, rectangle())
            z.writestr("demo.GTO", "%FSLAX45Y45*%\n%MOMM*%\nM02*")
        record = dict(verified=True, before=layers(before, self.plan, longest=100)[0]["metrics"],
                      after=layers(after, self.plan, longest=100)[0]["metrics"])
        path = result / "repair.json"
        path.write_text(json.dumps(record))
        self.assertTrue(review(self.root, self.root, repair=result))
        page = (self.root / "review.html").read_text("utf-8")
        self.assertEqual(page.count("data:image/png;base64,"), 12)
        self.assertNotIn("__BEFORE__", page)
        record["before"]["coverage_pct"] = 99
        path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            review(self.root, self.root, repair=result)

    def test_color_requires_project(self):
        self.plan.write_text(json.dumps(build_plan("color", 10, 10)))
        with self.assertRaisesRegex(ValueError, "color-project"):
            layers(self.archive, self.plan)
