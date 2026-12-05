"""What the reach test of 0.4.1 found, per tool: which features of Resolve a tool serves, and whether that was reached live with proof.

data/feature_routes.json names the tool(s) of each feature; data/coverage.json holds the live status (tools/catalog/reach.py). capabilities()
adds this to its answers, so the search and the coverage matrix say the same.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Any


def _data(name: str) -> dict[str, Any]:
    try:
        return dict(json.loads(resources.files("resolve_studio_mcp.data").joinpath(name).read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


NAMES = re.compile(r"(?<![.\w])[a-z]+_[a-z_]+\b")  # tool names; feature ids (after a dot) are not tools


@lru_cache(maxsize=1)
def by_tool() -> dict[str, list[dict[str, Any]]]:
    """tool name -> [{feature, status, main}] for every feature whose best route (main) or fallback names that tool."""
    rows = _data("coverage.json").get("rows", {})
    out: dict[str, list[dict[str, Any]]] = {}
    for r in _data("feature_routes.json").get("routes", []):
        status = (rows.get(r["id"]) or {}).get("status", "not_tested")
        main = set(NAMES.findall(r["call"]))
        for tool in dict.fromkeys(NAMES.findall(f"{r['call']} {r['fallback']}")):
            out.setdefault(tool, []).append({"feature": r["id"], "status": status, "main": tool in main})
    return out


def live(tool: str | None) -> dict[str, Any] | None:
    """The best live status of a tool's features, with the features. Where the tool is the way itself counts before where it is a
    fallback of another way."""
    rows = by_tool().get(tool or "", [])
    rows = [r for r in rows if r["main"]] or rows
    if not rows:
        return None
    rank = ["reached_api", "reached_file", "reached_fusion", "reached_outside", "reached_keys", "broken", "ui_only", "person_only", "not_tested"]
    best = min(rows, key=lambda r: rank.index(r["status"]) if r["status"] in rank else len(rank))
    return {"status": best["status"], "features": [r["feature"] for r in rows][:6]}
