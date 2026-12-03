"""The local catalog (made by tools/catalog/build.py) as entries of the search. Without a catalog for this Resolve: nothing."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from .search import Entry

log = logging.getLogger(__name__)
# Kinds the search does not have from elsewhere. Methods, settings and inputs are in api_describe and fusion_tools.
KINDS = (
    "effect",
    "transition",
    "title",
    "generator",
    "render_format",
    "preset",
    "keyboard_command",
    "menu_item",
    "fusion_action",
    "fusion_tool",
    "feature",
    "ai_feature",
)


def find(folder: Path, stub_sha: str) -> Path | None:
    """The newest catalog that was made from this API file. A catalog of another Resolve is never used."""
    files = folder.glob(f"*-{stub_sha[:12]}.sqlite") if stub_sha and folder.is_dir() else []
    return max(files, key=lambda f: f.stat().st_mtime, default=None)


def rows(path: Path, kinds: tuple[str, ...] = KINDS) -> list[dict[str, Any]]:
    marks = ",".join("?" * len(kinds))
    db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)  # read only: the server never changes the catalog
    try:
        return [json.loads(r[0]) for r in db.execute(f"select data from entries where kind in ({marks}) order by id", kinds)]
    finally:
        db.close()


def one(folder: Path, stub_sha: str, entry_id: str) -> dict[str, Any] | None:
    path = find(folder, stub_sha)
    if path is None:
        return None
    try:
        db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        try:
            row = db.execute("select data from entries where id = ?", (entry_id,)).fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        log.warning("the catalog %s cannot be read", path.name, exc_info=True)
        return None
    return json.loads(row[0]) if row else None


def hit(e: dict[str, Any]) -> dict[str, Any]:
    route = min(e["routes"], key=lambda r: r["tier"]) if e["routes"] else None
    from .docpages import note_for

    note = note_for(e)
    out: dict[str, Any] = {"type": "catalog", "id": e["id"], "kind": e["kind"], "name": e["label"]}
    if note.get("what"):
        out["what"] = note["what"]
    if e["page"]:
        out["page"] = e["page"]
    if route:
        out |= {"route": route["via"], "tools": [route["executor"]], "call": route["call_template"]}
        if route.get("preconditions"):
            out["needs"] = route["preconditions"]
    else:
        out |= {"route": "none", "why": e["no_route_reason"], "instead": e["workaround"]}
        if e["provenance"].get("start_with"):
            out["tools"] = [e["provenance"]["start_with"]]
    if e["requirements"].get("studio_only"):
        out["studio_only"] = True
    out["live_result"] = e["status"].get("live_result", "untested")
    return out


MORE_KINDS = ("api_method", "setting_key", "render_codec", "fusion_input", "native_mcp_tool")


def text_of(e: dict[str, Any]) -> str:
    from .docpages import note_for

    note = note_for(e)
    return " ".join([note.get("what", ""), note.get("when", ""), e["what"][:160]]).strip()


def catalog_entries(folder: Path, stub_sha: str, kinds: tuple[str, ...] = KINDS) -> list[Entry]:
    path = find(folder, stub_sha)
    if path is None:
        return []
    try:
        return [Entry("catalog", e["id"], hit(e), e["label"], tuple(e["aliases"]), text_of(e)) for e in rows(path, kinds)]
    except (sqlite3.Error, OSError, KeyError, json.JSONDecodeError):
        log.warning("the catalog %s cannot be read; searching without it", path.name, exc_info=True)
        return []
