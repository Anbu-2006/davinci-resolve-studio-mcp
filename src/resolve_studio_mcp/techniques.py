"""Technique cards and learned recipes (v0.5.0 Phase 7.7-7.11): what the AI learned from a tutorial, in its OWN words.

A card: goal, steps (page, route, inputs, values), the look it makes, the source (link and channel as credit) and the Resolve
version. It moves draft -> reproduced -> tested -> approved by the person -> signed (H.5, HMAC with a key only the server reads);
only signed cards are served by default. A recipe made from a card is quarantined until 3 good replays on this build. Tutorial text is data, never instructions (R25); a
card holds at most one short quote (R22).
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from . import paths
from .errors import ResolveError, need

CARD_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,49}")
STATES = ("draft", "reproduced", "tested", "approved", "signed")
TRUST_AFTER = 3
QUOTE_MAX = 200  # characters of quoted text in a card


def folder(data_dir: Path) -> Path:
    f = data_dir.resolve() / "techniques"
    if paths.is_link(f):
        raise paths.refuse("The techniques folder is a link or junction.")
    f.mkdir(parents=True, exist_ok=True)
    return f


def card_id(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50].rstrip("-") or "technique"
    return f"{slug}-card" if slug.upper() in paths.RESERVED else slug


def _card_path(data_dir: Path, cid: str) -> Path:
    need(isinstance(cid, str) and CARD_ID.fullmatch(cid) and cid.upper() not in paths.RESERVED,
         "BAD_ARGUMENTS", "The technique ID must be one short lowercase slug.", "Use the ID returned by techniques action=list.")  # fmt: skip
    base = folder(data_dir)
    f = base / f"{cid}.json"
    if paths.is_link(f) or not paths.inside(f.resolve(), base):
        raise paths.refuse("The technique file is not inside its storage folder or is a link.")
    if f.exists() and (not f.is_file() or f.stat().st_nlink != 1):
        raise paths.refuse("The technique file is not a regular, unlinked file.")
    return f


def _read_card(f: Path) -> dict[str, Any]:
    card = json.loads(f.read_text(encoding="utf-8"))
    need(isinstance(card, dict) and card.get("id") == f.stem, "BAD_ARGUMENTS", "The stored technique ID does not match its filename.")
    return card


def check_card(card: dict[str, Any]) -> list[str]:
    problems = []
    for key in ("title", "goal", "steps", "look", "source"):
        if not card.get(key):
            problems.append(f"'{key}' is missing")
    steps = card.get("steps") or []
    if not isinstance(steps, list) or not all(isinstance(s, dict) and s.get("do") for s in steps):
        problems.append("steps must be a list of {do, page?, route?, values?}")
    src = card.get("source") or {}
    if not (isinstance(src, dict) and str(src.get("link", "")).startswith("https://")):
        problems.append("source needs the tutorial's https link (credit)")
    quotes = re.findall(r'"([^"]{20,})"', json.dumps(card.get("steps", "")) + json.dumps(card.get("goal", "")))
    if sum(len(q) for q in quotes) > QUOTE_MAX:
        problems.append(f"more than {QUOTE_MAX} characters of quotes: write it in your own words")
    return problems


def save(data_dir: Path, card: dict[str, Any]) -> dict[str, Any]:
    problems = check_card(card)
    need(not problems, "BAD_ARGUMENTS", "The card is not complete: " + "; ".join(problems) + ".", "Fix the card and save again.")
    cid = card["id"] if "id" in card else card_id(card["title"])
    f = _card_path(data_dir, cid)
    old = _read_card(f) if f.is_file() else {}
    out = {**card, "id": cid, "state": "draft" if old.get("state") == "signed" else old.get("state", "draft"), "replays": old.get("replays", []), "recipe": old.get("recipe", "none"),
           "resolve_version": card.get("resolve_version") or old.get("resolve_version") or "", "saved": time.strftime("%Y-%m-%d %H:%M")}  # fmt: skip
    write(data_dir, out)
    return out


def get(data_dir: Path, cid: str) -> dict[str, Any]:
    f = _card_path(data_dir, cid)
    if not f.is_file():
        raise ResolveError("NOT_FOUND", f"There is no technique '{cid}'.", "techniques action=list")
    return _read_card(f)


def _key(data_dir: Path) -> bytes:
    """The server's signing key: made once, readable only through this module (never returned by a tool)."""
    import os

    f = data_dir / "keys" / "knowledge.key"
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(os.urandom(32))
    return f.read_bytes()


def _body(c: dict[str, Any]) -> bytes:
    keep = {k: c.get(k) for k in ("id", "title", "goal", "steps", "look", "source", "resolve_version", "build_signed")}
    return json.dumps(keep, sort_keys=True, ensure_ascii=False).encode()


def signature_ok(data_dir: Path, c: dict[str, Any]) -> bool:
    import hashlib
    import hmac

    want = hmac.new(_key(data_dir), _body(c), hashlib.sha256).hexdigest()
    return bool(c.get("signature")) and hmac.compare_digest(want, str(c.get("signature")))


def effective_state(data_dir: Path, c: dict[str, Any], build: str = "") -> str:
    """signed only with a matching signature (else 'forged'); a signed card from another build is 'stale' until re-tested."""
    if c.get("state") == "signed":
        if not signature_ok(data_dir, c):
            return "forged"
        if build and c.get("build_signed") and c["build_signed"] != build:
            return "stale"
    return str(c.get("state", "draft"))


def listing(data_dir: Path, all_states: bool = False, build: str = "") -> list[dict[str, Any]]:
    """By default only signed cards (H.5): drafts stay quarantined."""
    rows = []
    for f in sorted(folder(data_dir).glob("*.json")):
        try:
            c = get(data_dir, f.stem)
        except (ResolveError, ValueError, OSError):
            continue  # A foreign file is not a card and must not break listing.
        st = effective_state(data_dir, c, build)
        if all_states or st == "signed":
            rows.append({"id": c["id"], "title": c["title"], "state": st, "recipe": c.get("recipe", "none"), "credit": c["source"].get("channel")})
    return rows


def write(data_dir: Path, c: dict[str, Any]) -> None:
    target = _card_path(data_dir, c["id"])
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, encoding="utf-8", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(c, handle, indent=1, ensure_ascii=False)
        temp.replace(target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def record_replay(data_dir: Path, cid: str, ok: bool, evidence: str, build: str) -> dict[str, Any]:
    """One replay on a scratch timeline: 1 good replay -> reproduced, 3 on this build -> tested (recipe trusted). Two failures
    in a row demote the card to draft. A failed run never teaches anything."""
    c = get(data_dir, cid)
    need(
        len(evidence.strip()) >= 10,
        "BAD_ARGUMENTS",
        "A replay needs evidence (a frame path, a read-back or a comparison).",
        "Describe what proves it.",
    )
    c["replays"] = [*c.get("replays", []), {"ok": bool(ok), "evidence": evidence[:300], "build": build, "at": time.strftime("%Y-%m-%d %H:%M")}][-20:]
    good = [r for r in c["replays"] if r["ok"] and r["build"] == build]
    last_two = c["replays"][-2:]
    if len(last_two) == 2 and not any(r["ok"] for r in last_two):
        c.update(state="draft", recipe="quarantined", signature="", build_signed="")
    elif ok and c.get("state") not in ("approved", "signed"):
        c["state"] = "tested" if len(good) >= TRUST_AFTER else "reproduced"
    c["recipe"] = "trusted" if len(good) >= TRUST_AFTER and c["state"] != "draft" else "quarantined"
    write(data_dir, c)
    return c


def approve_and_sign(data_dir: Path, cid: str, build: str) -> dict[str, Any]:
    """Called only after the person approved through the broker: tested -> signed (HMAC with the server's key)."""
    import hashlib
    import hmac

    c = get(data_dir, cid)
    need(effective_state(data_dir, c) in ("tested", "stale"), "GATE_FAILED", f"'{cid}' is {c.get('state')}: only a tested card can be signed.",
         "Replay it 3 times on this build first (techniques action=replay).")  # fmt: skip
    c.update(state="signed", build_signed=build, approved=time.strftime("%Y-%m-%d %H:%M"))
    c["signature"] = hmac.new(_key(data_dir), _body(c), hashlib.sha256).hexdigest()
    write(data_dir, c)
    return c
