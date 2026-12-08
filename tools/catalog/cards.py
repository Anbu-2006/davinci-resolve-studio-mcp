"""Build data/cards/*.json (v0.5.0 Phase 8.1) from the 0.4.1 catalog, its routes and the live coverage. One card per feature.

    python tools/catalog/cards.py [--check]

The cards are the source: feature_routes.json is generated FROM them (so routes, perform and capabilities say the same), and
--check fails when they disagree (a CI test runs it).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "src" / "resolve_studio_mcp" / "data"
LADDER = ("api", "fusion_script", "fusion_button", "fusion_action", "file", "outside_tool", "inside_bridge", "midi", "uia_bg", "post_bg",
          "vision_bg", "burst_key", "burst_pointer", "hand_off")  # fmt: skip
OLD_TO_RUNG = {"api": "api", "info": "api", "fusion": "fusion_script", "file": "file", "outside": "outside_tool", "inside": "inside_bridge",
               "keys": "burst_key", "ui": "burst_pointer", "person": "hand_off"}  # fmt: skip
RUNG_DEFAULTS = {
    "api": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "undo", "approval": "none", "verify": "api_diff"},
    "fusion_script": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "undo", "approval": "none", "verify": "frame_diff"},
    "fusion_button": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "undo", "approval": "none", "verify": "api_diff"},
    "file": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "snapshot", "approval": "none", "verify": "file_diff"},
    "outside_tool": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "snapshot", "approval": "none", "verify": "file_diff"},
    "inside_bridge": {"background": True, "moves_real_cursor": False, "needs_focus": False, "risk": "snapshot", "approval": "session", "verify": "api_diff"},
    "burst_key": {"background": False, "moves_real_cursor": False, "needs_focus": True, "risk": "snapshot", "approval": "per_action", "verify": "region_diff"},
    "burst_pointer": {"background": False, "moves_real_cursor": True, "needs_focus": True, "risk": "snapshot", "approval": "per_action", "verify": "region_diff"},
    "hand_off": {"background": False, "moves_real_cursor": False, "needs_focus": False, "risk": "undo", "approval": "none", "verify": "api_diff"},
}  # fmt: skip
STATUS_RATE = {"reached_api": 1.0, "reached_fusion": 1.0, "reached_file": 1.0, "reached_outside": 1.0, "reached_keys": 0.8, "ui_only": None,
               "person_only": None, "broken": 0.0, "not_tested": None}  # fmt: skip
TOOL = re.compile(
    r"(?<![.\w])[a-z]+_[a-z_]+\b|\b(?:status|find|routes|perform|learn|guide|review|scopes|compare|course|certify|memory|jobs|files|deliver|helpers|approvals|transcribe|packages|techniques|handover)\b"
)


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def aliases(feat: dict) -> list[str]:
    words = f"{feat.get('name', '')}; {feat.get('what', '')}".lower()
    parts = [p.strip() for p in re.split(r"[;,/]| and ", words) if 2 < len(p.strip()) < 40]
    return list(dict.fromkeys(parts))[:8]


def routes_for(old: dict, cov: dict) -> list[dict]:
    rung = OLD_TO_RUNG.get(old["route"], "hand_off")
    status = (cov or {}).get("status", "not_tested")
    tools = list(dict.fromkeys(TOOL.findall(old.get("call", ""))))
    out = [{"rung": rung, "kind_041": old["route"], "call": old.get("call", "-"), "tools": tools, "preconditions": [], **RUNG_DEFAULTS.get(rung, RUNG_DEFAULTS["hand_off"]),
            "success_rate": STATUS_RATE.get(status), "example": f"{tools[0]}(...)" if tools else ""}]  # fmt: skip
    fb = old.get("fallback", "-")
    if fb and fb != "-":
        fb_tools = list(dict.fromkeys(TOOL.findall(fb)))
        fb_rung = (
            "hand_off"
            if fb.strip() == "person"
            else (
                "burst_key"
                if "keyboard" in fb
                else ("burst_pointer" if "menu" in fb or "UI Automation" in fb else ("api" if fb_tools else "hand_off"))
            )
        )
        out.append({"rung": fb_rung, "kind_041": "fallback", "call": fb, "tools": fb_tools, "preconditions": [], **RUNG_DEFAULTS[fb_rung], "success_rate": None,
                    "example": f"{fb_tools[0]}(...)" if fb_tools else ""})  # fmt: skip
    if out[-1]["rung"] != "hand_off":
        out.append(
            {
                "rung": "hand_off",
                "kind_041": "added",
                "call": "-",
                "tools": [],
                "preconditions": [],
                **RUNG_DEFAULTS["hand_off"],
                "success_rate": None,
                "example": "",
            }
        )
    return out  # the chosen order; build() records a reason where it differs from the default ladder


def build() -> dict[str, dict]:
    cat, rts, cov = load("feature_catalog.json"), load("feature_routes.json"), load("coverage.json").get("rows", {})
    by_id = {r["id"]: r for r in rts["routes"]}
    cards = {}
    for f in cat["features"]:
        old = by_id.get(f["id"], {"route": "person", "call": "-", "fallback": "-", "unknown": "no route recorded"})
        c = cov.get(f["id"]) or {}
        routes = routes_for(old, c)
        top = routes[0]["rung"]
        chat_ok = any(r["background"] and not r["needs_focus"] and r["rung"] != "hand_off" for r in routes)
        home = f"{f.get('name', f['id'])} on the {f.get('page', '')} page"
        if chat_ok:
            hand_off = (
                f"If the background route fails, this step needs you at the PC: in Resolve, {home}. Do it by hand, then tell me; I check the result."
            )
        else:
            hand_off = f"This step needs you at the PC: in Resolve, {home}. Do it by hand, then tell me; I check the result."
        cards[f["id"]] = {
            "id": f["id"], "title": f.get("name", f["id"]), "page": f.get("page", ""), "edition": "studio",
            "aliases": aliases(f), "what": f.get("what", ""), "when": f.get("when", ""),
            "routes": routes,
            "chat_ok": chat_ok,
            "chat_why": "" if chat_ok else "No background route: this step needs the person at the PC.",
            "why_not_higher": "" if top == "api" else (old.get("unknown") if old.get("unknown") not in (None, "-") else "no scripting call reaches it (R1: the API file)"),
            "unknown": old.get("unknown", "-"),
            "ladder_override": "" if [LADDER.index(r["rung"]) for r in routes] == sorted(LADDER.index(r["rung"]) for r in routes)
            else "kept the order proven live in 0.4.1 (the default ladder would try a route that failed or needs more there first)",
            "hand_off_text": hand_off,
            "last_live": {"date": c.get("date"), "build": c.get("build"), "result": c.get("status", "not_tested")},
        }  # fmt: skip
    return cards


def routes_json(cards: dict[str, dict], old: dict) -> dict:
    """feature_routes.json made FROM the cards (the old field names, so live_reach and capabilities keep working)."""
    back = {"api": "api", "fusion_script": "fusion", "fusion_button": "fusion", "fusion_action": "fusion", "file": "file", "outside_tool": "outside",
            "inside_bridge": "inside", "burst_key": "keys", "burst_pointer": "ui", "uia_bg": "ui", "post_bg": "ui", "vision_bg": "ui", "midi": "outside", "hand_off": "person"}  # fmt: skip
    rows = []
    for cid, c in cards.items():
        r = c["routes"]
        first = r[0]
        fb = next((x["call"] for x in r[1:] if x.get("kind_041") == "fallback"), "-")
        kind = first.get("kind_041") if first.get("kind_041") not in ("fallback", "added", None) else back[first["rung"]]
        rows.append({"id": cid, "route": kind, "call": first["call"], "fallback": fb, "unknown": c.get("unknown", "-")})
    return {**{k: v for k, v in old.items() if k != "routes"}, "routes": rows}


def expected_routes(cards: dict[str, dict] | None = None) -> dict:
    old = load("feature_routes.json")
    return routes_json(cards or build(), {**old, "made_by": "tools/catalog/cards.py"})


def differences() -> list[str]:
    """Every card or route file that disagrees with the catalog, in a short form for CI."""
    out: list[str] = []
    expected = build()
    folder = DATA / "cards"
    found = {p.stem for p in folder.glob("*.json")} if folder.is_dir() else set()
    for cid in sorted(set(expected) - found):
        out.append(f"missing card {cid}")
    for cid in sorted(found - set(expected)):
        out.append(f"extra card {cid}")
    for cid in sorted(found & set(expected)):
        if json.loads((folder / f"{cid}.json").read_text(encoding="utf-8")) != expected[cid]:
            out.append(f"stale card {cid}")
    routes = load("feature_routes.json")
    if routes != expected_routes(expected):
        out.append("feature_routes.json is not generated from the cards")
    return out


def write() -> None:
    cards = build()
    folder = DATA / "cards"
    folder.mkdir(parents=True, exist_ok=True)
    for cid, card in cards.items():
        (folder / f"{cid}.json").write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (DATA / "feature_routes.json").write_text(json.dumps(expected_routes(cards), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(cards)} cards and feature_routes.json written")


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        bad = differences()
        for line in bad:
            print(line)
        raise SystemExit(1 if bad else 0)
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        # A temporary folder for looking at the cards without changing the repo.
        out = Path(sys.argv[1])
        out.mkdir(parents=True, exist_ok=True)
        made = build()
        for cid, card in made.items():
            (out / f"{cid}.json").write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{len(made)} cards {out}")
    else:
        write()
