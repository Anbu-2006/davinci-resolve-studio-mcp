"""The planner (v0.5.0 Phase 6): a plan at any depth, the per-beat template, feature budgets counted on the timeline, pacing
bands, and the quality gate with its evidence pack. Pure functions; the tools (plan_edit, quality_gate) read files and Resolve.

A beat is the unit of the story. Every beat must state (6.3): shots and durations, the cut type, on-screen text, motion, sound
effects, the music action, the grade and the caption state. "none" is allowed only with a reason ("none: the words carry it").
When a cut gives up one of Murch's six criteria (emotion > story > rhythm > eye-trace > 2D plane > 3D space) the beat says which
and why.
"""

from __future__ import annotations

import json
import statistics
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

DEPTHS = ("quick", "standard", "pro", "agency")
CUTS = ("hard", "J", "L", "match", "jump_punch_in")
SFX = ("whoosh", "hit", "riser", "ambience")
MUSIC = ("duck", "swell", "hit")
MURCH = ("emotion", "story", "rhythm", "eye_trace", "2d_plane", "3d_space")
POSITIONS = {"top": 0.17, "upper_third": 0.3, "center": 0.5, "lower_third": 0.62, "bottom": 0.8}  # height of the text's middle, 0 = top
FIELDS = ("shots", "cut", "text", "motion", "sfx", "music", "grade", "captions")


def data(name: str) -> dict[str, Any]:
    return yaml.safe_load(resources.files("resolve_studio_mcp").joinpath(f"data/{name}").read_text(encoding="utf-8"))


def safe_area(platform: str = "vertical") -> dict[str, Any]:
    specs = data("platform_specs.yaml")
    return specs["safe_areas"].get(platform) or specs["safe_areas"]["vertical"]


def none_reason(value: Any) -> tuple[bool, str]:
    """('none', reason) for 'none: why'; (False, '') for a real value."""
    if isinstance(value, str) and value.strip().lower().startswith("none"):
        return True, value.split(":", 1)[1].strip() if ":" in value else ""
    if isinstance(value, dict) and str(value.get("kind", "")).lower() == "none":
        return True, str(value.get("why") or "")
    return False, ""


def check_beats(beats: list[dict[str, Any]], vertical: bool = True, platform: str = "vertical") -> list[dict[str, str]]:
    """The per-beat template (6.3). Each problem names the beat and the field."""
    out: list[dict[str, str]] = []
    area = safe_area(platform)

    def bad(i: int, b: dict[str, Any], field: str, message: str, fix: str) -> None:
        out.append({"where": f"beats[{i}] ({b.get('id', '?')}).{field}", "message": message, "fix": fix})

    if not beats:
        return [
            {
                "where": "beats",
                "message": "The plan has no beats.",
                "fix": "Give every story beat: shots, cut, text, motion, sfx, music, grade, captions.",
            }
        ]
    for i, b in enumerate(beats):
        for field in FIELDS:
            if field not in b or b[field] in (None, "", []):
                bad(
                    i,
                    b,
                    field,
                    f"'{field}' is missing.",
                    "State it, or write 'none: <reason>'." if field != "shots" else "List the shots with their durations.",
                )
                continue
            is_none, why = none_reason(b[field])
            if is_none and field in ("shots", "cut", "grade"):
                bad(i, b, field, f"'{field}' cannot be none.", "Every beat has shots, a cut type and a grade (match or a look).")
            elif is_none and len(why) < 3:
                bad(i, b, field, f"'{field}' is none without a reason.", "Write 'none: <why this beat needs none>'.")
        shots = b.get("shots") or []
        if isinstance(shots, list):
            for s in shots:
                if not isinstance(s, dict) or not s.get("clip") or not isinstance(s.get("dur_s"), (int, float)) or s["dur_s"] <= 0:
                    bad(i, b, "shots", f"A shot needs clip and dur_s (seconds > 0): {str(s)[:60]}", "e.g. {clip: c3, dur_s: 1.8}")
        if b.get("cut") and not none_reason(b["cut"])[0] and b["cut"] not in CUTS:
            bad(i, b, "cut", f"Unknown cut type '{b['cut']}'.", f"One of {', '.join(CUTS)}.")
        if b.get("sfx") and not none_reason(b["sfx"])[0] and b["sfx"] not in SFX:
            bad(i, b, "sfx", f"Unknown sound effect '{b['sfx']}'.", f"One of {', '.join(SFX)}, or none with a reason.")
        if b.get("music") and not none_reason(b["music"])[0] and b["music"] not in MUSIC:
            bad(i, b, "music", f"Unknown music action '{b['music']}'.", f"One of {', '.join(MUSIC)}, or none with a reason.")
        g = b.get("grade")
        if g and not none_reason(g)[0] and not (g == "match" or str(g).startswith("look")):
            bad(i, b, "grade", f"Grade '{g}' is neither match nor a look.", "match, or look:<name>.")
        cap = b.get("captions")
        if cap and not none_reason(cap)[0] and cap not in ("on", "off") and not str(cap).startswith("off:"):
            bad(i, b, "captions", f"Caption state '{cap}' unknown.", "on, or 'off: <reason>'.")
        if cap == "off":
            bad(i, b, "captions", "Captions off without a reason.", "Write 'off: <reason>'.")
        text = b.get("text")
        if isinstance(text, dict) and not none_reason(text)[0]:
            if not text.get("copy") or not text.get("style") or not text.get("position"):
                bad(i, b, "text", "On-screen text needs copy, style and position.", "e.g. {copy: 'Day 1', style: bold_white, position: upper_third}")
            elif vertical:
                y = (
                    POSITIONS.get(text["position"])
                    if isinstance(text["position"], str)
                    else (text["position"][1] if isinstance(text["position"], list) and len(text["position"]) == 2 else None)
                )
                if y is None:
                    bad(
                        i,
                        b,
                        "text",
                        f"Unknown position '{text['position']}'.",
                        f"One of {', '.join(POSITIONS)}, or [x, y] from the top-left (0 to 1).",
                    )
                elif not area["top"] / 1920 <= y <= 1 - area["bottom"] / 1920:
                    bad(i, b, "text", f"The text at {text['position']} is outside the safe area (top {area['top']} px, bottom {area['bottom']} px).",
                        "Use upper_third, center or lower_third.")  # fmt: skip
        elif text and not none_reason(text)[0] and not isinstance(text, dict):
            bad(
                i,
                b,
                "text",
                "On-screen text must be {copy, style, position} or 'none: <reason>'.",
                "e.g. {copy: 'Day 1', style: bold_white, position: upper_third}",
            )
        m = b.get("murch")
        if m is not None and (not isinstance(m, dict) or m.get("gave_up") not in MURCH or len(str(m.get("why") or "")) < 3):
            bad(i, b, "murch", "A cut that gives up a Murch criterion names it and why.", f"{{gave_up: one of {', '.join(MURCH)}, why: '...'}}")
    return out


# ------------------------------------------------------------------------------------------------ budgets (6.4)
def budget(depth: str) -> dict[str, Any]:
    b = data("playbooks/budgets.yaml")
    need: dict[str, Any] = {}
    chain, d = [], depth
    while d:
        chain.append(d)
        d = b["depths"][d].get("extends", "")
    for d in reversed(chain):
        need.update({k: v for k, v in b["depths"][d].items() if k != "extends"})
    return need


def budget_rows(depth: str, have: dict[str, Any], reasons: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """need vs have, counted on the timeline. A feature the API cannot count (have None) or a shortfall passes only with a reason."""
    reasons = reasons or {}
    rows = []
    for feature, need in budget(depth).items():
        got = have.get(feature)
        why = (reasons.get(feature) or "").strip()
        ok = got is not None and got >= need
        rows.append({"feature": feature, "need": need, "have": got, "ok": ok or len(why) >= 10,
                     "counted": "on the timeline" if got is not None else "not countable by the API: needs a written reason",
                     **({"reason": why} if why and not ok else {})})  # fmt: skip
    return rows


# ------------------------------------------------------------------------------------------------ pacing (6.5)
def pacing_gate(pace: dict[str, Any], video_type: str, style: dict[str, Any] | None, held_shots_moving: bool) -> dict[str, Any]:
    play = data("playbooks/pacing.yaml")
    g = play["genres"].get(video_type) or play["genres"]["other"]
    if style and style.get("cuts_per_minute"):
        cpm = float(style["cuts_per_minute"])
        band, source = [round(cpm * 0.85, 1), round(cpm * 1.15, 1)], "the reference style profile (+-15%)"
    else:
        band, source = list(g["cuts_per_minute"]), f"the {video_type} playbook ({play['status']})"
    rate_ok = band[0] <= pace["cuts_per_minute"] <= band[1]
    hold_ok = pace["longest_s"] <= g["max_static_hold_s"] or held_shots_moving
    return {"pass": rate_ok and hold_ok, "band": band, "band_from": source, "cuts_per_minute": pace["cuts_per_minute"],
            "per_10s": pace.get("per_10s", []), "longest_hold_s": pace["longest_s"], "hold_limit_s": g["max_static_hold_s"],
            "hold_carries_motion": held_shots_moving,
            "why": "" if rate_ok and hold_ok else "; ".join(x for x in [
                "" if rate_ok else f"{pace['cuts_per_minute']} cuts/min is outside {band[0]:g}-{band[1]:g}",
                "" if hold_ok else f"a {pace['longest_s']} s static hold (limit {g['max_static_hold_s']} s) without a push-in or punch-in"] if x)}  # fmt: skip


def per_10s(cuts: list[float], seconds: float) -> list[int]:
    """Cuts in each 10-second window."""
    return [sum(1 for c in cuts if w <= c < w + 10) for w in range(0, max(10, int(seconds + 9.999)), 10)]


# ------------------------------------------------------------------------------------------------ the plan (6.1)
FEATURE_LINES: dict[str, dict[str, str]] = {
    "cuts": {"route": "edit_file", "background": "yes", "check": "edit_file verify, then critique_edit pacing"},
    "captions": {"route": "analyze_timeline", "background": "yes", "check": "check_guards captions (the caption gate)"},
    "hook_title": {"route": "edit_file", "background": "yes", "check": "safe_zone and export_frame at the hook"},
    "punch_in": {"route": "edit_file", "background": "yes", "check": "preview_animation on the clip"},
    "transition": {"route": "edit_file", "background": "yes", "check": "cut_review at the cut"},
    "music": {"route": "edit_file", "background": "yes", "check": "audio_view; the licence rule (R27)"},
    "ducking": {"route": "audio_premix", "background": "yes", "check": "audio_view under the voice"},
    "sfx": {"route": "edit_audio", "background": "yes", "check": "audio_view at each transition"},
    "grade": {"route": "apply_grade", "background": "yes", "check": "scopes and compare"},
    "loudness": {"route": "master_audio", "background": "yes", "check": "review action=checks on a render (-14 LUFS, -1 dBTP)"},
    "end_card": {"route": "place_title", "background": "yes", "check": "safe_zone and export_frame at the end"},
    "speed_ramp": {"route": "a hand step in Resolve (the API has no retime curves)", "background": "no", "check": "the person, then watch"},
    "tracked_callout": {"route": "planar_track", "background": "yes", "check": "preview_animation"},
    "kinetic_type": {"route": "run_recipe", "background": "yes", "check": "audit_motion"},
    "fusion_graphics": {"route": "run_recipe", "background": "yes", "check": "audit_motion and preview_animation"},
    "particles_3d": {"route": "run_recipe", "background": "yes", "check": "preview_animation"},
    "windows_qualifiers": {"route": "apply_grade", "background": "partly (a window shape may be a hand step)", "check": "scopes and compare"},
    "ambience": {"route": "edit_audio", "background": "yes", "check": "audio_view"},
    "versions": {"route": "timeline_versions", "background": "yes", "check": "list_timelines"},
}
DEPTH_FEATURES = {
    "quick": ["cuts", "captions", "hook_title", "music", "loudness"],
    "standard": ["cuts", "captions", "hook_title", "punch_in", "transition", "music", "ducking", "sfx", "grade", "end_card", "loudness"],
    "pro": ["cuts", "captions", "hook_title", "punch_in", "transition", "music", "ducking", "sfx", "grade", "end_card", "loudness",
            "speed_ramp", "tracked_callout", "ambience", "fusion_graphics"],
    "agency": ["cuts", "captions", "hook_title", "punch_in", "transition", "music", "ducking", "sfx", "grade", "end_card", "loudness",
               "speed_ramp", "tracked_callout", "ambience", "fusion_graphics", "kinetic_type", "particles_3d", "windows_qualifiers", "versions"],
}  # fmt: skip
BEATS_BY_DEPTH = {"quick": 3, "standard": 4, "pro": 5, "agency": 6}


def usable(shot: dict[str, Any]) -> bool:
    return not ({"black", "frozen"} & set(shot["flags"])) and shot["duration"] >= 0.6


def make_plan(brief: dict[str, Any], report: dict[str, Any], depth: str, platform: str, target: float, name: str,
              style: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """A plan from the footage report: beats (with the full template), an edit file (spec v1) and the plan lines. Deterministic."""
    files = report["files"]
    videos = [f for f in files if f["facts"].get("video")]
    if not videos:
        raise ValueError("The footage report has no video file.")
    speech = next((f for f in files if f.get("transcribed")), None)
    music = next((f for f in files if not f["facts"].get("video") and "music" in f["clip_id"].lower()), None)
    pool = [(f, s) for f in videos for s in f["shots"] if usable(s)] or [(f, s) for f in videos for s in f["shots"]]
    vertical = platform in ("reels", "shorts", "tiktok") or bool(brief.get("vertical"))
    w, h = (1080, 1920) if vertical else (1920, 1080)
    fps = round(float(videos[0]["facts"].get("fps") or 30), 3)
    cpm = float((style or {}).get("cuts_per_minute") or {"quick": 20, "standard": 26, "pro": 30, "agency": 34}[depth])
    per_shot = max(0.8, min(4.0, 60 / cpm))
    available = sum(min(per_shot, s["duration"] * 0.9) for _, s in pool)
    length = min(target, available) if target else min(30.0, available)
    picks, total = [], 0.0
    i = 0
    while total < length - 0.05 and pool:
        f, s = pool[i % len(pool)]
        d = round(min(per_shot, s["duration"] * 0.9, length - total), 2)
        if d >= 0.5:
            picks.append((f, s, d, i // len(pool)))
            total += d
        i += 1
        if i > 4 * len(pool) + 50:
            break
    n_beats = min(BEATS_BY_DEPTH[depth], len(picks))
    size = max(1, len(picks) // n_beats)
    groups = [picks[k * size : (k + 1) * size] for k in range(n_beats - 1)] + [picks[(n_beats - 1) * size :]]
    feats = DEPTH_FEATURES[depth]
    media: dict[str, Any] = {}
    clips, beats, titles, markers = [], [], [], []
    goal = str(brief.get("goal") or name)
    hook_copy = (brief.get("hook") or goal.split(".")[0])[:40]
    cid = 0
    at = 0.0
    for bi, group in enumerate(groups):
        role = "hook" if bi == 0 else ("end" if bi == len(groups) - 1 and depth != "quick" else f"body {bi}")
        shots = []
        for f, s, d, _round in group:
            key = f["clip_id"]
            media.setdefault(key, {"path": f["file"], "fps": f["facts"].get("fps")})
            cid += 1
            mid = (s["start_s"] + s["end_s"]) / 2
            a = round(max(s["start_s"], mid - d / 2), 3)
            clip = {
                "id": f"c{cid}",
                "media": key,
                "src": f"{a}s-{round(a + d, 3)}s",
                **({"track": "main", "at": 0} if cid == 1 else {"after": f"c{cid - 1}"}),
            }
            if "punch_in" in feats and cid % 3 == 2:
                clip["zoom"] = {"keys": [[0, 1.0], [f"{max(1, int(d * fps) - 1)}f", 1.12]]}
            if "transition" in feats and cid > 1 and cid % 4 == 1:
                clip["transition_in"] = {"kind": "dissolve", "frames": 6}
            clips.append(clip)
            shots.append({"clip": clip["id"], "dur_s": d})
        cut = "hard" if bi == 0 or "punch_in" not in feats else ("jump_punch_in" if bi % 2 else "hard")
        has_words = bool(speech)
        beat = {
            "id": f"b{bi + 1}", "role": role, "at_s": round(at, 2), "shots": shots, "cut": cut,
            "text": ({"copy": hook_copy, "style": "bold_white", "position": "upper_third"} if bi == 0 and "hook_title" in feats
                     else {"copy": brief.get("end_card", "Follow for more")[:40], "style": "bold_white", "position": "center"} if role == "end"
                     else "none: the pictures and captions carry this beat"),
            "motion": "recipe:n (punch-in)" if "punch_in" in feats and any(c.get("zoom") for c in clips[-len(shots):]) else
                      ("recipe:k (kinetic type)" if "kinetic_type" in feats and bi == 0 else "none: clean cuts at this depth"),
            "sfx": ("whoosh" if bi > 0 else "riser") if "sfx" in feats else "none: quick depth keeps clean cuts",
            "music": ("duck" if has_words else "swell") if music else "none: no licensed music in the footage",
            "grade": "look:clean_warm" if "grade" in feats and bi == 0 else "match",
            "captions": "on" if has_words else "off: no speech in this footage",
        }  # fmt: skip
        if cut == "jump_punch_in":
            beat["murch"] = {"gave_up": "3d_space", "why": "a jump cut with a punch-in keeps the rhythm; the space jumps on purpose"}
        beats.append(beat)
        at += sum(x["dur_s"] for x in shots)
    if "hook_title" in feats:
        titles.append({"id": "hook", "text": hook_copy, "template": "title_card", "track": "graphics", "at": 0, "dur": "2s"})
    if "end_card" in feats:
        titles.append({"id": "end", "text": beats[-1]["text"]["copy"] if isinstance(beats[-1]["text"], dict) else "The end",
                       "template": "title_card", "track": "graphics", "at": f"{max(0.0, round(at - 2, 2))}s", "dur": "2s"})  # fmt: skip
    for b in beats:
        markers.append({"at": b["shots"][0]["clip"], "name": f"{b['id']} {b['role']}"})
    spec: dict[str, Any] = {
        "version": 1, "goal": goal[:200], "video_type": brief.get("video_type", "shortform" if vertical else "other"),
        "timeline": {"name": f"RSMCP {name}", "width": w, "height": h, "fps": fps, **({"safe": platform} if vertical and platform else {})},
        "media": media, "tracks": {"video": ["main", "graphics"], "audio": ["voice", "music"]},
        "clips": clips, "titles": titles, "markers": markers, "beats": beats,
        "audio": {"master": {"lufs": -14, "true_peak": -1}},
        "deliver": [{"name": f"RSMCP_{name}"[:60], "preset": "reels_h264" if vertical else "youtube_h264"}],
    }  # fmt: skip
    if music:
        spec["media"]["music"] = {"path": music["file"]}
        spec["clips"].append(
            {"id": "bed", "media": "music", "src": f"0s-{round(min(at, music['facts']['duration']), 3)}s", "track": "music", "at": 0}
        )
        if speech and "ducking" in feats:
            spec["audio"]["music"] = {"media": "music", "duck_under": "voice"}
    if "grade" in feats:
        spec["grade"] = {"look": "clean_warm"}
    if speech and "captions" in feats:
        spec["captions"] = {"from": "transcript", "safe": platform or "vertical"}
    lines = [{"feature": f, **FEATURE_LINES[f]} for f in feats]
    return {"spec": spec, "beats": beats, "lines": lines, "seconds": round(at, 2), "risks": risks(depth, music, speech, length, target)}


def risks(depth: str, music: Any, speech: Any, length: float, target: float) -> list[str]:
    out = []
    if target and length < target - 0.5:
        out.append(f"The usable footage gives {length:.1f} s, less than the {target:g} s asked: the plan is shorter.")
    if music:
        out.append("Confirm the music's licence (R27): an unlicensed song means a private render plus a version without it.")
    if not speech:
        out.append("No transcript: captions are off. Run transcribe first if the footage has speech.")
    if depth in ("pro", "agency"):
        out.append("Speed ramps are a hand step in Resolve (the API has no retime curves).")
    return out


def plan_md(name: str, depth: str, platform: str, plan: dict[str, Any], brief: dict[str, Any]) -> str:
    rows = ["# Edit plan: " + name, "", f"Depth **{depth}**, platform {platform or 'none'}, about {plan['seconds']} s. Goal: {brief.get('goal', '')}", "",
            "## Story beats", "", "| beat | at | shots | cut | text | motion | sfx | music | grade | captions |", "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for b in plan["beats"]:
        text = b["text"]["copy"] if isinstance(b["text"], dict) else b["text"]
        shots = ", ".join(f"{s['clip']} {s['dur_s']}s" for s in b["shots"])
        rows.append(
            f"| {b['id']} {b['role']} | {b['at_s']}s | {shots} | {b['cut']} | {text} | {b['motion']} | {b['sfx']} | {b['music']} | {b['grade']} | {b['captions']} |"
        )
    rows += [
        "",
        "## Every effect and why",
        "",
        "| feature | why it serves the story | route | background | how it is checked |",
        "|---|---|---|---|---|",
    ]
    why = {"cuts": "keeps only the moments that move the story", "captions": "most people watch without sound", "hook_title": "says in 2 s why to stay",
           "punch_in": "keeps a long shot alive and stresses a word", "transition": "marks a change of place or time", "music": "sets the mood and the pace",
           "ducking": "the voice stays clear over the music", "sfx": "gives the cuts a physical feel", "grade": "one look across all shots",
           "loudness": "plays at the platform's level", "end_card": "tells the viewer what to do next", "speed_ramp": "energy at the turn of the story",
           "tracked_callout": "points at the thing that matters", "ambience": "fills the silence with the place", "fusion_graphics": "explains what pictures cannot",
           "kinetic_type": "the key line becomes the picture", "particles_3d": "a signature moment", "windows_qualifiers": "draws the eye to the subject",
           "versions": "one cut per platform"}  # fmt: skip
    for ln in plan["lines"]:
        rows.append(f"| {ln['feature']} | {why.get(ln['feature'], '')} | {ln['route']} | {ln['background']} | {ln['check']} |")
    rows += ["", "## Style guide", "", "- Text: bold white, upper third or center, inside the safe area.", "- Grade: clean, warm look; match every shot to the hook.",
             "- Sound: -14 LUFS integrated, -1 dBTP; music ducked under speech.", "", "## Risks", "", *[f"- {r}" for r in plan["risks"] or ["none known"]], ""]  # fmt: skip
    return "\n".join(rows)


def storyboard(plan: dict[str, Any], report: dict[str, Any], out: Path, cache: Path) -> Path | None:
    """One cached frame per beat, the planned text drawn on it (6.2)."""
    from PIL import Image, ImageDraw

    from .footage import cached_keyframe

    keys = {}
    for f in report["files"]:
        for s in f["shots"]:
            if s["keyframes"]:
                frame = cached_keyframe(cache, s["keyframes"][0])
                if frame is not None:
                    keys.setdefault(f["clip_id"], []).append((s["start_s"], s["end_s"], frame))
    src = {c["id"]: c for c in plan["spec"]["clips"]}
    cells = []
    for b in plan["beats"]:
        c = src[b["shots"][0]["clip"]]
        a = float(c["src"].split("s-")[0])
        frame = next((k for s, e, k in keys.get(c["media"], []) if s <= a < e), None) or next((k for _, _, k in keys.get(c["media"], [])), None)
        cells.append((b, frame))
    if not any(frame is not None for _, frame in cells):
        return None
    cw, ch, cols = 320, 220, min(3, len(cells))
    rows = (len(cells) + cols - 1) // cols
    img = Image.new("RGB", (cw * cols, ch * rows), (20, 20, 20))
    d = ImageDraw.Draw(img)
    for n, (b, frame) in enumerate(cells):
        x, y = (n % cols) * cw, (n // cols) * ch
        safe_frame = cached_keyframe(cache, str(frame)) if frame is not None else None
        if safe_frame is not None:
            with Image.open(safe_frame, formats=("JPEG",)) as k:
                k = k.convert("RGB")
                k.thumbnail((cw - 8, ch - 40))
                img.paste(k, (x + 4, y + 4))
        text = b["text"]["copy"] if isinstance(b["text"], dict) else ""
        if text:
            d.rectangle((x + 10, y + 60, x + cw - 10, y + 84), fill=(0, 0, 0))
            d.text((x + 14, y + 64), text[:38], fill=(255, 255, 255))
        d.text((x + 6, y + ch - 32), f"{b['id']} {b['role']} {b['at_s']}s  {b['cut']}", fill=(255, 200, 80))
        d.text((x + 6, y + ch - 18), f"{b['motion'][:24]} | {b['sfx'][:12]}", fill=(200, 200, 200))
    img.save(out, "JPEG", quality=85)
    return out


def summary(plan: dict[str, Any], depth: str) -> dict[str, Any]:
    return {"depth": depth, "seconds": plan["seconds"], "beats": len(plan["beats"]), "clips": len(plan["spec"]["clips"]),
            "features": [ln["feature"] for ln in plan["lines"]], "hand_steps": [ln["feature"] for ln in plan["lines"] if ln["background"] == "no"],
            "risks": plan["risks"]}  # fmt: skip


def load_report(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def spread(shots: list[float]) -> float:
    return round(statistics.pstdev(shots), 2) if len(shots) > 1 else 0.0


def stale_specs(today: str | None = None, days: int = 90) -> list[str]:
    """Platform facts older than `days` (7.4): re-check their source, then update verified_on."""
    import datetime as dt

    now = dt.date.fromisoformat(today) if today else dt.date.today()
    specs = data("platform_specs.yaml")
    out = []
    for group in ("safe_areas", "facts"):
        for key, row in (specs.get(group) or {}).items():
            when = row.get("verified_on")
            when = when if isinstance(when, dt.date) else dt.date.fromisoformat(str(when)) if when else None
            if when is None or (now - when).days > days:
                out.append(f"{group}.{key}: verified_on {when or 'missing'}")
    return out


# ------------------------------------------------------------------------------------------------ playbooks (7.3)
def playbooks() -> dict[str, dict[str, Any]]:
    folder = resources.files("resolve_studio_mcp").joinpath("data/playbooks")
    out = {}
    for f in folder.iterdir():
        if f.name.endswith(".yaml") and f.name not in ("budgets.yaml", "pacing.yaml"):
            d = yaml.safe_load(f.read_text(encoding="utf-8"))
            out[d["id"]] = d
    return out


def playbook_md(pid: str) -> str:
    """The reference page of a playbook, made from its YAML (one source)."""
    p = playbooks()[pid]
    t = p["targets"]
    rows = [f"# Playbook: {p['title']}", "", f"Status: **{p['status']}** (numbers until measured from good references). Video type: {p['video_type']}.", "",
            "## Targets", "", *[f"- {k.replace('_', ' ')}: {v}" for k, v in t.items()], "", "## Beat template", "",
            "| beat | at | shots | cut | text | motion | sfx | music | grade | captions |", "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for b in p["beats"]:
        rows.append(
            "| " + " | ".join(str(b.get(k, "")) for k in ("id", "at", "shots", "cut", "text", "motion", "sfx", "music", "grade", "captions")) + " |"
        )
    ex = p.get("example") or {}
    rows += ["", "## Worked example", "", f"- Input: {ex.get('input', '')}", f"- Plan: {ex.get('plan', '')}", f"- Timeline: {ex.get('timeline', '')}", "",
             "## Pitfalls", "", *[f"- {x}" for x in p.get("pitfalls", [])], ""]  # fmt: skip
    return "\n".join(rows)


def training_index() -> dict[str, Any]:
    return data("training_index.yaml")
