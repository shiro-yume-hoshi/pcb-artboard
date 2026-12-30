import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from pcb_artboard.cli import main


class ExportTest(unittest.TestCase):
    def test_detail_build_traces_both_masks(self):
        import json
        from PIL import ImageDraw
        with Image.open(self.image) as im:
            source = im.convert("RGB")
        ImageDraw.Draw(source).rectangle((3, 5, 12, 20), fill="white")
        source.save(self.image)
        with redirect_stdout(io.StringIO()):
            code = main(["build", str(self.image), "--preset", "gold", "--dry-run",
                         "--detail-box", "10", "22", "30", "55", "--out", str(self.out)])
        self.assertEqual(code, 0)
        data = json.loads((self.out / "build_plan.json").read_text("utf8"))
        for layer in ("gold", "silk"):
            name = data[layer + "_paths"]
            self.assertTrue(json.loads((self.out / "assets" / name).read_text("utf8")))
            self.assertIn(name, (self.out / "build.js").read_text("utf8"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.image = self.out / "input.png"
        Image.new("RGB", (40, 80), "orange").save(self.image)

    def export(self):
        (self.out / "artboard.png").write_bytes(self.image.read_bytes())
        with ZipFile(self.out / "artboard_gerber.zip", "w") as z:
            for ext in ("GTL", "GTS", "GKO"):
                z.writestr("board." + ext, "X0Y0D02*X10000000Y20000000D01*")

    def run_build(self, write):
        def invoke(*args, **kwargs):
            if write:
                self.export()
            return {"ok": True, "value": {"saved": True, "shotOk": True, "step": "done",
                                            "gerber": {"name": "test.zip"}}}

        with patch("pcb_artboard.cli.find_cli", return_value="mock"), \
             patch("pcb_artboard.cli.invoke_code_file", side_effect=invoke), \
             redirect_stdout(io.StringIO()):
            return main(["build", str(self.image), "--preset", "gold", "--out",
                         str(self.out), "--session", "mock"])

    def test_new_export(self):
        self.assertEqual(self.run_build(True), 0)
        self.assertTrue((self.out / "dfm_report.json").is_file())

    def test_empty_result_directory(self):
        self.assertEqual(self.run_build(False), 1)

    def test_stale_export(self):
        self.export()
        self.assertEqual(self.run_build(False), 1)
        self.assertFalse((self.out / "dfm_report.json").exists())
