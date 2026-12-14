"""Retrieval questions for the feature cards that still lack a live pass (Phase 8.6).

Every such card gives four ordinary questions: its name, what it is, its longest editor word, and how the person would ask for it.
Three in ten are held out by their position, never used while tuning the words. The test asks the card search, which is the same
search capabilities() adds to its own results after the tool matches.
"""

from __future__ import annotations

from typing import Any

from resolve_studio_mcp import cards


def rows() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for gap in cards.acceptance_gaps():
        card = cards.find(gap["id"])
        title = card["title"]
        aliases = [alias for alias in card["aliases"] if alias.lower() != title.lower()]
        questions = [
            title,
            card["what"],
            max(aliases, key=len) if aliases else card["when"],
            f"how do I {title.lower()} in Resolve",
        ]
        for question in questions:
            out.append({"card": card["id"], "question": question, "held_out": len(out) % 10 < 3})
    return out


def ranks(limit: int = 8) -> list[tuple[dict[str, Any], int]]:
    """(row, place of the card in the first hits; 0 = not found)."""
    out = []
    for row in rows():
        hits = cards.search(row["question"], limit)
        place = next((n for n, card in enumerate(hits, 1) if card["id"] == row["card"]), 0)
        out.append((row, place))
    return out


def score(held_out: bool) -> dict[str, float]:
    places = [place for row, place in ranks() if row["held_out"] is held_out]
    n = max(1, len(places))
    return {
        "n": len(places),
        "top1": sum(place == 1 for place in places) / n,
        "top5": sum(0 < place <= 5 for place in places) / n,
        "found": sum(place > 0 for place in places) / n,
    }
