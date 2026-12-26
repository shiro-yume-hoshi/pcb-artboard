import json
import unittest

from pcb_artboard.repair import fix_records, matches_saved_reference


SAVED = {"pcbUuid": "board", "vector": {"gold": {"id": "g"}, "opening": {"id": "m"},
                                       "silk": {"id": "s"}}, "outline": {"id": "o"}}


def record(kind, identity, **kwargs):
    return json.dumps(dict(type=kind, id=identity)) + "||" + json.dumps(kwargs) + "|\n"


def fixture(mask="", extra=""):
    return (record("DOCHEAD", "doc", uuid="board")
            + record("IMAGE", "g", layerId=1, startX=1, startY=5)
            + mask + record("IMAGE", "s", layerId=3)
            + record("POLY", "o", layerId=11) + extra)


class RepairTest(unittest.TestCase):
    def test_restore_missing(self):
        action, output = fix_records(fixture(), SAVED)
        self.assertEqual(action, "restore")
        self.assertIn('"layerId": 5', output)
        self.assertIn('"id": "m"', output)
        with self.assertRaisesRegex(ValueError, "already matches"):
            fix_records(output, SAVED)

    def test_realign_only_mask(self):
        damaged = fixture(record("IMAGE", "m", layerId=5, startX=3, startY=9))
        action, output = fix_records(damaged, SAVED)
        self.assertEqual(action, "realign")
        self.assertEqual(output, fixture(record("IMAGE", "m", layerId=5, startX=1, startY=5)))

    def test_refuses_unknown_or_ambiguous(self):
        for extra in (record("PAD", "p"), record("IMAGE", "g", layerId=1),
                      record("IMAGE", "other", layerId=5),
                      record("IMAGE", "m", layerId=5, locked=True),
                      record("IMAGE", "m", layerId=5, startX=2, startY=5, height=7)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                fix_records(fixture(extra=extra), SAVED)

    def test_wrong_pcb(self):
        with self.assertRaisesRegex(ValueError, "Wrong PCB"):
            fix_records(fixture(), dict(SAVED, pcbUuid="unrelated"))

    def test_initial_reload_only_allows_one_unit_of_rounding(self):
        def layer(command):
            return {".GTL": ["%FSLAX45Y45*%", "%MOMM*%", command]}
        ref = layer("G01X100Y-100D01*")
        self.assertTrue(matches_saved_reference(ref, layer("G01X101Y-101D01*")))
        self.assertFalse(matches_saved_reference(ref, layer("G01X102Y-101D01*")))
        self.assertFalse(matches_saved_reference(ref, layer("G01X100Y-100D02*")))
        self.assertFalse(matches_saved_reference(ref, {}))
