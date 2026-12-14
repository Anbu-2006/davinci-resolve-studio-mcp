"""Certification records (v0.5.0 H.4). Per (server version, reported model, date). A self-reported model name can only lower
trust: the level of a server version is the LOWEST level passed by any model that reported on it this version, never raised by a
report alone. The exam pool and the grading are added in H.4; this module holds the records and the level."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5")


def records_path(data_dir: Path) -> Path:
    f = data_dir / "certify"
    f.mkdir(parents=True, exist_ok=True)
    return f / "records.json"


def records(data_dir: Path) -> list[dict[str, Any]]:
    try:
        return json.loads(records_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def add(data_dir: Path, version: str, model: str, level: str, passed: bool, detail: dict[str, Any]) -> dict[str, Any]:
    rows = records(data_dir)
    row = {"version": version, "model": model[:60], "level": level, "passed": passed, "date": time.strftime("%Y-%m-%d"), **detail}
    rows.append(row)
    records_path(data_dir).write_text(json.dumps(rows[-200:], indent=1), encoding="utf-8")
    return row


def missing(data_dir: Path, version: str, target: str) -> str | None:
    """The first level below `target` not yet passed on this version (None: nothing missing); a level counts only after all below it."""
    passed = {r["level"] for r in records(data_dir) if r.get("version") == version and r.get("passed")}
    return next((lv for lv in LEVELS[: LEVELS.index(target)] if lv not in passed), None)


def level(data_dir: Path, version: str) -> str:
    """The highest level passed on this server version ('none' if nothing passed)."""
    passed = {r["level"] for r in records(data_dir) if r.get("version") == version and r.get("passed")}
    best = "none"
    for lv in LEVELS:
        if lv in passed:
            best = lv
        else:
            break
    return best
