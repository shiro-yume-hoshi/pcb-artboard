import json
import tempfile
import unittest
from pathlib import Path

from examples.readiness_report import summarize


class ProbeReportTest(unittest.TestCase):
    def test_recovery_requires_accepted_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "summary.json").write_text('[{"case": 0, "ok": false}]')
            for stage in ("before", "after"):
                folder = root / "case-00" / "result" / stage
                folder.mkdir(parents=True)
                for i, payload in enumerate(({"error": {"code": "REQUEST_TIMEOUT"}},
                                             {"ok": True, "value": ["pcb"]}), 1):
                    (folder / f"probe-{i}.json").write_text(json.dumps(payload))
            (folder.parent / "before" / "export.js").touch()
            result = summarize(root)
            self.assertEqual(result["timeouts"], 2)
            self.assertEqual(result["recovered"], 1)
            self.assertEqual(result["verified"], 0)
