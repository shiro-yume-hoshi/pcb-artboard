import unittest

from pcb_artboard.codegen import path_arrays, render_build_js
from pcb_artboard.planner import build_plan


class CodeGenerationTest(unittest.TestCase):
    def script(self, preset):
        return render_build_js(build_plan(preset, 900, 1800), assets_dir="assets", out_dir="out")

    def test_closed_paths(self):
        for preset in ("gold", "color"):
            for path in path_arrays(build_plan(preset, 900, 1800)):
                if path:
                    self.assertEqual(path[:2], path[-2:])
                    self.assertEqual(path.count("L"), 1)

    def test_white_masks_and_opening(self):
        js = self.script("gold")
        self.assertIn("const TRACE = [0.6, 0.4, 0.4, 2, true, true]", js)
        self.assertIn("IMG_H, ...TRACE", js)
        for pattern in ("goldCp, 1,", "goldCp, 5,", "silkCp, 3,"):
            self.assertIn(pattern, js)

    def test_color_frame(self):
        js = self.script("color")
        for pattern in ("pcb_PrimitiveObject.create", "1, cuPoly, 16", "5, mkPoly, 20", "11, oPoly"):
            self.assertIn(pattern, js)

    def test_save_before_export(self):
        js = self.script("gold")
        self.assertLess(js.index("if (!out.saved)"), js.index("getGerberFile"))
        self.assertIn("p.parentProjectUuid === uuid", js)

    def test_preserve_independent_foreground_bounds(self):
        plan = build_plan("gold", 900, 1800)
        plan["ink_bounds_px"] = {"gold": [18, 18, 882, 1782], "silk": [77, 125, 874, 1754]}
        js = render_build_js(plan, assets_dir="assets", out_dir="out")
        self.assertIn('"gold": [18, 18, 882, 1782]', js)
        self.assertIn("ART_TOP - ART_H*y/IMG_H", js)
        self.assertIn("place(goldCp, 5, bounds.gold)", js)
        self.assertIn("place(silkCp, 3, bounds.silk)", js)

    def test_no_fallback_to_an_unrelated_pcb(self):
        js = self.script("color")
        self.assertNotIn("pcbs[0]", js)
        self.assertIn("p.uuid === KNOWN.pcbUuid", js)
        self.assertIn("if (KNOWN.projectUuid) for", js)

    def test_creation_is_bounded_and_single_attempt(self):
        js = self.script("gold")
        self.assertEqual(js.count("createProject("), 1)
        self.assertIn("bounded(eda.dmt_Project.createProject", js)
        self.assertNotIn("waitForReady(", js)
        self.assertIn("ids.includes(uuid)", js)
        self.assertIn("out.step = 'waitForPCB'", js)
