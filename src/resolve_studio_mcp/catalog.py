"""The local catalog (made by the build_catalog tool or tools/catalog/build.py) as entries of the search.

Without a catalog for this Resolve: nothing.
"""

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


def built_for(path: Path) -> str:
    """'21.2.0.6' from '21.2.0.6-0157d58c6796.sqlite'."""
    return path.name.rsplit("-", 1)[0]


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split(".") if x.isdigit()) or (0,)


def find(folder: Path, stub_sha: str, api_version: str = "") -> Path | None:
    """The newest catalog made from this API file. After a Resolve update (a new API file, no catalog yet) the newest catalog of the
    same major version stands in, so keys, menus and effects stay findable; its hits say which build it was made for. A catalog of
    another major version is never used."""
    if not stub_sha or not folder.is_dir():
        return None
    exact = max(folder.glob(f"*-{stub_sha[:12]}.sqlite"), key=lambda f: f.stat().st_mtime, default=None)
    major = api_version.split(".")[0]
    if exact is not None or not major.isdigit():
        return exact
    same = [f for f in folder.glob(f"{major}*-*.sqlite") if built_for(f).split(".")[0] == major]
    return max(same, key=lambda f: (_key(built_for(f)), f.stat().st_mtime), default=None)


def rows(path: Path, kinds: tuple[str, ...] = KINDS) -> list[dict[str, Any]]:
    marks = ",".join("?" * len(kinds))
    db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)  # read only: the server never changes the catalog
    try:
        return [json.loads(r[0]) for r in db.execute(f"select data from entries where kind in ({marks}) order by id", kinds)]
    finally:
        db.close()


def one(folder: Path, stub_sha: str, entry_id: str, api_version: str = "") -> dict[str, Any] | None:
    path = find(folder, stub_sha, api_version)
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


def hit(e: dict[str, Any], older: str = "") -> dict[str, Any]:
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
    if older:
        out["catalog_of"] = f"{older}: an older build of this Resolve; if the call fails, the item may have changed"
    return out


MORE_KINDS = ("api_method", "setting_key", "render_codec", "fusion_input", "native_mcp_tool")


def text_of(e: dict[str, Any]) -> str:
    from .docpages import note_for

    note = note_for(e)
    return " ".join([note.get("what", ""), note.get("when", ""), e["what"][:160]]).strip()


def catalog_entries(folder: Path, stub_sha: str, kinds: tuple[str, ...] = KINDS, api_version: str = "") -> list[Entry]:
    path = find(folder, stub_sha, api_version)
    if path is None:
        return []
    older = "" if path.name.endswith(f"-{stub_sha[:12]}.sqlite") else built_for(path)
    try:
        return [Entry("catalog", e["id"], hit(e, older), e["label"], tuple(e["aliases"]), text_of(e)) for e in rows(path, kinds)]
    except (sqlite3.Error, OSError, KeyError, json.JSONDecodeError):
        log.warning("the catalog %s cannot be read; searching without it", path.name, exc_info=True)
        return []


def summary(path: Path) -> dict[str, Any]:
    """What is in one catalog file: entries by kind and when each source was built. Read only."""
    db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        counts = dict(db.execute("select kind, count(*) from entries group by kind order by kind"))
        facts = dict(db.execute("select key, value from facts"))
    finally:
        db.close()
    built = {k.removeprefix("built:"): v for k, v in facts.items() if k.startswith("built:")}
    return {"entries": sum(counts.values()), "by_kind": counts, "built": built}
