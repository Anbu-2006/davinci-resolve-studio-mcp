"""Parameter types and small helpers shared by the toolsets."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import ResolveError, need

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
        le=3600,
        description="Seconds to wait for it to finish. Many AI apps stop a tool after 60 s, so keep 45 or less and ask for the status again.",
    ),
]


def missing(**values: Any) -> None:
    """Raise BAD_ARGUMENTS if a parameter this action needs was left out."""
    absent = [k for k, v in values.items() if v is None or v == "" or v == []]
    if absent:
        raise ResolveError("BAD_ARGUMENTS", f"This action needs: {', '.join(absent)}.")


def pick(**options: Any) -> dict[str, Any]:
    """Only the options that were given."""
    return {k: v for k, v in options.items() if v is not None}


class AsyncCtx:
    """For long jobs: run steps on the worker thread and report progress in between."""

    def __init__(
        self,
        run: Callable[..., Awaitable[Any]],
        progress: Callable[[float, float | None, str], Awaitable[None]],
        rt: Any,
        activate: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
        planning: bool = False,
    ) -> None:
        self.run, self._progress, self.rt, self.config, self.activate, self.planning = run, progress, rt, rt.config, activate, planning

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
    active = not idle and percent is not None and float(percent) < 100
    if active:
        job["seen"] = True
    age = time.monotonic() - job["t0"] if "t0" in job else None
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


def last_frame(out_frame: Any) -> int | None:
    """Our tools name the first frame that is NOT used; Resolve wants the last one that is. Only this function converts."""
    return None if out_frame is None else int(out_frame) - 1
