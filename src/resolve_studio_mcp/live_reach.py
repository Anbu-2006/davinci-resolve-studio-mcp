"""What the live reach test found, per tool, taken from the feature cards (Phase 8).

Each card carries its routes and the last live result. capabilities() adds the same status to its search results, so a card, a
route and a search answer cannot disagree. feature_routes.json is generated from the cards and checked in CI.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from . import cards
from .errors import ResolveError

RANK = ["reached_api", "reached_file", "reached_fusion", "reached_outside", "reached_keys", "broken", "ui_only", "person_only", "not_tested"]


@lru_cache(maxsize=1)
def by_tool() -> dict[str, list[dict[str, Any]]]:
    """tool name -> [{feature, status, main}] for every route of every card."""
    out: dict[str, list[dict[str, Any]]] = {}
    for card in cards.all_cards().values():
        status = card["last_live"]["result"]
        main = set(card["routes"][0].get("tools") or [])
        tools = dict.fromkeys(tool for route in card["routes"] for tool in (route.get("tools") or []))
        for tool in tools:
            out.setdefault(tool, []).append({"feature": card["id"], "status": status, "main": tool in main})
    return out


def live(tool: str | None) -> dict[str, Any] | None:
    """The best live status of a tool's features, with the features. Where the tool is the way itself counts before where it is a
    fallback of another way."""
    rows = by_tool().get(tool or "", [])
    rows = [row for row in rows if row["main"]] or rows
    if not rows:
        return None
    best = min(rows, key=lambda row: RANK.index(row["status"]) if row["status"] in RANK else len(RANK))
    return {"status": best["status"], "features": [row["feature"] for row in rows][:6]}


def for_feature(name: str) -> dict[str, Any] | None:
    """The card summary behind a feature search row, or None when that row has no card."""
    try:
        card = cards.find(name)
    except ResolveError:  # a search word may fit several or none: then the row simply has no card summary
        return None
    return {
        "id": card["id"],
        "chat_ok": card["chat_ok"],
        "chat_why": card["chat_why"],
        "rung": card["routes"][0]["rung"],
        "hand_off": card["hand_off_text"],
    }
