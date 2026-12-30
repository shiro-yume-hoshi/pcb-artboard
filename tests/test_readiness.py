import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pcb_artboard.eda import EdaCliError
from pcb_artboard.repair import open_verified


class ReadinessTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        for name in ("run_cli", "invoke_code_file", "close_session"):
            mock = patch("pcb_artboard.repair." + name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.run_cli.side_effect = [{"payload": {"ok": True, "value": {"sessionId": i}}}
                                    for i in ("one", "two")]
        self.close_session.return_value = True

    def probe(self):
        return open_verified("cli", "board.eprj3", "pcb", self.out)

    def test_timeout_reopens_once(self):
        self.invoke_code_file.side_effect = [
            {"ok": False, "error": {"code": "REQUEST_TIMEOUT"}}, {"ok": True, "value": ["pcb"]}]
        self.assertEqual(self.probe(), "two")
        self.close_session.assert_called_once_with("cli", "one")
        self.assertTrue((self.out / "probe-1.json").is_file())
        self.assertTrue((self.out / "probe-2.json").is_file())

    def test_unconfirmed_close_blocks_retry(self):
        self.invoke_code_file.return_value = {"ok": True, "value": []}
        self.close_session.return_value = False
        with self.assertRaises(EdaCliError):
            self.probe()
        self.assertEqual(self.run_cli.call_count, 1)

    def test_wrong_project_never_retries(self):
        self.invoke_code_file.return_value = {"ok": True, "value": ["other"]}
        with self.assertRaises(EdaCliError):
            self.probe()
        self.assertEqual(self.run_cli.call_count, 1)
        self.close_session.assert_called_once()

    def test_repeated_timeout_is_bounded(self):
        self.invoke_code_file.return_value = {"ok": True, "value": []}
        with self.assertRaises(EdaCliError):
            self.probe()
        self.assertEqual(self.close_session.call_count, 2)
