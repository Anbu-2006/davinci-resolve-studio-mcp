"""Briefs: what the user wants, with defaults, and whether a plan fits. Nothing here needs Resolve."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema

from . import editplan, guards
from .editplan import Problem

# The part of the picture where nothing of the app covers the text: left, top, right, bottom (0 to 1 from the top left).
# Defaults to confirm with the user: the apps change their screens now and then.
SAFE = {
    "tiktok": (0.06, 0.08, 0.87, 0.79),
    "instagram_reels": (0.06, 0.14, 0.94, 0.65),
    "youtube_shorts": (0.06, 0.10, 0.86, 0.78),
    "tv": (0.05, 0.05, 0.95, 0.95),
    "none": (0.0, 0.0, 1.0, 1.0),
}
PICTURES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".exr", ".dpx"}


@lru_cache(maxsize=1)
def schema() -> dict[str, Any]:
    return json.loads(resources.files("resolve_studio_mcp.schemas").joinpath("brief.schema.json").read_text(encoding="utf-8"))


def full(brief: dict[str, Any]) -> dict[str, Any]:
    """The brief with every default filled in, so that the user sees them all."""
    out = json.loads(json.dumps(brief))
    broadcast = any(d.get("broadcast") for d in out["deliverables"])
    out.setdefault("tolerance_seconds", max(0.5, round(out["target_seconds"] * 0.05, 2)))
    out["loudness"] = {"lufs": -23.0 if broadcast else -14.0, "true_peak": -1.0, "tolerance": 1.0, **out.get("loudness", {})}
    out["captions"] = {"style": "", "safe_zone": "none", **out.get("captions", {})}
    for key in ("must_keep", "must_cut"):
        out.setdefault(key, [])
    out["limits"] = {"revise_passes": 3, "minutes": 120, "renders": 8, **out.get("limits", {})}
    out.setdefault("checks", {})
    return out


def validate(brief: dict[str, Any]) -> list[Problem]:
    errors = sorted(jsonschema.Draft202012Validator(schema()).iter_errors(brief), key=lambda e: [str(x) for x in e.absolute_path])
    out = [Problem("/".join(str(x) for x in e.absolute_path) or "brief", e.message) for e in errors][:30]
    if out:
        return out
    for s in brief["sources"]:
        if not s.startswith("mpi:") and not Path(s).expanduser().is_file():
            out.append(Problem("sources", f"There is no file {s}."))
    names = [d["name"] for d in brief["deliverables"]]
    out += [Problem("deliverables", f"The name '{n}' is used twice.") for n in sorted({n for n in names if names.count(n) > 1})]
    for word in set(map(str.lower, brief.get("must_keep", []))) & set(map(str.lower, brief.get("must_cut", []))):
        out.append(Problem("must_keep", f"'{word}' is also in must_cut."))
    if brief.get("tolerance_seconds", 0) > brief["target_seconds"]:
        out.append(Problem("tolerance_seconds", "The tolerance is longer than the film.", "warning"))
    return out


# ------------------------------------------------------------------------------------ words of the speech
def plain(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.lower())


def words_of(transcript: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for s in transcript.get("segments", []):
        for w in s.get("words") or []:
            out.append({"start": float(w["start"]), "end": float(w["end"]), "word": str(w["word"]).strip()})
    return out


def without_silence(transcript: dict[str, Any], silence: list[dict[str, float]]) -> dict[str, Any]:
    """Speech recognition often lets a word run on into the pause after it. Where it is measured to be silent, there is no word."""
    out = json.loads(json.dumps(transcript))
    for s in out.get("segments", []):
        for w in s.get("words") or []:
            for q in silence:
                if w["start"] + 0.05 < q["from"] < w["end"]:
                    w["end"] = round(q["from"] + 0.02, 3)
                elif w["start"] < q["to"] < w["end"] - 0.05:
                    w["start"] = round(q["to"] - 0.02, 3)
    return out


def planned_words(plan: dict[str, Any], transcripts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The words that the finished film should have, with their time in it. Only clips that bring sound."""
    fps, rates = float(plan["target"]["fps"]), {s["id"]: s.get("fps") for s in plan["sources"]}
    out: list[dict[str, Any]] = []
    for c in sorted(plan["clips"], key=lambda c: c["record"]):
        if c.get("media", "both") == "video" or c["source"] not in transcripts:
            continue
        rate, speed = float(rates.get(c["source"]) or fps), float(c.get("speed", 1.0))
        a, b = c["src_in"] / rate, c["src_out"] / rate
        for w in words_of(transcripts[c["source"]]):
            middle = (w["start"] + w["end"]) / 2
            if a <= middle < b:
                at = c["record"] / fps + (w["start"] - a) / speed
                out.append({"word": w["word"], "start": at, "end": at + (w["end"] - w["start"]) / speed, "clip": c["id"]})
    return out


def edges_in_words(plan: dict[str, Any], transcripts: dict[str, dict[str, Any]], slack: float = 0.04) -> list[dict[str, Any]]:
    """Cuts inside a word."""
    fps, rates = float(plan["target"]["fps"]), {s["id"]: s.get("fps") for s in plan["sources"]}
    out = []
    for c in plan["clips"]:
        if c.get("media", "both") == "video" or c["source"] not in transcripts:
            continue
        rate = float(rates.get(c["source"]) or fps)
        for edge, frame in (("start", c["src_in"]), ("end", c["src_out"])):
            t = frame / rate
            for w in words_of(transcripts[c["source"]]):
                if w["start"] + slack < t < w["end"] - slack:
                    out.append(
                        {"clip": c["id"], "edge": edge, "word": w["word"], "second": round(t, 3), "word_start": w["start"], "word_end": w["end"]}
                    )
                    break
    return out


def snap(plan: dict[str, Any], transcripts: dict[str, dict[str, Any]], pad: float = 0.08) -> tuple[dict[str, Any], list[str]]:
    """Move cut edges out of words, with some air (30 to 200 ms). Later clips close up, so that no hole appears."""
    plan = json.loads(json.dumps(plan))
    fps, rates = float(plan["target"]["fps"]), {s["id"]: s.get("fps") for s in plan["sources"]}
    before = editplan.lengths(plan)
    moved: list[str] = []
    for c in plan["clips"]:
        if c.get("media", "both") == "video" or c["source"] not in transcripts:
            continue
        rate, words = float(rates.get(c["source"]) or fps), words_of(transcripts[c["source"]])
        limit = next((s.get("duration_frames") for s in plan["sources"] if s["id"] == c["source"]), None)
        for edge in ("src_in", "src_out"):
            t = c[edge] / rate
            w = next((w for w in words if w["start"] < t < w["end"]), None)
            if w is None:
                continue
            inside = edge == "src_in"
            # a word that is mostly outside is left out, otherwise it is taken in
            keep = (w["end"] - t) >= (t - w["start"]) if inside else (t - w["start"]) >= (w["end"] - t)
            others = [x for x in words if x is not w]
            if inside == keep:  # go to before the word
                free = w["start"] - max([x["end"] for x in others if x["end"] <= w["start"]], default=0.0)
                new = w["start"] - min(pad, max(0.0, free / 2))
            else:  # go to after the word
                free = min([x["start"] for x in others if x["start"] >= w["end"]], default=w["end"] + 1) - w["end"]
                new = w["end"] + min(pad, max(0.0, free / 2))
            frame = max(0, round(new * rate))
            frame = min(frame, limit) if limit else frame
            if frame != c[edge]:
                moved.append(f"{c['id']} {edge}: {c[edge]} -> {frame} ('{w['word']}')")
                c[edge] = frame
    after = editplan.lengths(plan)
    if moved:
        lanes: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for c in plan["clips"]:
            lanes.setdefault((c["track"]["type"], c["track"]["index"]), []).append(c)
        main = sorted(lanes.get(("video", 1), []) or max(lanes.values(), key=len), key=lambda c: c["record"])
        shift, marks = 0, []
        for c in main:
            old = c["record"]
            c["record"] = max(0, old + shift)
            shift += after[c["id"]] - before[c["id"]]
            marks.append((old, c["record"] - old))
        mine = {c["id"] for c in main}
        for row in [*(c for c in plan["clips"] if c["id"] not in mine)]:  # what lies over a main clip goes with it
            row["record"] = max(0, row["record"] + next((d for at, d in reversed(marks) if at <= row["record"]), 0))
        for t in plan.get("titles", []):
            t["start"] = max(0, t["start"] + next((d for at, d in reversed(marks) if at <= t["start"]), 0))
    return plan, moved


# ------------------------------------------------------------------------------------ plan against brief
def seconds_of(plan: dict[str, Any]) -> float:
    return editplan.total_length(plan) / float(plan["target"]["fps"])


def spans(plan: dict[str, Any], kind: str = "video") -> list[dict[str, Any]]:
    """Clips in frames of the film. kind video: those with a picture; audio: those with sound."""
    length = editplan.lengths(plan)
    paths = {s["id"]: s.get("path", "") for s in plan["sources"]}
    out = []
    for c in plan["clips"]:
        media = c.get("media", "both") if c["track"]["type"] == "video" else "audio"
        if media == "both" or media == kind:
            out.append({"id": c["id"], "start": c["record"], "end": c["record"] + length[c["id"]], "track": c["track"]["index"] if c["track"]["type"] == "video" else 0,
                        "still": Path(paths.get(c["source"], "")).suffix.lower() in PICTURES, "fades": c.get("fades", {}), "source": c["source"], "src_in": c["src_in"],
                        "transition": "transition_in" in c or "transition_out" in c})  # fmt: skip
    return sorted(out, key=lambda s: (s["start"], s["track"]))


def holes(rows: list[dict[str, Any]], total: int) -> list[tuple[int, int]]:
    out, at = [], 0
    for r in rows:
        if r["start"] > at:
            out.append((at, r["start"]))
        at = max(at, r["end"])
    return [*out, *([(at, total)] if at < total else [])]


def cuts(plan: dict[str, Any]) -> list[int]:
    """Frames where the picture that is seen changes (the highest track wins)."""
    rows = spans(plan)
    points = sorted({r["start"] for r in rows} | {r["end"] for r in rows})

    def top(f: int) -> str:
        seen = [r for r in rows if r["start"] <= f < r["end"]]
        return max(seen, key=lambda r: r["track"])["id"] if seen else ""

    return [p for p in points if 0 < p < editplan.total_length(plan) and top(p - 1) != top(p)]


def fits(plan: dict[str, Any], brief: dict[str, Any], transcripts: dict[str, dict[str, Any]] | None = None) -> list[Problem]:
    """Does this plan fit the brief?"""
    out: list[Problem] = []
    brief, seconds = full(brief), seconds_of(plan)
    if abs(seconds - brief["target_seconds"]) > brief["tolerance_seconds"]:
        out.append(Problem("length", f"The plan has {seconds:.2f} s; the brief wants {brief['target_seconds']} s (+-{brief['tolerance_seconds']})."))
    first, t = brief["deliverables"][0], plan["target"]
    if not any((d["width"], d["height"]) == (t["width"], t["height"]) and abs(d["fps"] - t["fps"]) < 0.01 for d in brief["deliverables"]):
        out.append(
            Problem(
                "target",
                f"{t['width']}x{t['height']} at {t['fps']} fps is none of the deliverables ({first['width']}x{first['height']} at {first['fps']}).",
            )
        )
    rate = guards.main_fps([{"fps": s.get("fps"), "seconds": 1} for s in plan.get("sources", [])])
    chosen = next((d for d in brief["deliverables"] if (d["width"], d["height"]) == (t["width"], t["height"])), first)
    if rate and abs(float(t["fps"]) - rate) > 0.01 and not chosen.get("fps_reason"):
        out.append(
            Problem(
                "target",
                f"The plan runs at {t['fps']} fps; the footage is {rate:g} fps.",
                fix="Use the footage's frame rate, or write fps_reason in the brief's deliverable.",
            )
        )
    if plan["meta"]["video_type"] != brief["video_type"]:
        out.append(Problem("meta/video_type", f"The brief says {brief['video_type']}.", "warning"))
    for a, b in holes(spans(plan), editplan.total_length(plan)):
        out.append(Problem("clips", f"Nothing is seen from frame {a} to {b}."))
    points = [0, *cuts(plan), editplan.total_length(plan)]
    for a, b in zip(points, points[1:]):
        if b - a < 3:
            out.append(Problem("clips", f"The shot from frame {a} to {b} is shorter than 3 frames."))
    if transcripts:
        said = " ".join(plain(" ".join(w["word"] for w in planned_words(plan, transcripts))))
        for phrase in brief["must_keep"]:
            if " ".join(plain(phrase)) not in said:
                out.append(Problem("must_keep", f"'{phrase}' is not in the plan."))
        for phrase in brief["must_cut"]:
            if " ".join(plain(phrase)) in said:
                out.append(Problem("must_cut", f"'{phrase}' is still in the plan."))
        for e in edges_in_words(plan, transcripts):
            out.append(
                Problem(
                    f"clips/{e['clip']}", f"The {e['edge']} cuts the word '{e['word']}' at {e['second']} s.", fix="Use snap=true, or move the edge."
                )
            )
    elif brief["must_keep"] or brief["must_cut"]:
        out.append(Problem("must_keep", "Without a transcript nobody can check must_keep and must_cut.", "warning"))
    return out
