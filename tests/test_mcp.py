"""Exercise the actual SDK client and server over stdio."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image

from tests.test_exposure import rectangle


@unittest.skipUnless(importlib.util.find_spec("mcp"), "requires the mcp extra")
class StdioTest(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "测试 空格"
            root.mkdir()
            Image.new("RGB", (10, 10), "orange").save(root / "card.png")
            Image.new("RGB", (10, 10)).save(root.parent / "private.png")
            params = StdioServerParameters(command=sys.executable, args=[
                "-m", "pcb_artboard.mcp_server", "--root", str(root)],
                env={"PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONUTF8": "1"})
            async with stdio_client(params) as streams, ClientSession(*streams) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                self.assertEqual(names, {"artboard_" + n for n in ("presets", "plan", "build", "check", "preview")})

                async def call(name, **kwargs):
                    reply = await session.call_tool("artboard_" + name, kwargs)
                    self.assertFalse(reply.isError, str(reply.content)[:300])
                    return reply.structuredContent

                self.assertFalse((await call("presets"))["eda_enabled"])
                args = dict(image="card.png", preset="gold", art_width_mm=10)
                self.assertEqual((await call("plan", **args))["board_mm"], [10, 10])
                result = await call("build", **args)
                self.assertTrue(result["dry_run"])
                self.assertTrue(Path(result["script"]).exists())
                self.assertNotEqual((await call("build", **args))["out"], result["out"])
                for bad in (dict(args, dry_run=False), dict(args, image="../private.png"),
                            dict(args, margin_mm=-1), dict(args, corner_radius_mm=-3)):
                    error = await session.call_tool("artboard_build", bad)
                    self.assertTrue(error.isError)

                for shift in (0, 2):
                    with ZipFile(root / "demo.zip", "w") as z:
                        z.writestr("demo.GKO", rectangle())
                        z.writestr("demo.GTL", rectangle())
                        z.writestr("demo.GTS", rectangle(shift))
                        z.writestr("demo.GTO", "%FSLAX45Y45*%\n%MOMM*%\nM02*")
                    files = dict(gerber="demo.zip", plan=result["plan"])
                    report = await call("check", **files)
                    self.assertEqual(report["ok"], shift == 0)
                    self.assertEqual(report["checks"][-1]["evidence"]["coverage_pct"], 100 - 10 * shift)
                review = await call("preview", **files)
                self.assertEqual(review["summary"]["metrics"]["blocked"]["area_mm2"], 20)
                self.assertTrue(Path(review["page"]).is_file())
