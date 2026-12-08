"""Feature cards (v0.5.0 Phase 8): one card per Resolve feature with its routes in ladder order. The cards are the source:
data/feature_routes.json is generated from them (tools/catalog/cards.py) and a CI test checks that they agree.

The ladder, best first: api > fusion_script > fusion_button > fusion_action > file > outside_tool > inside_bridge > midi > uia_bg >
post_bg > vision_bg > burst_key > burst_pointer > hand_off. Background rungs never move the person's cursor or take the focus;
burst rungs need the person's approval per action (R17/R18); hand_off is the person doing it, with a pause card.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Any

from .errors import ResolveError
from .search import STOP as SEARCH_STOP

LADDER = ("api", "fusion_script", "fusion_button", "fusion_action", "file", "outside_tool", "inside_bridge", "midi", "uia_bg", "post_bg",
          "vision_bg", "burst_key", "burst_pointer", "hand_off")  # fmt: skip
STOP = SEARCH_STOP | frozenset({"resolve", "davinci", "studio", "feature"})


@lru_cache(maxsize=1)
def all_cards() -> dict[str, dict[str, Any]]:
    folder = resources.files("resolve_studio_mcp").joinpath("data/cards")
    out = {}
    for f in folder.iterdir():
        if f.name.endswith(".json"):
            c = json.loads(f.read_text(encoding="utf-8"))
            out[c["id"]] = c
    return out


def exact(feature: str) -> dict[str, Any] | None:
    """A card only by its id, exact title or exact alias: safe for guide topics, where a near match is not enough."""
    found = all_cards()
    key = feature.strip().lower()
    if key in found:
        return found[key]
    hits = [card for card in found.values() if key == card["title"].lower() or key in card.get("aliases", [])]
    return hits[0] if len(hits) == 1 else None


def find(feature: str) -> dict[str, Any]:
    """A card by id, or by its title or an alias (the editor's words)."""
    found = all_cards()
    key = feature.strip().lower()
    if key in found:
        return found[key]
    hits = [c for c in found.values() if key == c["title"].lower() or key in c.get("aliases", [])]
    hits = hits or [c for c in found.values() if key in c["title"].lower() or any(key in a for a in c.get("aliases", []))]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ResolveError("AMBIGUOUS", f"'{feature}' fits {len(hits)} features: {', '.join(h['id'] for h in hits[:6])}.", "Use the feature id.")
    raise ResolveError("NOT_FOUND", f"There is no feature card for '{feature}'.", "capabilities with your own words finds the feature id.")


def search(query: str, limit: int = 12) -> list[dict[str, Any]]:
    """Cards that fit ordinary words, best first. Exact names win, then words in the title, an alias, what and when."""
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 1 and w not in STOP]
    if not words and query.strip():
        return []
    if not words:
        return [all_cards()[cid] for cid in sorted(all_cards())[:limit]]
    scored: list[tuple[int, dict[str, Any]]] = []
    for card in all_cards().values():
        title = card["title"].lower()
        aliases = " | ".join(card.get("aliases") or []).lower()
        body = f"{card.get('what', '')} {card.get('when', '')}".lower()
        score = 0
        if query.strip().lower() in (card["id"].lower(), title) or query.strip().lower() in (card.get("aliases") or []):
            score += 100
        for word in words:
            score += 12 * (word in title) + 6 * (word in aliases) + 2 * (word in body)
        if score:
            scored.append((score, card))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return [card for _, card in scored[:limit]]


def climb(card: dict[str, Any], max_rung: str = "burst_pointer", background_only: bool = True) -> dict[str, Any]:
    """The climb plan: the routes to try in order, which ones are skipped and why, and where the person is needed."""
    if max_rung not in LADDER:
        raise ResolveError(
            "BAD_ARGUMENTS",
            f"'{max_rung}' is not a rung of the ladder.",
            f"Use one of: {', '.join(LADDER)}.",
        )
    limit = LADDER.index(max_rung)
    tries, skipped = [], []
    for r in card["routes"]:
        why = ""
        if r["rung"] == "hand_off":
            continue
        if LADDER.index(r["rung"]) > limit:
            why = f"above the ceiling {max_rung}"
        elif background_only and not r.get("background", True):
            why = "not background (needs the window in front): asks the person first"
        route = {k: r[k] for k in ("rung", "call", "tools", "background", "moves_real_cursor", "needs_focus", "risk", "approval", "verify")}
        (skipped if why else tries).append({**route, **({"why": why} if why else {})})
    return {
        "feature": card["id"],
        "title": card["title"],
        "chat_ok": bool(card.get("chat_ok")),
        "tries": tries,
        "skipped": skipped,
        "hand_off": card["hand_off_text"],
        "asks_person_now": not tries,
        "may_need_person": bool(skipped) or not tries,
        "why_not_higher": card.get("why_not_higher", ""),
        "last_live": card.get("last_live"),
        "ladder": LADDER,
    }


def summary() -> dict[str, Any]:
    """How the whole set stands, for routes(): counts, not a list of 173 cards."""
    cards = all_cards()
    by_rung: dict[str, int] = {}
    by_live: dict[str, int] = {}
    for card in cards.values():
        by_rung[card["routes"][0]["rung"]] = by_rung.get(card["routes"][0]["rung"], 0) + 1
        live = card["last_live"]["result"]
        by_live[live] = by_live.get(live, 0) + 1
    return {
        "features": len(cards),
        "chat_ok": sum(bool(c.get("chat_ok")) for c in cards.values()),
        "needs_person": sum(not c.get("chat_ok") for c in cards.values()),
        "best_rung": dict(sorted(by_rung.items(), key=lambda x: LADDER.index(x[0]))),
        "live": dict(sorted(by_live.items())),
        "without_live_pass": sum(not any(r.get("success_rate") == 1.0 for r in c["routes"]) for c in cards.values()),
        "ladder": LADDER,
    }


def acceptance_gaps() -> list[dict[str, str]]:
    """Cards that still have neither a live-passed route nor a live-checked hand-off (acceptance 8)."""
    out = []
    for card in all_cards().values():
        passed = any(route.get("success_rate") == 1.0 for route in card["routes"])
        checked_hand_off = card["last_live"]["result"] in ("ui_only", "person_only")
        if not (passed or checked_hand_off):
            out.append({"id": card["id"], "title": card["title"], "last_live": card["last_live"]["result"]})
    return out
