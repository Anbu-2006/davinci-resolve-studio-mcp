"""C6 and C10: Fusion actions, and the headings of the reference manual. Reads only: no action is run, no manual text is copied.

The headings stay in the local catalog. In git they are only page numbers and counts.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from resolve_studio_mcp.toolsets.fusion import OK_ACTIONS

from . import chapters
from .base import entry

PART_PAGE = {
    "media": "media",
    "cut": "cut",
    "edit": "edit",
    "fusion": "fusion",
    "color": "color",
    "fairlight": "fairlight",
    "deliver": "deliver",
    "photo": "photo",
}
# Headings about reading the manual itself, not about something Resolve can do.
NOT_A_FEATURE = re.compile(r"^(contents|introduction|about|overview|welcome|regulatory|safety|warranty|copyright|index|glossary)\b", re.I)
AI = re.compile(
    r"\b(ai|intelli\w*|magic mask|smart reframe|super ?scale|speed warp|voice isolation|neural|relight|depth map|cinefocus|ultranr|transcri\w+)\b",
    re.I,
)
STUDIO = re.compile(r"[(]Studio( Version)? Only[)]", re.I)


# ------------------------------------------------------------------------------------ Fusion actions
def action_list(app: Any) -> list[dict[str, str]]:
    """[{id, name}] of every Fusion action. ActionManager and GetActions are in dir() of the running Resolve."""
    manager = app.Fusion().ActionManager
    found = manager.GetActions() or {}
    return [{"id": str(a.ID), "name": str(a.Name)} for a in (found.values() if isinstance(found, dict) else found)]


def actions(rows: list[dict[str, str]], version: str) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        allowed = r["id"] in OK_ACTIONS
        route = {
            "tier": 7,
            "via": "fusion",
            "executor": "fusion_action",
            "call_template": f"fusion_action op=run action={r['id']}",
            "risk": "destructive" if re.search(r"delete|cut|undo", r["id"], re.I) else "additive",
            "verifier": "the tools before and after, then look at a frame",
        }
        out.append(
            entry(
                "fusion_action",
                r["id"],
                label=r["name"],
                page=["fusion"],
                routes=[route] if allowed else [],
                no_route_reason=""
                if allowed
                else "Not on the fixed list of harmless actions: it may close something, run code, touch files or only open a window.",
                workaround="" if allowed else "Use edit_fusion or fusion_comps, or ask the user to do it on the Fusion page.",
                pitfalls=["Some actions need a selected tool or the Fusion page."],
                status={"documented": False, "discovered_live": True, "live_result": "untested", "tested_build": version},
                provenance={"source": "ActionManager.GetActions"},
            )
        )
    return out


# ------------------------------------------------------------------------------------ manual
def headings(pdf: Path) -> list[dict[str, Any]]:
    """The bookmarks of the manual: depth, title, page, and the titles above. Needs the package pypdf; without it: an empty list."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return []
    reader, rows = PdfReader(str(pdf)), []

    def walk(items: list[Any], depth: int, above: list[str]) -> None:
        last = ""
        for x in items:
            if isinstance(x, list):
                walk(x, depth + 1, [*above, last])
                continue
            last = " ".join(str(x.title).split())
            rows.append({"depth": depth, "title": last, "page": reader.get_destination_page_number(x) + 1, "above": above})

    walk(reader.outline, 0, [])
    return rows


def page_of(above: list[str]) -> list[str]:
    part = " ".join(above[:1]).lower()
    return sorted({p for word, p in PART_PAGE.items() if re.search(rf"\b{word}\b", part)})


def close_task(title: str, index: Any) -> str:
    """The call of an everyday task whose words are nearly all in the heading; otherwise ''. Only a hint: nobody checked it."""
    from resolve_studio_mcp import search

    said = set(search.query_words(title))
    hit = next(iter(index.search(title, 1, ("task",))), None)
    if hit is None or len(said) < 2 or hit.get("possible") == "no":
        return ""
    task = next((x for x in search.tasks() if hit["id"] in (f"task:{x['id']}", x["id"])), None)
    if task is None:  # the search may also answer with another kind of entry
        return ""
    phrases = [set(search.query_words(x)) for x in (task["what"], *task["say"])]
    best = max(len(said & ph) / len(said | ph) for ph in phrases if ph)
    return str(hit.get("call") or "") if best >= 0.6 else ""


def chapter_numbers(rows: list[dict[str, Any]]) -> dict[int, tuple[str, str]]:
    """The decisions by chapter, but only for the manual they were written for."""
    found = sum(r["depth"] == 1 for r in rows), sum(r["depth"] >= 2 and not NOT_A_FEATURE.match(r["title"]) for r in rows)
    return chapters.decisions() if found == chapters.MADE_FOR else {}


BOOKS = {"manual": "Reference Manual", "new21": "New Features Guide 21"}


def features(rows: list[dict[str, Any]], index: Any, version: str, book: str = "manual", lowest: int = 2) -> list[dict[str, Any]]:
    """One entry for each heading that names something to do (the two lowest levels)."""
    out, seen, chapter, known = [], {}, 0, chapter_numbers(rows) if book == "manual" else {}
    for r in rows:
        chapter += r["depth"] == 1
        if r["depth"] < lowest or NOT_A_FEATURE.match(r["title"]):
            continue
        seen[r["page"]] = seen.get(r["page"], 0) + 1
        kind = "ai_feature" if AI.search(r["title"]) else "feature"
        title = STUDIO.sub("", r["title"]).strip()
        hint = close_task(title, index)
        can, tool = known.get(chapter, ("", ""))
        why = {"no": chapters.WHY_NOT, "info": chapters.WHY_INFO}.get(
            can, chapters.WHY_AREA if can else "Nobody matched this part of the manual to a tool."
        )
        start = f"Start with {tool}" + (", which does only part of it. " if can == "partly" else ". ") if tool and can in ("yes", "partly") else ""
        out.append(
            entry(
                kind,
                f"{book}/p{r['page']:04d}/{seen[r['page']]}",
                label=title,
                page=page_of(r["above"]),
                no_route_reason=why,
                workaround=start + (f"Maybe: {hint}. " if hint and can != "info" else "") + f"By hand: {BOOKS[book]}, page {r['page']}.",
                requirements={"studio_only": title != r["title"]},
                doc_ref=f"{BOOKS[book]}, page {r['page']}",
                status={"documented": True, "live_result": "untested", "tested_build": version},
                provenance={
                    "source": f"bookmarks of the {BOOKS[book]}",
                    "under": r["above"],
                    "chapter": chapter,
                    "can": can,
                    "start_with": tool if start else "",
                },
            )
        )
    return out


# ------------------------------------------------------------------------------------ headings that are exact names
NODE_CHAPTERS, EFFECT_CHAPTERS = range(88, 125), range(154, 170)


def plain(text: str) -> str:
    """'Bender 3D [3Bn]' -> 'bender3d'"""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"[\[(].*?[\])]", "", text).lower())


def link(headings: list[dict[str, Any]], others: list[dict[str, Any]]) -> int:
    """Headings that are exactly the name of a Fusion tool or effect, in the chapters about them, get its routes. Only the heading of the
    tool itself (second level), never a setting below it; and New Features Guide headings such as "AI CineFocus" whose name, without
    "AI ", is exactly an effect or Fusion tool. Returns how many were linked."""
    named: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for e in others:
        if e["kind"] in ("fusion_tool", "effect") and e["routes"]:
            named.setdefault((e["kind"], plain(e["label"])), []).append(e)
    linked = 0
    for h in headings:
        chapter, under = h["provenance"].get("chapter", 0), h["provenance"].get("under", [])
        if not h["provenance"].get("can") or len(under) != 2:
            continue
        kind = "fusion_tool" if chapter in NODE_CHAPTERS else "effect" if chapter in EFFECT_CHAPTERS else ""
        found = named.get((kind, plain(h["label"])), [])
        if not found:
            continue
        best = min(found, key=lambda e: ("photo/" in e["id"], e["id"]))
        h["routes"], h["no_route_reason"], h["workaround"] = [dict(r) for r in best["routes"]], "", ""
        h["provenance"]["same_name_as"] = best["id"]
        linked += 1
    for h in headings:  # the New Features Guide says "AI CineFocus" for the effect CineFocus: exact names only, after "AI "
        if ":new21/" not in h["id"] or h["routes"]:
            continue
        name = plain(h["label"])
        name = name[2:] if h["label"].lower().startswith("ai ") else name
        found = named.get(("effect", name), []) or named.get(("fusion_tool", name), [])
        if not found:
            continue
        best = min(found, key=lambda e: ("photo/" in e["id"], e["id"]))
        h["routes"], h["no_route_reason"], h["workaround"] = [dict(r) for r in best["routes"]], "", ""
        h["provenance"]["same_name_as"] = best["id"]
        linked += 1
    return linked
