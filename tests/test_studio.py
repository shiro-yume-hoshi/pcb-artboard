import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from examples.exposure_demo import demo
from pcb_artboard.studio import build, build_plan, render, review


class StudioTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "sample.png"
        self.image = Image.new("RGB", (120, 60), "yellow")
        self.image.paste("white", (60, 0, 120, 60))
        self.image.save(self.source)

    def test_render_both_presets(self):
        for preset in ("gold", "color"):
            plan = build_plan(preset, *self.image.size, corner_radius_mm=4)
            image = render(self.image, preset, plan)
            self.assertEqual(image.width, 530)
            self.assertEqual(image.getpixel((0, 0))[3], 0)
            blank = render(self.image, preset, plan, False, False)
            self.assertNotEqual(blank.getpixel((130, 120)), image.getpixel((130, 120)))
            if preset == "gold":
                metal = render(self.image, preset, plan, True, False)
                self.assertEqual(metal.getpixel((130, 120)), image.getpixel((130, 120)))
                self.assertEqual(metal.getpixel((400, 120)), blank.getpixel((400, 120)))
                self.assertNotEqual(metal.getpixel((400, 120)), image.getpixel((400, 120)))

    def test_offline_dimensions(self):
        self.assertTrue(build(self.folder, self.source, "color",
                              {"art_width_mm": 50, "margin_mm": 2}, False))
        plan = json.loads((self.folder / "build_plan.json").read_text("utf-8"))
        self.assertEqual(plan["board_mm"], [54, 29])
        self.assertFalse((self.folder / "artboard_gerber.zip").exists())

    def test_review_retains_failed_check(self):
        demo(self.folder)
        for case in ("aligned", "shifted"):
            output = self.folder / ("review-" + case)
            output.mkdir()
            shutil.copy(self.folder / case / "synthetic.zip", self.folder / "artboard_gerber.zip")
            self.assertEqual(review(self.folder, output), case == "aligned")
            self.assertTrue((output / "review.html").exists())
            self.assertTrue((output / "checks.json").exists())
