"""analysis: turn analysis results into pieces of an edit plan. Only calculates; nothing is changed."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import guards
from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool

SRT = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})")


def parse_srt(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        m = SRT.search(block)
        if m:
            n = [int(x) for x in m.groups()]
            words = " ".join(x.strip() for x in block[m.end() :].splitlines() if x.strip())
            out.append(
                {
                    "start": n[0] * 3600 + n[1] * 60 + n[2] + n[3] / 1000,
                    "end": n[4] * 3600 + n[5] * 60 + n[6] + n[7] / 1000,
                    "text": re.sub(r"<[^>]+>", "", words),
                }
            )
    return out


def read_rows(path: str) -> list[dict[str, Any]]:
    """Words (if known) or sentences of an SRT file or of a transcribe result."""
    p = Path(path).expanduser()
    need(p.is_file(), "NOT_FOUND", f"There is no file {path}.")
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    if p.suffix.lower() == ".srt":
        rows = parse_srt(text)
    else:
        data = json.loads(text)
        segments = data.get("segments") if isinstance(data, dict) else None
        need(
            segments is not None,
            "BAD_ARGUMENTS",
            "This file is not a transcription.",
            "Use the file that analyze action=transcribe named, or an .srt file.",
        )
        rows = [{"start": w["start"], "end": w["end"], "text": w["word"]} for s in segments for w in s.get("words") or []] or segments
    return need(rows, "BAD_ARGUMENTS", "No words were found in this file.")


def captions(rows: list[dict[str, Any]], fps: float, words: int, chars: int, gap: float = 0.8) -> list[dict[str, Any]]:
    """Groups of words that fit on the screen; a pause or the end of a sentence starts a new group."""
    groups: list[list[dict[str, Any]]] = []
    for r in rows:
        g = groups[-1] if groups else None
        if (
            g
            and len(g) < words
            and len(" ".join(x["text"] for x in g)) + len(r["text"]) < chars
            and r["start"] - g[-1]["end"] < gap
            and not re.search(r"[.!?]$", g[-1]["text"])
        ):
            g.append(r)
        else:
            groups.append([r])
    out = []
    for n, g in enumerate(groups):
        start, end = round(g[0]["start"] * fps), round(g[-1]["end"] * fps)
        if n + 1 < len(groups):  # no hole and no overlap between two captions that follow closely
            following = round(groups[n + 1][0]["start"] * fps)
            end = following if following - end < gap * fps else end
        out.append({"start": start, "duration": max(1, end - start), "text": " ".join(x["text"] for x in g)})
    return out


def keep_ranges(total: float, remove: list[dict[str, float]], pad: float, shortest: float) -> list[tuple[float, float]]:
    """The parts of a recording that stay when some ranges are cut out."""
    cuts = []
    for r in sorted(remove, key=lambda x: x["start"]):
        a, b = max(0.0, r["start"] + (pad if r["start"] > 0 else 0)), min(total, r["end"] - (pad if r["end"] < total else 0))
        if b - a > 0.04:
            cuts.append((a, b))
    out, at = [], 0.0
    for a, b in cuts:
        if a - at >= shortest:
            out.append((at, a))
        at = max(at, b)
    if total - at >= shortest:
        out.append((at, total))
    return out


def smooth_faces(samples: list[dict[str, Any]], fps: float, width: int, height: int, target_w: int, target_h: int) -> list[dict[str, Any]]:
    """Sideways moves that keep the largest face in a narrower picture. Resolve fills the frame (Scaling = SCALE_FILL), so the zoom stays 1.
    A move only happens when the face has really moved."""
    window = min(1.0, (target_w / target_h) / (width / height))  # the part of the source width that is seen
    keys: list[dict[str, Any]] = []
    last: float | None = None
    for s in samples:
        if not s["faces"]:
            continue
        f = max(s["faces"], key=lambda x: x["w"] * x["h"])
        center = f["x"] + f["w"] / 2
        if last is None or abs(center - last) > 0.08:
            last = center if last is None else last + (center - last) * 0.85
            c = min(1 - window / 2, max(window / 2, last))  # never past the edge of the picture
            keys.append({"frame": round(s["t"] * fps), "zoom": 1.0, "x": round(0.5 + (0.5 - c), 4), "y": 0.5})
    return keys or [{"frame": 0, "zoom": 1.0, "x": 0.5, "y": 0.5}]


@tool("analysis", offline=True)
def plan_parts(
    c: Ctx,
    action: Literal["cuts", "captions", "beat_cuts", "reframe"],
    analysis_file: Annotated[
        str, Field(description="File named by analyze: silence or fillers (cuts), transcribe or .srt (captions), beats (beat_cuts), faces (reframe)")
    ],
    fps: Annotated[float, Field(gt=0, le=120, description="Frame rate of the plan's timeline")],
    source: Annotated[str, Field(description="Id of the source in the plan")] = "a",
    source_fps: Annotated[float | None, Field(description="Frame rate of the source; empty = fps")] = None,
    total_seconds: Annotated[float | None, Field(description="cuts: length of the source")] = None,
    pad: Annotated[float, Field(ge=0, le=2, description="cuts: seconds of air kept on both sides of a pause")] = 0.12,
    shortest: Annotated[float, Field(ge=0, le=10, description="cuts: shorter pieces are dropped (seconds)")] = 0.3,
    words: Annotated[int, Field(ge=1, le=20, description="captions: words at a time")] = 4,
    chars: Annotated[int, Field(ge=5, le=90, description="captions: letters at a time")] = 28,
    template: str = "word_caption",
    track: Annotated[int, Field(ge=1, le=50)] = 2,
    beats_per_clip: Annotated[int, Field(ge=1, le=32)] = 4,
    sources: Annotated[list[dict[str, Any]], Field(description="beat_cuts: [{source, src_in, src_fps?}] in the order they are shown")] = [],  # noqa: B006
    width: int = 1920,
    height: int = 1080,
    target_width: int = 1080,
    target_height: int = 1920,
    language: Annotated[str, Field(description="captions: language of the speech (ta, en ...) for the caption gate")] = "auto",
) -> dict[str, Any]:
    """Turn an analysis into pieces of an edit plan: cuts (clips without the pauses or filler words), captions (titles), beat_cuts (clips on
    the music), reframe (keyframes that keep a face in a vertical picture). Put the pieces into a plan and check it with edit_plan."""
    if action == "captions":
        titles = [{"template": template, "track": track, **x} for x in captions(read_rows(analysis_file), fps, words, chars)]
        gate = guards.caption_gate(
            [{"start": t["start"] / fps, "end": (t["start"] + t["duration"]) / fps, "text": t["text"]} for t in titles], language
        )
        if not gate["passed"]:
            guards.refuse("The captions failed the caption gate", captions=gate)
        return {
            "titles": titles,
            "count": len(titles),
            "caption_gate": {k: gate[k] for k in ("passed", "lines", "not_checked")},
            "note": "Check the spelling, then add them to the plan's titles. Subtitle files must not be placed by scripts: Resolve 21 crashes.",
        }
    p = Path(analysis_file).expanduser()
    need(p.is_file(), "NOT_FOUND", f"There is no file {analysis_file}.")
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    sfps = source_fps or fps
    if action == "cuts":
        rows = data.get("silence") or data.get("fillers") or []
        remove = [{"start": float(r.get("start", r.get("from", 0))), "end": float(r.get("end", r.get("to", 0)))} for r in rows]
        total = total_seconds or data.get("seconds")
        need(total, "BAD_ARGUMENTS", "The length of the source is not known.", "Give total_seconds.")
        padding = 0.0 if data.get("fillers") else pad
        at, clips = 0, []
        for n, (a, b) in enumerate(keep_ranges(float(total), remove, padding, shortest)):
            src_in, src_out = round(a * sfps), round(b * sfps)
            length = max(1, round((src_out - src_in) * fps / sfps))
            clips.append({"id": f"{source}{n + 1}", "source": source, "src_in": src_in, "src_out": src_out, "record": at, "track": {"type": "video", "index": 1},
                          "reason": "speech between two pauses", "evidence": f"{a:.2f}-{b:.2f} s"})  # fmt: skip
            at += length
        return {"clips": clips, "count": len(clips), "seconds_before": round(float(total), 2), "seconds_after": round(at / fps, 2)}
    if action == "beat_cuts":
        beats = data.get("beats") or []
        need(len(beats) > beats_per_clip, "BAD_ARGUMENTS", "There are not enough beats.", "Use a smaller beats_per_clip.")
        need(sources, "BAD_ARGUMENTS", "beat_cuts needs sources.")
        marks = [round(b * fps) for b in beats[::beats_per_clip]]
        clips = []
        for n, (a, b) in enumerate(zip(marks, marks[1:])):
            s = sources[n % len(sources)]
            rate = float(s.get("src_fps") or sfps)
            start = int(s.get("src_in", 0)) + (n // len(sources)) * round((b - a) * rate / fps)
            clips.append({"id": f"b{n + 1}", "source": s["source"], "src_in": start, "src_out": start + max(1, round((b - a) * rate / fps)), "record": a, "media": "video",
                          "track": {"type": "video", "index": 1}, "reason": f"{beats_per_clip} beats", "evidence": f"beat at {a / fps:.2f} s"})  # fmt: skip
        return {
            "clips": clips,
            "count": len(clips),
            "note": "The first clip starts at the first beat, not at 0. Check that every source is long enough.",
        }
    samples = data.get("samples")
    if not samples:
        raise ResolveError("BAD_ARGUMENTS", "This file has no faces.", "Run analyze action=faces first.")
    keys = smooth_faces(samples, sfps, width, height, target_width, target_height)
    return {
        "reframe_keyframes": keys,
        "transform": {"Scaling": {"$const": "SCALE_FILL"}},
        "count": len(keys),
        "note": "Put both into the clip of the plan. For a clip that starts at frame 0 of the source: subtract src_in from each frame if it does not. Look at the result with review.",
    }
