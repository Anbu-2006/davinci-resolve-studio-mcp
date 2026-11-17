"""Shipped knowledge (original text, MIT): page guides, recipes and quirks, plus lookups into the local docs index.

Shipped files live in ``resolve_studio_mcp/data``:
* ``pages/<page>.md``   — what each Resolve page does, every feature and sub-feature, and how to reach it here.
* ``recipes/<name>.md`` — step-by-step tool sequences for common jobs.
* ``quirks.json``       — known 21.x behaviours that make a call fail or lie, with the workaround.

Blackmagic's own documentation is never shipped; it is read from the user's install into the local index
(``CapabilityIndex.docs``) and served by ``guide(topic=<section id>)``.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from .index import CapabilityIndex, best_route, route_how


def _data_dir():
    return resources.files("resolve_studio_mcp.data")


@lru_cache(maxsize=None)
def _md_folder(folder: str) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        d = _data_dir().joinpath(folder)
        for entry in d.iterdir():
            if entry.name.endswith(".md"):
                out[entry.name[:-3]] = entry.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError, ModuleNotFoundError):
        pass
    return out


def pages() -> dict[str, str]:
    return _md_folder("pages")


def recipes() -> dict[str, str]:
    return _md_folder("recipes")


@lru_cache(maxsize=1)
def quirks() -> list[dict[str, Any]]:
    try:
        return json.loads(_data_dir().joinpath("quirks.json").read_text(encoding="utf-8")).get("quirks", [])
    except (FileNotFoundError, ModuleNotFoundError, json.JSONDecodeError):
        return []


def quirks_for(method_or_topic: str) -> list[dict[str, Any]]:
    key = method_or_topic.lower()
    return [q for q in quirks() if key in (q.get("applies_to") or "").lower() or key in q.get("id", "").lower()]


def _first_line(md: str) -> str:
    for line in md.splitlines():
        s = line.strip().lstrip("#").strip()
        if s:
            return s
    return ""


def overview(index: CapabilityIndex | None) -> dict[str, Any]:
    feats = index.map.get("features", []) if index else []
    by_page: dict[str, int] = {}
    for f in feats:
        by_page[f["page"]] = by_page.get(f["page"], 0) + 1
    return {
        "start_here": ["status() to check the connection", "state_snapshot() to see the open project",
                       "capabilities(query='what you want to do') to find the route",
                       "guide(topic='<page or recipe>') for how a feature works"],
        "pages": {name: _first_line(md) for name, md in sorted(pages().items())},
        "recipes": {name: _first_line(md) for name, md in sorted(recipes().items())},
        "features_per_page": by_page,
        "quirks": len(quirks()),
        "doc_sources_on_this_machine": {k: len(v) for k, v in (index.docs.items() if index else [])},
        "safety": ["Writes are checked against RESOLVE_STUDIO_MCP_PROJECTS (if set).",
                   "Destructive calls return CONFIRMATION_REQUIRED with a preview and confirm_token; show the preview "
                   "to the user and repeat the identical call with the token. A .drp backup is made first.",
                   "Workflow tools default to dry_run=true: they return the plan; repeat with dry_run=false.",
                   "Every write is read back; check result.verify.status (verified / silent_failure / mismatch)."],
    }


def lookup(index: CapabilityIndex | None, topic: str) -> dict[str, Any]:
    """Resolve a guide topic: page, recipe, quirks, doc section id, feature, class, Class.Method, TypedDict, Fusion tool."""
    t = topic.strip()
    low = t.lower()
    if not t or low in ("overview", "index", "help"):
        return {"topic": "overview", **overview(index)}
    if low in pages():
        return {"topic": f"page:{low}", "markdown": pages()[low]}
    if low in recipes():
        return {"topic": f"recipe:{low}", "markdown": recipes()[low]}
    if low == "quirks":
        return {"topic": "quirks", "quirks": quirks()}
    if low == "docs" and index:
        return {"topic": "docs", "sections": index.doc_topics(),
                "note": "Read one with guide(topic='<id>'). These come from the Resolve install on this machine."}
    if index:
        sec = index.doc_section(t)
        if sec:
            return {"topic": t, "source": "local Resolve documentation", **sec}
        if "." in t:
            cls, _, name = t.partition(".")
            m = index.method(cls, name)
            if m:
                return {"topic": t, "method": _method_card(index, m), "quirks": quirks_for(name)}
        cls_info = index.describe_class(t)
        if cls_info:
            return {"topic": t, **cls_info}
        if t in index.typed_dicts:
            return {"topic": t, "typed_dict": index.typed_dicts[t]}
        if t in index.fusion_tools:
            return {"topic": t, "fusion_tool": index.fusion_tools[t]}
        feat = index.feature(t)
        if feat:
            routes = sorted(feat["routes"])
            return {"topic": feat["feature"], "feature": feat, "best_route": best_route(routes),
                    "how": route_how(feat["routes"]), "quirks": quirks_for(feat["feature"])}
        hits = index.search(t, limit=10)
        if hits:
            return {"topic": t, "not_exact": True, "closest": hits}
    return {"topic": t, "not_found": True, "available": overview(index)}


def _method_card(index: CapabilityIndex, m: dict[str, Any]) -> dict[str, Any]:
    card = {k: m.get(k) for k in ("qualified", "signature", "doc", "returns", "risk", "studio_only", "needs_extras",
                                  "added_in", "async_status", "deprecated_in_readme")}
    card["params"] = m.get("params", [])
    td = {}
    for p in m.get("params", []):
        for name in index.typed_dicts:
            if p.get("type") and name in p["type"]:
                td[name] = index.typed_dicts[name]
    if td:
        card["typed_dicts"] = td
    refs = m.get("readme_sections") or []
    if refs:
        card["readme_sections"] = refs
        card["readme_excerpt"] = [{"id": r, "title": (index.doc_section(r) or {}).get("title")} for r in refs[:5]]
    return card


__all__ = ["pages", "recipes", "quirks", "quirks_for", "overview", "lookup"]
