import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from pcb_artboard.dfm import check_gerber
from pcb_artboard.planner import build_plan


class GerberTest(unittest.TestCase):
    def check(self, preset="gold", **changes):
        header = "%FSLAX45Y45*%\n%MOMM*%\n"
        line = header + "X0Y0D02*\nX10000000Y20000000D01*\nM02*"
        layers = dict(GKO=line, GTL=line, GTS=line)
        layers.update(changes)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "board.zip"
            with ZipFile(archive, "w") as z:
                for suffix, data in layers.items():
                    if data is not None:
                        z.writestr("test/board." + suffix, data)
            report = check_gerber(archive, build_plan(preset, 900, 1800))
        return {c.id for c in report.checks if c.level == "fail"}, report

    def test_present_layers_and_units(self):
        failures, report = self.check()
        self.assertTrue(report.ok)
        self.assertEqual(report.board_bbox_mm, [0, 0, 100, 200])

    def test_mask_empty_or_missing(self):
        for data in ("G04 header*\nM02*", None):
            self.assertEqual(self.check(GTS=data)[0], {"exposed_copper"})

    def test_multiple_missing_layers(self):
        self.assertEqual(self.check("color", GTL=None, GKO=None)[0],
                         {"exposed_copper", "color_print_layer", "outline_present"})

    def test_color_size_independent_of_copper(self):
        self.assertEqual(self.check("color", FCTS=b"tiny")[0], {"color_print_layer"})
        self.assertEqual(self.check("color", FCTS=b"x" * 21000, GTL=None)[0], {"exposed_copper"})
