"""The critic (v0.5.0 Phase 5.9): judge an edit against a rubric written BEFORE the result exists ("output-blind").

Pure functions: the rubric from the brief, pacing numbers from cut times, scores with evidence, the three weakest moments, and the
verdict. The tool (critique_edit in toolsets/checks.py) reads the timeline and the files and calls these. A hard failure caps
the score; "done" needs every hard check passed AND the evidence pack (a checked render).
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from typing import Any

# cuts per minute that usually work, by kind of video (advice-level bands; a reference style profile wins)
BANDS: dict[str, tuple[float, float]] = {
    "shortform": (15, 45), "ad": (15, 45), "music_video": (20, 60), "talking_head": (4, 15), "tutorial": (3, 12),
    "longform": (3, 15), "cinematic": (4, 20), "motion_graphics": (8, 40), "other": (4, 40),
}  # fmt: skip
HARD_CAP = 4.0  # the highest total score while any hard check fails
HOOK_S = 3.0


def rubric(
    video_type: str, platform: str, target_seconds: float, captions: bool, lufs: float | None, reference: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The criteria, from the brief only (never from the edit). Saved with its hash and time before the critique runs."""
    band = BANDS.get(video_type, BANDS["other"])
    if reference and reference.get("cuts_per_minute"):
        cpm = float(reference["cuts_per_minute"])
        band = (round(cpm * 0.7, 1), round(cpm * 1.3, 1))
    hard = [
        {"id": "format", "rule": f"size, frame rate and rotation fit {platform or 'the footage'}; no black bars", "weight": 0},
        {"id": "length", "rule": f"length near {target_seconds:g} s (not an uncut timeline)" if target_seconds else "not an uncut timeline", "weight": 0},
        *([{"id": "captions", "rule": "captions pass the gate: no loops or repeats, readable speed, the right script", "weight": 0}] if captions else []),
        {"id": "render", "rule": "a render was checked: loudness" + (f" near {lufs:g} LUFS" if lufs is not None else "") + ", no black or frozen picture", "weight": 0},
    ]  # fmt: skip
    soft = [
        {"id": "pacing", "rule": f"{band[0]:g}-{band[1]:g} cuts per minute; no static hold over 6 s without speech", "weight": 3, "band": list(band)},
        {"id": "hook", "rule": f"something happens in the first {HOOK_S:g} s (a cut, a title or motion)", "weight": 2},
        {"id": "titles", "rule": "at least one title or caption that carries the message", "weight": 1},
        {"id": "motion", "rule": "some motion: a zoom, a move or a Fusion title", "weight": 1},
        {"id": "grade", "rule": "the picture is graded (more than the default node)", "weight": 1},
        {"id": "sound", "rule": "sound design: music or effects beyond the camera sound", "weight": 2},
    ]
    body = {"video_type": video_type, "platform": platform, "target_seconds": target_seconds, "hard": hard, "soft": soft,
            "scoring": "each soft criterion 0-10; total = weighted mean; any hard failure caps the total at 4",
            "failure_modes": ["pillarbox or letterbox", "uncut source", "looping or unreadable captions", "flat: no titles, motion, grade or sound"]}  # fmt: skip
    text = json.dumps(body, sort_keys=True)
    return {**body, "made": time.strftime("%Y-%m-%dT%H:%M:%S"), "sha256": hashlib.sha256(text.encode()).hexdigest()}


def pacing(
    cuts: list[float], seconds: float, words: list[tuple[float, float]] | None = None, beats: list[float] | None = None, fps: float = 30
) -> dict[str, Any]:
    """Cut numbers from the cut times (seconds from the start)."""
    edges = [0.0, *sorted(c for c in cuts if 0 < c < seconds), seconds]
    shots = [b - a for a, b in zip(edges, edges[1:]) if b > a]
    out: dict[str, Any] = {"cuts": len(edges) - 2, "cuts_per_minute": round((len(edges) - 2) / max(seconds / 60, 1e-6), 1),
                           "shot_median_s": round(statistics.median(shots), 2) if shots else 0.0,
                           "shot_p10_s": round(sorted(shots)[int(0.1 * (len(shots) - 1))], 2) if shots else 0.0,
                           "shot_p90_s": round(sorted(shots)[int(0.9 * (len(shots) - 1))], 2) if shots else 0.0,
                           "longest_s": round(max(shots), 2) if shots else 0.0,
                           "longest_at_s": round(edges[shots.index(max(shots))], 2) if shots else 0.0}  # fmt: skip
    inner = edges[1:-1]
    if beats and inner:
        out["cuts_on_beat"] = round(sum(1 for c in inner if min(abs(c - b) for b in beats) <= 2 / fps) / len(inner), 2)
    if words and inner:
        out["cuts_mid_word"] = round(sum(1 for c in inner if any(a + 0.02 < c < b - 0.02 for a, b in words)) / len(inner), 2)
    return out


def tc(seconds: float, fps: float) -> str:
    base = round(fps) or 25
    f = int(round(seconds * fps))
    return f"{f // (base * 3600):02d}:{f // (base * 60) % 60:02d}:{f // base % 60:02d}:{f % base:02d}"


def score(rub: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    """facts: format_problems, length_problems, caption_gate, render (rows or None), pace, titles, motion, grade, sound, first_event_s."""
    rows: list[dict[str, Any]] = []
    fps = float(facts.get("fps") or 30)
    for h in rub["hard"]:
        if h["id"] == "format":
            bad = facts["format_problems"]
            rows.append({"id": "format", "hard": True, "pass": not bad, "evidence": [f"{p['check']}: {p['problem']}" for p in bad][:4]})
        elif h["id"] == "length":
            bad = facts["length_problems"]
            rows.append({"id": "length", "hard": True, "pass": not bad, "evidence": [p["problem"] for p in bad] or [f"{facts['seconds']:.1f} s"]})
        elif h["id"] == "captions":
            gate = facts.get("caption_gate")
            ok = bool(gate and gate.get("passed"))
            ev = (
                ["no captions to check"]
                if not gate
                else [f"{gate.get('bad', 0)} bad of {gate.get('lines', 0)} lines", *[str(x)[:120] for x in gate.get("bad_lines", [])[:2]]]
            )
            rows.append({"id": "captions", "hard": True, "pass": ok, "evidence": ev})
        elif h["id"] == "render":
            r = facts.get("render")
            rows.append({"id": "render", "hard": True, "pass": None if r is None else all(x["ok"] for x in r),
                         "evidence": ["no render checked yet: render a proxy and pass rendered_file"] if r is None else [f"{x['check']}: {x.get('found', x.get('value', ''))}" for x in r if not x["ok"]][:4] or ["all render checks pass"]})  # fmt: skip
    pace = facts["pace"]
    for s in rub["soft"]:
        if s["id"] == "pacing":
            lo, hi = s["band"]
            cpm = pace["cuts_per_minute"]
            pts = 10.0 if lo <= cpm <= hi else max(0.0, 10 - 10 * min(abs(cpm - lo), abs(cpm - hi)) / max(lo, 1))
            if pace["longest_s"] > 6:
                pts = min(pts, 4.0)
            ev = [f"{cpm} cuts/min (band {lo:g}-{hi:g})", f"longest shot {pace['longest_s']} s at {tc(pace['longest_at_s'], fps)}"]
        elif s["id"] == "hook":
            first = facts.get("first_event_s")
            pts = 10.0 if first is not None and first <= HOOK_S else 0.0
            ev = [f"first cut/title/motion at {first:.1f} s" if first is not None else "nothing happens: one uncut shot"]
        else:
            n = int(facts.get(s["id"]) or 0)
            pts = 10.0 if n else 0.0
            ev = [f"{n} found" if n else f"no {s['id']}"]
        rows.append({"id": s["id"], "hard": False, "weight": s["weight"], "points": round(pts, 1), "evidence": ev})
    soft = [r for r in rows if not r["hard"]]
    total = sum(r["points"] * r["weight"] for r in soft) / max(1, sum(r["weight"] for r in soft))
    hard_fail = [r["id"] for r in rows if r["hard"] and r["pass"] is False]
    if hard_fail:
        total = min(total, HARD_CAP)
    return {"criteria": rows, "total": round(total, 1), "hard_failed": hard_fail}


def weakest(facts: dict[str, Any], scored: dict[str, Any], fps: float) -> list[dict[str, Any]]:
    """The three weakest moments, each with a timecode and why."""
    out: list[dict[str, Any]] = []
    pace = facts["pace"]
    if pace["longest_s"] > 6:
        out.append({"at": tc(pace["longest_at_s"], fps), "why": f"a {pace['longest_s']} s shot with no cut (static hold)"})
    first = facts.get("first_event_s")
    if first is None or first > HOOK_S:
        out.append({"at": tc(0, fps), "why": "the opening: nothing happens in the first 3 s (no hook)"})
    gate = facts.get("caption_gate") or {}
    for line in (gate.get("bad_lines") or [])[:1]:
        at = line.get("start", 0.0) if isinstance(line, dict) else 0.0
        why = line.get("why") if isinstance(line, dict) else line
        out.append({"at": tc(float(at), fps), "why": "caption: " + ("; ".join(why) if isinstance(why, list) else str(why or "fails the gate"))})
    for p in facts["format_problems"][:1]:
        out.append({"at": tc(0, fps), "why": f"{p['check']}: {p['problem']}"})
    return out[:3]


def verdict(scored: dict[str, Any]) -> dict[str, Any]:
    rows = {r["id"]: r for r in scored["criteria"]}
    if scored["hard_failed"]:
        return {"done": False, "why": f"hard checks failed: {', '.join(scored['hard_failed'])}"}
    if rows.get("render", {}).get("pass") is None:
        return {"done": False, "why": "no evidence pack yet: render a proxy and critique it with rendered_file"}
    weak = [r["id"] for r in scored["criteria"] if not r["hard"] and r["points"] < 5]
    return {"done": not weak, "why": "every hard check passes" + (f"; weak: {', '.join(weak)}" if weak else "")}
