"""Live results for the catalog: from sweep.py, and from the server's own log of API calls.

verified = tried and read back. called = Resolve took the call without an error; its effect was not looked at. failed, skipped, untested.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def from_sweep(path: Path, build: str = "") -> dict[str, dict[str, str]]:
    """build: the Resolve the sweep ran on, when it is not the one the catalog is made for (an older build of the same major)."""
    out: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        r = json.loads(line)
        out[r["id"]] = {"result": "failed" if r["result"] == "started" else r["result"], "note": r["note"], "on": r["on"]}
        if build:
            out[r["id"]]["build"] = build
    return out


def from_log(path: Path) -> dict[str, dict[str, str]]:
    """Only calls that Resolve took, and only in the test project."""
    out: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []:
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("call") and r.get("ok") is True and r.get("project") == "MCP_TEST":
            out[f"api_method:{r['call']}"] = {"result": "called", "note": "Resolve took the call", "on": str(r["ts"])[:10]}
    return out


def apply(entries: list[dict[str, Any]], results: dict[str, dict[str, str]], version: str) -> int:
    """Write the results into the entries. An entry without a record is 'untested', whatever was there before."""
    n = 0
    for e in entries:
        r = results.get(e["id"])
        status = {k: v for k, v in e["status"].items() if k not in ("live_result", "tested_on", "live_note")}
        e["status"] = {**status, "live_result": r["result"] if r else "untested"}
        if r:  # the build it really ran on: a result of 21.2.0.6 never reads as tested on 21.2.1.7
            e["status"] |= {"tested_build": r.get("build") or version, "tested_on": r["on"], "live_note": r["note"]}
            n += 1
    return n
