"""checks: the v0.5.0 guards on a live timeline: size, frame rate, rotation, black bars, uncut length and captions."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import guards
from ..engine import Ctx
from ..registry import tool
from .common import TimelineRef
from .edit import subtitle_lines
from .ingest import probe


def timeline_facts(c: Ctx, tl: Any) -> dict[str, Any]:
    """Size, frame rate and length of a timeline, and every video clip's file, zoom and the size Resolve reads for it."""
    s = c.api(tl, "Timeline.GetSettings") or {}
    fps = float(s.get("timelineFrameRate") or 24)
    start, end = float(c.api(tl, "Timeline.GetStartFrame") or 0), float(c.api(tl, "Timeline.GetEndFrame") or 0)
    clips: list[dict[str, Any]] = []
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "video", n) or []:
            mpi = c.api(it, "TimelineItem.GetMediaPoolItem")
            if mpi is None:  # titles, generators, compound clips: no file to judge
                continue
            path = str(c.api(mpi, "MediaPoolItem.GetClipProperty", "File Path") or "")
            size = str(c.api(mpi, "MediaPoolItem.GetClipProperty", "Resolution") or "")
            w, _, h = size.partition("x")
            clips.append(
                {
                    "name": str(c.api(it, "TimelineItem.GetName") or ""),
                    "path": path,
                    "zoom": float((c.api(it, "TimelineItem.GetProperties") or {}).get("ZoomX") or 1.0),
                    "resolve_width": int(w) if w.isdigit() else None,
                    "resolve_height": int(h) if h.isdigit() else None,
                    "seconds": (float(c.api(it, "TimelineItem.GetEnd")) - float(c.api(it, "TimelineItem.GetStart"))) / fps,
                }
            )
    return {
        "width": int(s.get("timelineResolutionWidth") or 1920),
        "height": int(s.get("timelineResolutionHeight") or 1080),
        "fps": fps,
        "seconds": round(max(0.0, end - start) / fps, 3),
        "clips": clips,
    }


def source_facts(clips: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """One row per file (ffprobe: shown size, rotation, frame rate), with the smallest zoom any of its clips has."""
    rows: dict[str, dict[str, Any]] = {}
    unread: list[str] = []
    for cl in clips:
        key = cl["path"]
        if key in rows:
            rows[key]["zoom"] = min(rows[key]["zoom"], cl["zoom"])
            rows[key]["seconds"] += cl["seconds"]
            continue
        p = Path(key) if key else None
        if p is None or not p.is_file():
            unread.append(cl["name"] or key or "a clip")
            continue
        try:
            v = probe(p).get("video") or {}
        except Exception:  # ffprobe missing or the file unreadable: say so, never guess
            unread.append(cl["name"] or p.name)
            continue
        rows[key] = {
            "name": cl["name"] or p.name,
            "width": v.get("width"),
            "height": v.get("height"),
            "rotation": v.get("rotation") or 0,
            "fps": v.get("fps"),
            "seconds": cl["seconds"],
            "zoom": cl["zoom"],
            "resolve_width": cl["resolve_width"],
            "resolve_height": cl["resolve_height"],
        }
    return list(rows.values()), unread


@tool("analysis")
def check_guards(
    c: Ctx,
    timeline: TimelineRef = "current",
    platform: Annotated[Literal["", "reels", "shorts", "tiktok"], Field(description="A vertical platform: the timeline must be 1080x1920")] = "",
    width: Annotated[int, Field(ge=0, le=8192, description="Asked size (wins over the platform); 0 = none")] = 0,
    height: Annotated[int, Field(ge=0, le=8192)] = 0,
    fps: Annotated[float, Field(ge=0, le=120, description="Asked frame rate; 0 = it must be the material's")] = 0,
    target_seconds: Annotated[float, Field(ge=0, description="Target length; 0 = no length check")] = 0,
    tolerance_seconds: Annotated[float, Field(ge=0)] = 0,
    captions: Annotated[Literal["none", "timeline", "file"], Field(description="Grade the timeline's subtitle clips, or an .srt file")] = "none",
    captions_file: str = "",
    language: Annotated[str, Field(description="Language of the captions (ta, en, tamil ...) for the script check")] = "auto",
) -> dict[str, Any]:
    """Check a timeline before calling it done: size for Reels, Shorts or TikTok, frame rate vs the footage, rotated clips, black
    bars (pillarbox, letterbox), an uncut timeline far over the target length, and caption quality (loops, repeats, reading speed)."""
    tl = c.timeline(timeline)
    facts = timeline_facts(c, tl)
    sources, unread = source_facts(facts["clips"])
    problems = guards.format_problems(facts, sources, platform, width, height, fps)
    problems += guards.uncut_problems(facts["seconds"], target_seconds, tolerance_seconds)
    out: dict[str, Any] = {
        "timeline": {k: facts[k] for k in ("width", "height", "fps", "seconds")},
        "clips": len(facts["clips"]),
        "sources_read": len(sources),
    }
    gate = None
    if captions == "timeline":
        gate = guards.caption_gate(subtitle_lines(c, tl), language)
    elif captions == "file":
        p = Path(captions_file).expanduser()
        gate = guards.caption_gate(guards.parse_srt(p.read_text(encoding="utf-8-sig", errors="replace")), language) if p.is_file() else None
        if gate is None:
            problems.append({"check": "captions", "problem": f"There is no caption file {captions_file}.", "fix": "Give the path of an .srt file."})
    if gate is not None:
        out["caption_gate"] = {k: gate[k] for k in ("passed", "lines", "bad", "not_checked", "note")} | {"bad_lines": gate["bad_lines"][:8]}
    passed = not problems and (gate is None or gate["passed"])
    out |= {
        "passed": passed,
        "problems": problems,
        "not_checked": [f"clips whose file could not be read: {', '.join(unread[:5])}"] if unread else [],
        "next": "Nothing blocks calling it done." if passed else "Fix the problems (each has a fix), then check again.",
    }
    return out
