import base64
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from pcb_artboard.color import check_color
from pcb_artboard.planner import build_plan


class ProjectColorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "Card.eprj3"
        self.project.write_text(json.dumps({"profile": {"pcbs": {"pcb": {"title": "PCB1"}}}}))
        self.plan = build_plan("color", 10, 20)
        art = self.plan["art"]
        art["print_px"] = [10, 20]
        self.image = self.root / "assets" / "art.png"
        self.image.parent.mkdir()
        Image.new("RGB", (10, 20), "orange").save(self.image)
        self.archive = self.root / "artboard_gerber.zip"
        with ZipFile(self.archive, "w") as z:
            z.writestr("test.FCTS", b"x" * 21000)
        (self.root / "build_result.json").write_text(json.dumps({"value": dict(
            projectName="Card", pcbUuid="pcb", saved=True, step="done", art={"id": "obj"})}))
        self.pcb = self.root / "pcb" / "PCB1.epcb2"
        self.pcb.parent.mkdir()
        self.obj = dict(startX=art["start_x_mil"], startY=art["start_y_mil"], width=art["w_mil"],
                        height=art["h_mil"], layerId=3, path="blob:a", angle=0, mirror=False)
        self.options = dict(self.plan["silk_opts"])
        self.records = [
            ("DOCHEAD", "head", dict(docType="PCB", uuid="pcb")),
            ("OBJ", "obj", self.obj),
            ("SILK_OPTS", '["SILK_OPTS",3]', self.options),
            ("BLOB", "a", dict(content="data:image/png;base64," +
                               base64.b64encode(self.image.read_bytes()).decode())),
        ]

    def inspect(self, archive=None):
        self.pcb.write_text("".join(json.dumps(dict(type=t, id=i)) + "||" + json.dumps(data) + "|\n"
                                    for t, i, data in self.records))
        return check_color(self.project, self.root, self.plan, archive or self.archive)

    def test_matching_artwork_never_certifies_fcts_pixels(self):
        result = self.inspect()
        self.assertEqual(result.level, "pass")
        self.assertFalse(result.evidence["fcts_pixels_verified"])

    def test_one_changed_pixel(self):
        with Image.open(self.image) as image:
            changed = image.copy()
        changed.putpixel((4, 5), (1, 2, 3))
        changed.save(self.image)
        result = self.inspect()
        self.assertEqual(result.level, "fail")
        self.assertEqual(result.evidence["different_pixels"], 1)

    def test_bad_placement_or_resource(self):
        for key, value in dict(startY=-1, width=1, mirror=True, angle=90, path="blob:b", layerId=4).items():
            original = self.obj[key]
            self.obj[key] = value
            self.assertEqual(self.inspect().level, "fail", key)
            self.obj[key] = original

    def test_duplicate_or_invalid_blob(self):
        self.records.append(self.records[-1])
        self.assertEqual(self.inspect().level, "fail")
        self.records.pop()
        self.records[-1][2]["content"] = "data:image/png;base64,!"
        self.assertEqual(self.inspect().level, "fail")

    def test_wrong_base_color(self):
        self.options["baseColor"] = "#000000"
        self.assertEqual(self.inspect().level, "fail")

    def test_mixed_archive(self):
        other = self.root / "other.zip"
        other.write_bytes(b"wrong run")
        self.assertEqual(self.inspect(other).level, "fail")
