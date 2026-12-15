"""Parameter types and small helpers shared by the toolsets."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import apiflags
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import uid

Confirm = Annotated[bool, Field(description="Set true only after the user agreed to the preview returned without it.")]
TimelineRef = Annotated[str, Field(description="Timeline handle or exact name; 'current' = the open timeline.")]
ItemRef = Annotated[str, Field(description="Timeline clip handle (ti:...) or exact clip name; 'current' = clip under the playhead.")]
ItemRefs = Annotated[list[str], Field(description="Timeline clip handles; ['selected'] = selected clips, ['current'] = clip under the playhead.")]
ClipRef = Annotated[str, Field(description="Media pool clip handle (mpi:...) or exact name; 'selected' = the selected clip.")]
ClipRefs = Annotated[list[str], Field(description="Media pool clip handles or exact names; ['selected'] = the selected clips.")]
FolderRef = Annotated[str, Field(description="Bin handle, name, or path such as 'Master/Day 1'; 'root' or 'current' also work.")]
TrackType = Literal["video", "audio", "subtitle"]
Color16 = Literal[
    "",
    "Orange",
    "Apricot",
    "Yellow",
    "Lime",
    "Olive",
    "Green",
    "Teal",
    "Navy",
    "Blue",
    "Purple",
    "Violet",
    "Pink",
    "Tan",
    "Beige",
    "Brown",
    "Chocolate",
]
MarkerColor = Literal[
    "Blue", "Cyan", "Green", "Yellow", "Red", "Pink", "Purple", "Fuchsia", "Rose", "Lavender", "Sky", "Mint", "Lemon", "Sand", "Cocoa", "Cream"
]
MARKED = ("Timeline", "TimelineItem", "MediaPoolItem")
GRADED = ("TimelineItem", "PhotoAlbumItem")
Wait = Annotated[
    float,
    Field(
        ge=0,
        le=45,
        description="Seconds to wait (at most 45; 20 is best). A longer job keeps running: ask for its status again.",
    ),
]


def import_timeline_preserving_settings(c: Ctx, path: str, options: dict[str, Any] | None = None) -> Any:
    """Use the 21.2.1 import safeguard without sending unknown options to older Resolve builds."""
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:\.|\s|$)", c.rt.conn.version or "")
    if match and tuple(map(int, match.groups())) >= (21, 2, 1):
        options = {**(options or {}), "setProjectSettings": False}
    return c.api(c.pool, "MediaPool.ImportTimelineFromFile", path, options or None)


def missing(**values: Any) -> None:
    """Raise BAD_ARGUMENTS if a parameter this action needs was left out."""
    absent = [k for k, v in values.items() if v is None or v == "" or v == []]
    if absent:
        raise ResolveError("BAD_ARGUMENTS", f"This action needs: {', '.join(absent)}.")


def pick(**options: Any) -> dict[str, Any]:
    """Only the options that were given."""
    return {k: v for k, v in options.items() if v is not None}


NO_CLIENT = {"key": "unknown", "name": "", "version": "", "protocol": "", "elicitation": False, "roots": False, "sampling": False}


class AsyncCtx:
    """For long jobs: run steps on the worker thread and report progress in between."""

    def __init__(
        self,
        run: Callable[..., Awaitable[Any]],
        progress: Callable[[float, float | None, str], Awaitable[None]],
        rt: Any,
        activate: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
        planning: bool = False,
        ask_person: Callable[[str], Awaitable[tuple[str, str]]] | None = None,
        client: dict[str, Any] | None = None,
    ) -> None:
        self.run, self._progress, self.rt, self.config, self.activate, self.planning = run, progress, rt, rt.config, activate, planning
        self.ask_person = ask_person
        self.client: dict[str, Any] = client or NO_CLIENT

    async def progress(self, value: float, total: float | None, message: str) -> None:
        await self._progress(value, total, message)

    async def wait(self, check: Callable[[Ctx], tuple[bool, float | None, Any]], seconds: float, label: str, every: float = 1.0) -> tuple[bool, Any]:
        """Poll check(c) -> (finished, percent, info) until it is finished or the time is up."""
        end = time.monotonic() + seconds
        last = -1.0
        while True:
            finished, percent, info = await self.run(check)
            value = 100.0 if finished else min(max(float(percent or 0), 0.0), 99.0)
            last = max(value, last + 0.001)  # progress must always go up
            await self.progress(min(last, 100.0), 100.0, f"{label}: {value:.0f} %")
            if finished or time.monotonic() >= end:
                return finished, info
            await asyncio.sleep(min(every, max(0.02, end - time.monotonic())))


JOBS = {  # job -> (status getter, what to check afterwards)
    "transcribe": ("Project.GetTranscribeAudioStatus", "Read the text with get_clip include=['transcription']."),
    "slate": ("Project.GetAnalyzeForSlateStatus", "A 'Detected Slate' marker is added to the clip; the text is not read."),
    "scene_cuts": ("Project.GetDetectSceneCutsStatus", "Check the new cuts with get_timeline."),
    "smart_reframe": ("Project.GetSmartReframeStatus", "Look at the framing with export_frame."),
    "subtitles": ("Project.GetCreateSubtitlesFromAudioStatus", "Count the subtitle clips with get_timeline."),
}


def job_status(c: Ctx, kind: str) -> tuple[bool, float | None, Any]:
    """(finished, percent, status). Resolve translates its status words, so percentage and error decide."""
    status = c.api(c.project, JOBS[kind][0]) or {}
    percent, error = status.get("CompletionPercentage"), status.get("Error")
    job = c.rt.jobs.setdefault(kind, {})
    idle = str(status.get("JobStatus", "")).lower() in ("", "inactive", "complete", "cancelled", "failed")
    age = time.monotonic() - job["t0"] if "t0" in job else None
    # live 21.2.0.6: Tamil subtitles stayed 'Initializing' without a percentage for a minute, and were taken as finished with 0
    # subtitles. A status that is not idle is running, with or without a percentage (30 minutes at most, for translated words).
    active = not idle and (percent is None or float(percent) < 100) and (age is None or age < 1800)
    if active:
        job["seen"] = True
    finished = bool(error) or (percent is not None and float(percent) >= 100)
    if not finished and not active:  # idle: finished earlier, or finished between two looks
        finished = bool(job.get("seen")) or age is None or age > 4
    if finished:
        job["running"] = False
    return finished, percent, c.json(status)


def job_begin(c: Ctx, kind: str) -> None:
    """Resolve can only report one job of each kind, so refuse a second one while the first runs."""
    job = c.rt.jobs.get(kind)
    if job and job.get("running") and not job_status(c, kind)[0]:
        raise ResolveError("RESOLVE_BUSY", f"A {kind} job is still running.", "Ask async_jobs until it is finished, then start the next one.")


def job_started(c: Ctx, kind: str, result: Any) -> None:
    """21.x returns an explaining text instead of False when an Extras package is missing."""
    refuse_text(result)
    c.rt.jobs[kind] = {"running": True, "t0": time.monotonic()}


def refuse_text(result: Any) -> None:
    if isinstance(result, str) and result:
        raise ResolveError(
            "CALL_FAILED",
            f"Resolve answered: {result[:300]}",
            "Install the needed package in Resolve under DaVinci Resolve > Extras, then try again.",
        )


async def job_wait(a: AsyncCtx, kind: str, seconds: float) -> dict[str, Any]:
    finished, status = await a.wait(lambda c: job_status(c, kind), seconds, kind)
    if isinstance(status, dict) and status.get("Error"):
        raise ResolveError("CALL_FAILED", f"{kind} failed: {status.get('Error')}")
    return {
        "job": kind,
        "finished": finished,
        "status": status,
        "next": JOBS[kind][1] if finished else f"Still running: call async_jobs with job='{kind}'.",
    }


def proper_settings(c: Ctx, cls: str, settings: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Names in Resolve's own spelling, values as text. Resolve ignores a wrong spelling or a plain number without saying so."""
    documented = {f["name"] for td in (f"{cls}Settings", "ProjectSettings") for f in c.rt.index.typed_dicts.get(td, {}).get("fields", [])}
    names = set(current) | documented
    by_lower = {n.lower(): n for n in names}
    out: dict[str, Any] = {}
    unknown = []
    for key, value in settings.items():
        name = key if key in names else by_lower.get(key.lower())
        if name is None and documented:
            unknown.append(key)
            continue
        name = name or key  # without Resolve's API file the full list is not known: try it, the result is read back
        if isinstance(value, bool):
            value = "1" if value else "0"
        elif isinstance(value, (int, float)) and not isinstance(current.get(name), int):
            value = str(int(value)) if float(value).is_integer() else str(value)
        out[name] = value
    need(not unknown, "BAD_ARGUMENTS", f"Unknown setting(s): {unknown}.", "Read the valid names with get_project_settings or get_timeline.")
    return out


def settings_write(c: Ctx, target: Any, cls: str, settings: dict[str, Any], first: str | None = None) -> dict[str, Any]:
    """Write settings one key at a time (Resolve applies them one by one anyway) and read each one back."""
    need(settings, "BAD_ARGUMENTS", "settings is empty.")
    current = c.api(target, "Project|Timeline.GetSettings", kind=cls) or {}
    settings = proper_settings(c, cls, settings, current)
    order = ([first] if first in settings else []) + [k for k in settings if k != first]
    result: dict[str, Any] = {}
    for key in order:
        try:
            result[key] = c.put(target, "Project|Timeline.SetSettings", {key: settings[key]}, kind=cls, getter="GetSettings", getter_args=())
        except ResolveError as exc:
            if exc.code != "CALL_FAILED":
                raise
            result[key] = {"status": "refused", "reason": exc.message}
    return result


def check_track(c: Ctx, tl: Any, track_type: str, track: int | None) -> None:
    """Resolve puts a clip on track 1 without a word if the track does not exist."""
    if track is None:
        return
    count = int(c.api(tl, "Timeline.GetTrackCount", track_type) or 0)
    need(
        1 <= track <= count,
        "NOT_FOUND",
        f"There is no {track_type} track {track}; this timeline has {count}.",
        "Add the track first with manage_tracks.",
    )


def end_frame(out_frame: Any) -> int | None:
    """Our tools and Resolve both name the first frame that is NOT used. Measured on 21.2.0.6: startFrame 0, endFrame 20 gives 20 frames."""
    return None if out_frame is None else int(out_frame)


def frame_of(timecode: str, fps: float) -> int:
    """Frame number of a timecode; ';' means drop frame."""
    h, m, s, f = (int(x) for x in timecode.replace(";", ":").split(":"))
    base = round(fps)
    total = ((h * 60 + m) * 60 + s) * base + f
    if ";" in timecode:
        minutes = h * 60 + m
        total -= (base // 15) * (minutes - minutes // 10)
    return total


def timecode_of(frame: int, fps: float, drop: bool = False) -> str:
    base, frame = round(fps), int(frame)
    if drop:
        skip = base // 15
        tens, rest = divmod(frame, base * 600 - skip * 9)
        frame += skip * 9 * tens + (skip * ((rest - skip) // (base * 60 - skip)) if rest > skip else 0)
    s, f = divmod(frame, base)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}{';' if drop else ':'}{f:02d}"


def rate(c: Ctx, tl: Any) -> tuple[float, bool]:
    """(frames per second, drop frame) of a timeline."""
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
    return fps, ";" in str(c.api(tl, "Timeline.GetStartTimecode") or "")


def playhead_to_end(c: Ctx, tl: Any, end: str) -> str:
    """Put the playhead on the end of the timeline (one frame after the last one) and give back where it is.

    Measured on 21.2.1.7: on the Color page Resolve stops the playhead on the last frame, one frame short of the end, so an insert there
    would cut the last clip. On the Edit page it reaches the end. Inserts are Edit-page work, so the Edit page is opened and the move
    tried once more."""
    c.api(tl, "Timeline.SetCurrentTimecode", end)
    now = str(c.api(tl, "Timeline.GetCurrentTimecode"))
    if c.planning or now.replace(";", ":") == end.replace(";", ":"):
        return now
    if str(c.api(c.app, "Resolve.GetCurrentPage")) not in ("edit", "cut"):
        c.api(c.app, "Resolve.OpenPage", "edit")
        c.api(tl, "Timeline.SetCurrentTimecode", end)
        now = str(c.api(tl, "Timeline.GetCurrentTimecode"))
    return now


def insert_safely(c: Ctx, tl: Any, insert: Callable[[], Any]) -> Any:
    """Insert a title or generator after the last clip. At the playhead, Resolve would cut the clip there and push all later clips back
    (measured on 21.2.0.6). The caller moves the new item to its place afterwards."""
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
    drop = ";" in str(c.api(tl, "Timeline.GetStartTimecode") or "")
    end = timecode_of(int(c.api(tl, "Timeline.GetEndFrame")), fps, drop)
    now = playhead_to_end(c, tl, end)
    if not c.planning:
        need(
            now.replace(";", ":") == end.replace(";", ":"),
            "CALL_FAILED",
            f"The playhead did not move to the end of the timeline ({end}); it is at {now}.",
            "Nothing was inserted, so that no clip is cut. Check the timeline's frame rate and timecode.",
        )
    return insert()


def free_track(c: Ctx, tl: Any, start: int, length: int, skip: Any) -> int:
    """Lowest video track with nothing on it, or above it, between these frames. Adds a track if there is none."""
    count = int(c.api(tl, "Timeline.GetTrackCount", "video") or 0)
    own, top = uid(skip), 0
    for n in range(1, count + 1):
        for i in c.api(tl, "Timeline.GetItemListInTrack", "video", n) or []:
            if uid(i) != own and i.GetStart() < start + length and start < i.GetEnd():
                top = n
    if top == count:
        c.api(tl, "Timeline.AddTrack", "video")
    return top + 1


def add_transition(c: Ctx, item: Any, kind: str, category: str, **options: Any) -> Any:
    """Resolve only takes a transition with its own category ('Smooth Cut' simple, 'Glitch' fusion), and nobody knows it by heart: try the others
    too. A refused category changes nothing. Measured on 21.2."""
    order = ["audio"] if category == "audio" else list(dict.fromkeys([*([] if category == "ofx" else [category]), "simple", "fusion", "ofx"]))
    for cat in order:
        made = c.api(item, "TimelineItem.AddTransition", pick(category=cat, **options), kind=kind)
        if made:
            return made
    return None


# ---------------------------------------------------------------------- trims (Resolve 21.2.1 changed them)
def media_backed(c: Ctx, it: Any) -> bool:
    """A clip of the media pool. Titles, generators, Fusion compositions and adjustment clips are not."""
    return c.api(it, "TimelineItem.GetMediaPoolItem") is not None


def by_edges(c: Ctx, it: Any) -> bool:
    """True when this clip must be trimmed with SetStart/SetEnd: from 21.2.1 Get/SetLeftOffset and Get/SetRightOffset fail on clips
    that are not media-backed (Resolve's changelog); older Resolves only have the offsets."""
    return not media_backed(c, it) and apiflags.available(c.rt.index, c.rt.conn.version, "TimelineItem.SetStart")


def move_edge(c: Ctx, it: Any, edge: Literal["start", "end"], by: int) -> None:
    """Move one edge of a timeline clip by a number of frames: positive = later. Media clips use their handles (the offsets), the other
    clips SetStart/SetEnd, which the watchdog checks against the neighbours first."""
    if by_edges(c, it):
        if edge == "start":
            c.api(it, "TimelineItem.SetStart", int(c.api(it, "TimelineItem.GetStart")) + by)
        else:
            c.api(it, "TimelineItem.SetEnd", int(c.api(it, "TimelineItem.GetEnd")) + by)
    elif edge == "start":
        c.api(it, "TimelineItem.SetLeftOffset", float(c.api(it, "TimelineItem.GetLeftOffset") or 0) + by)
    else:
        c.api(it, "TimelineItem.SetRightOffset", float(c.api(it, "TimelineItem.GetRightOffset") or 0) - by)
