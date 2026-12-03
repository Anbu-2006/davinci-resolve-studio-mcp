"""C14: docs/COVERAGE.md. Only ids, counts and states: no text of Blackmagic."""

from __future__ import annotations

from collections import Counter
from typing import Any

# Sources of the plan that are not read yet. The report says so, so that the numbers are not read as complete.
NOT_READ_YET = {
    "menu_item": "menus of every page (Windows UI Automation)",
    "fusion_action": "Fusion actions (comp:DoAction)",
    "feature": "named features of the reference manual",
    "ai_feature": "AI features of the reference manual",
}


def problems(entries: list[dict[str, Any]]) -> list[str]:
    """What must never be in the catalog."""
    out = []
    for e in entries:
        if not e["routes"] and not e["no_route_reason"]:
            out.append(f"{e['id']}: no route and no reason")
        if not e["routes"] and not e["workaround"]:
            out.append(f"{e['id']}: no route and no workaround")
        if e["routes"] and e["no_route_reason"]:
            out.append(f"{e['id']}: a route and a reason against it")
        if "needs research" in str(e).lower():
            out.append(f"{e['id']}: needs research")
        if not e["provenance"].get("source"):
            out.append(f"{e['id']}: no source")
        if e["status"].get("live_result") == "verified" and not e["status"].get("tested_on"):
            out.append(f"{e['id']}: says verified without a record")
        for r in e["routes"]:
            if not {"tier", "via", "executor", "call_template", "risk", "verifier"} <= set(r):
                out.append(f"{e['id']}: a route without its parts")
    return out


def best(e: dict[str, Any]) -> str:
    return min(e["routes"], key=lambda r: r["tier"])["via"] if e["routes"] else "none"


def markdown(entries: list[dict[str, Any]], facts: dict[str, str]) -> str:
    kinds = sorted({e["kind"] for e in entries})
    lines = [
        "# Coverage",
        "",
        f"Made by `python tools/catalog/build.py --live`. Resolve {facts.get('version', '?')}, API file {facts.get('pyi_sha256', '')[:12]}.",
        "",
        "All numbers are counted by the script. The catalog itself stays on the user's computer.",
        "",
        "| Kind | Entries | With a route | Without | Tried live |",
        "|---|---|---|---|---|",
    ]
    for k in kinds:
        own = [e for e in entries if e["kind"] == k]
        routed = sum(bool(e["routes"]) for e in own)
        tried = sum(e["status"].get("live_result", "untested") != "untested" for e in own)
        lines.append(f"| {k} | {len(own)} | {routed} | {len(own) - routed} | {tried} |")
    total, routed = len(entries), sum(bool(e["routes"]) for e in entries)
    lines.append(f"| **All** | **{total}** | **{routed}** | **{total - routed}** | **{sum(e['status'].get('live_result', 'untested') != 'untested' for e in entries)}** |")
    lines += ["", "A route means: there is a way to ask for it. It does not mean that it was tried.", "", "## Best route", "", "| Route | Entries |", "|---|---|"]
    lines += [f"| {via} | {n} |" for via, n in sorted(Counter(best(e) for e in entries).items(), key=lambda x: -x[1])]
    missing = {k: v for k, v in NOT_READ_YET.items() if k not in kinds}
    lines += ["", "## Sources not read yet", ""]
    lines += [f"- {k}: {v}" for k, v in missing.items()] or ["none"]
    lines += ["", "## Entries without a route", "", "| Entry | Why | Instead |", "|---|---|---|"]
    without = [e for e in entries if not e["routes"]]
    lines += [f"| {e['id']} | {e['no_route_reason']} | {e['workaround']} |" for e in without if "/p" not in e["id"] and e["kind"] != "menu_item"]
    items = [e for e in without if e["kind"] == "menu_item"]
    if items:
        lines += ["", "### Menu items without a route", ""]
        lines += [f"- {n} items: {why}" for why, n in Counter(e["no_route_reason"] for e in items).items()]
        lines += ["Instead: ask the user to choose it in the menu. The names are in the local catalog."]
    pages = [e for e in without if "/p" in e["id"]]
    if pages:
        lines += ["", "### Headings of the manual without a route", "", f"{len(pages)} headings. They were matched by chapter, by hand, not one by one, so they do not count as a route. Headings that are the exact name of a tool or effect have one."]
        area = Counter(e["provenance"].get("can", "") for e in pages)
        names = {"yes": "a tool covers the chapter", "partly": "a tool covers a part of the chapter", "no": "not by script", "info": "explanation only, nothing to run", "": "not matched"}
        lines += ["", "| Chapter | Headings |", "|---|---|", *[f"| {v} | {area[k]} |" for k, v in names.items() if area[k]], ""]
        lines += ["Instead: do it by hand, on the named page of the manual (p0053/2 is the second heading on page 53).", ""]
        lines += [", ".join(e["id"].split("/", 1)[1] for e in pages)]
    return "\n".join(lines) + "\n"
