"""Exercise local MCP tools. Only --build-eda creates a real new LCEDA project."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(real):
    root = Path(__file__).resolve().parents[1]
    args = ["-m", "pcb_artboard.mcp_server", "--root", str(root)]
    if real:
        args.append("--enable-eda")
    params = StdioServerParameters(command=sys.executable, args=args,
                                   env={"PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONUTF8": "1"})
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(name, **kwargs):
            reply = await session.call_tool("artboard_" + name, kwargs, read_timeout_seconds=timedelta(minutes=12))
            if reply.isError:
                raise RuntimeError(str(reply.content)[:1000])
            return reply.structuredContent

        inputs = dict(image="examples/samples/card_900x1800.png", preset="gold")
        print("EDA enabled:", (await call("presets"))["eda_enabled"])
        print("Board (mm):", (await call("plan", **inputs))["board_mm"])
        built = await call("build", **inputs, dry_run=not real)
        print("Build:", built["out"], flush=True)
        if real:
            files = dict(gerber=built["gerber"], plan=built["plan"])
        else:
            files = dict(gerber="runs/exposure-demo/shifted/synthetic.zip",
                         plan="runs/exposure-demo/build_plan.json")
        report = await call("check", **files)
        metrics = report["checks"][-1]["evidence"]
        print(json.dumps(dict(ok=report["ok"], coverage_pct=metrics.get("coverage_pct"), out=report["out"])))
        if report["ok"] != real or (not real and metrics.get("coverage_pct") != 80):
            raise RuntimeError("Unexpected manufacturing check result")
        print("Review:", (await call("preview", **files))["page"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-eda", action="store_true")
    asyncio.run(run(parser.parse_args().build_eda))
