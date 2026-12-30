# -*- coding: utf-8 -*-
"""Adapter for the LCEDA Pro (嘉立创EDA专业版) command line interface."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_CLI_CANDIDATES = (
    r"D:\Program Files\LCEDA-Pro\lceda-pro.exe",
    r"D:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\LCEDA-Pro\lceda-pro.exe",
)


class EdaCliError(RuntimeError):
    pass


def find_cli(explicit: Optional[str] = None) -> str:
    """Locate lceda-pro.exe: --cli, then $PCBA_LCEDA_CLI, then common install paths, then PATH."""
    for cand in (explicit, os.environ.get("PCBA_LCEDA_CLI"), *DEFAULT_CLI_CANDIDATES,
                 shutil.which("lceda-pro")):
        if cand and Path(cand).exists():
            return str(cand)
    raise EdaCliError(
        "lceda-pro CLI not found. Install LCEDA Pro >= 4.1.105, pass --cli, or set PCBA_LCEDA_CLI.")


def _parse_json(stdout: str) -> Optional[Dict[str, Any]]:
    stdout = stdout.strip()
    if not stdout:
        return None
    try:
        obj = json.loads(stdout)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    # tolerate log lines printed before the JSON envelope
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    return None


def run_cli(cli: str, args: List[str], timeout_s: float = 180.0) -> Dict[str, Any]:
    try:
        proc = subprocess.run([cli, *args], capture_output=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise EdaCliError(f"lceda-pro {' '.join(args[:2])} timed out after {timeout_s:.0f}s") from exc
    stdout = proc.stdout.decode("utf-8", "replace").strip()
    stderr = proc.stderr.decode("utf-8", "replace").strip()
    payload = _parse_json(stdout)
    if payload is None:
        raise EdaCliError(
            f"lceda-pro returned no JSON (rc={proc.returncode}): {(stdout or stderr)[:400]}")
    return {"returncode": proc.returncode, "payload": payload, "stderr": stderr}


def open_headless(cli: str, timeout_s: float = 240.0) -> str:
    """Start a hidden editor session and return its session id."""
    res = run_cli(cli, ["open", "--headless", "true"], timeout_s=timeout_s)
    payload = res["payload"]
    value = payload.get("value") if isinstance(payload, dict) else None
    sid = None
    if isinstance(value, dict):
        sid = value.get("sessionId") or value.get("session_id") or value.get("id")
    if not sid:
        raise EdaCliError(f"could not read sessionId from open output: {json.dumps(payload)[:300]}")
    # A bare renderer accepts invoke before local project storage is initialized.
    time.sleep(22)
    return str(sid)


def invoke_code_file(cli: str, session: str, code_file: Any, timeout_ms: int = 240_000,
                     grace_s: float = 60.0) -> Dict[str, Any]:
    """Run a JS code file inside the editor session; returns the CLI JSON envelope."""
    res = run_cli(cli,
                  ["invoke", "--session", str(session), "--code-file", str(code_file),
                   "--timeout", str(int(timeout_ms))],
                  timeout_s=timeout_ms / 1000.0 + grace_s)
    return res["payload"]


def close_session(cli: str, session: str) -> bool:
    """Best-effort close of a session we opened ourselves."""
    try:
        response = run_cli(cli, ["session", "close", "--session", str(session), "--destroy", "true"], timeout_s=60)
        return bool(response["payload"].get("ok"))
    except (EdaCliError, OSError):
        return False
