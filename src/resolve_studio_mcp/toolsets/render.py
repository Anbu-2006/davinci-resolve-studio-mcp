"""render: formats, settings, the render queue, and whole renders with a check of the finished file."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from .common import AsyncCtx, Confirm, TimelineRef, Wait, missing, pick

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffprobe(path: Path) -> dict[str, Any] | None:
    """Facts about a media file, if ffprobe is installed. Reads only the header (fast on long files)."""
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    try:
        res = subprocess.run(
            [exe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", str(path)],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
            creationflags=_FLAGS,
        )
        data = json.loads(res.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "seconds": round(float(data.get("format", {}).get("duration") or 0), 2),
        "video": video.get("codec_name"),
        "size": f"{video.get('width')}x{video.get('height')}" if video else None,
        "fps": video.get("r_frame_rate"),
        "audio": [s.get("codec_name") for s in data.get("streams", []) if s.get("codec_type") == "audio"],
    }


def file_check(job: dict[str, Any] | None) -> dict[str, Any]:
    """Is the rendered file really there?"""
    if not job:
        return {"status": "unverifiable", "reason": "the job is no longer in the queue"}
    path = Path(str(job.get("TargetDir", ""))) / str(job.get("OutputFilename", ""))
    if not path.is_file():
        return {"status": "missing", "file": str(path)}
    info = ffprobe(path)
    ok = path.stat().st_size > 0 and (info is None or info["seconds"] > 0)
    out = {"status": "verified" if ok else "suspicious", "file": str(path), "bytes": path.stat().st_size, "media": info or "ffprobe is not installed"}
    want = expected_seconds(job)
    if ok and info is not None and want is not None:
        out["expected_seconds"] = round(want, 3)
        if abs(float(info["seconds"]) - want) > max(0.15, 2 / float(job.get("FrameRate") or 24)):
            out["status"] = "mismatch"
            out["problem"] = f"The file is {info['seconds']:.2f} s long, but the job's range is {want:.2f} s."
    return out


def expected_seconds(job: dict[str, Any]) -> float | None:
    """Length of the job's range (RenderJobInfo MarkIn, MarkOut and FrameRate in the .pyi), or None if Resolve does not say."""
    try:
        a, b, fps = int(job["MarkIn"]), int(job["MarkOut"]), float(job["FrameRate"])
    except (KeyError, TypeError, ValueError):
        return None
    return (b - a + 1) / fps if fps > 0 and b >= a else None


STUCK_AFTER = 60.0  # seconds without any movement


def movement(c: Ctx, job_id: str, status: dict[str, Any]) -> float:
    """Seconds since this render last moved: progress or file size. Remembered between calls, because one call waits 45 s at most."""
    job = job_info(c, job_id) or {}
    path = Path(str(job.get("TargetDir", ""))) / str(job.get("OutputFilename", ""))
    now = (status.get("CompletionPercentage"), path.stat().st_size if path.is_file() else 0)
    seen = c.rt.jobs.setdefault(f"render {job_id}", {})
    if seen.get("last") != now:
        seen.update(last=now, t0=time.monotonic())
    return time.monotonic() - seen["t0"]


def job_info(c: Ctx, job_id: str) -> dict[str, Any] | None:
    return next((j for j in c.api(c.project, "Project.GetRenderJobList") or [] if j.get("JobId") == job_id), None)


def job_row(c: Ctx, job: dict[str, Any]) -> dict[str, Any]:
    st = c.api(c.project, "Project.GetRenderJobStatus", job.get("JobId")) or {}
    return {
        **pick(
            job_id=job.get("JobId"),
            name=job.get("RenderJobName"),
            timeline=job.get("TimelineName"),
            file=job.get("OutputFilename"),
            folder=job.get("TargetDir"),
        ),
        "status": c.json(st),
    }


@tool("render")
def get_render_info(
    c: Ctx,
    what: Literal["queue", "options", "formats", "codecs", "resolutions", "photo_presets"] = "queue",
    format: Annotated[str, Field(description="codecs, resolutions: file format such as mp4 or mov")] = "",
    codec: str = "",
    audio_only: bool = False,
) -> dict[str, Any]:
    """Render facts: the queue with job status; or options (current format, mode and presets); or the possible formats, codecs of a
    format, and resolutions."""
    p = c.project
    if what == "queue":
        return {
            "rendering": c.api(p, "Project.IsRenderingInProgress"),
            "jobs": [job_row(c, j) for j in c.api(p, "Project.GetRenderJobList") or []],
            "quick_export": c.json(c.api(p, "Project.GetRenderWithQuickExportStatus"))
            if c.supported(p, "Project", "GetRenderWithQuickExportStatus")
            else None,
        }
    if what == "options":
        return {
            "current": c.json(c.api(p, "Project.GetCurrentRenderFormatAndCodec")),
            "mode": {0: "individual_clips", 1: "single_clip"}.get(c.api(p, "Project.GetCurrentRenderMode")),
            "presets": c.api(p, "Project.GetRenderPresetList"),
            "quick_export_presets": c.api(p, "Project.GetQuickExportRenderPresets"),
        }
    if what == "formats":
        return {
            "formats": c.json(c.api(p, "Project.GetAudioRenderFormats") if audio_only else c.api(p, "Project.GetRenderFormats")),
            "note": "Use the value (file ending) as format.",
        }
    if what == "codecs":
        missing(format=format)
        return {
            "codecs": c.json(c.api(p, "Project.GetAudioRenderCodecs", format) if audio_only else c.api(p, "Project.GetRenderCodecs", format)),
            "note": "Use the value as codec.",
        }
    if what == "photo_presets":
        return {"photo_presets": c.api(p, "Project.GetPhotoQuickExportRenderPresets")}
    return {"resolutions": c.json(c.api(p, "Project.GetRenderResolutions", format or None, codec or None))}


SETTINGS_HELP = (
    "More render settings: FormatWidth, FormatHeight, FrameRate, VideoQuality (0 or bits/s or 'Best'), EncodingProfile, ExportAudio, "
    "AudioCodec, AudioSampleRate, ColorSpaceTag, GammaTag, ExportAlpha, ExportSubtitle, SubtitleFormat ..."
)


def apply_render_settings(
    c: Ctx,
    preset: str,
    format: str,
    codec: str,
    folder: str,
    file_name: str,
    mark_in: int | None,
    mark_out: int | None,
    mode: str,
    settings: dict[str, Any] | None,
) -> dict[str, Any]:
    p = c.project
    r: dict[str, Any] = {}
    if preset:
        r["preset"] = c.api(p, "Project.LoadRenderPreset", preset)
    if format or codec:
        missing(format=format, codec=codec)
        c.api(p, "Project.SetCurrentRenderFormatAndCodec", format, codec)
        r["format"] = c.json(c.api(p, "Project.GetCurrentRenderFormatAndCodec"))
    if mode:
        r["mode"] = c.put(p, "Project.SetCurrentRenderMode", {"individual_clips": 0, "single_clip": 1}[mode], getter_args=())
    values: dict[str, Any] = {**pick(TargetDir=folder or None, CustomName=file_name or None), **(settings or {})}
    if mark_in is not None or mark_out is not None:
        missing(mark_in=mark_in, mark_out=mark_out)
        values.update({"SelectAllFrames": False, "MarkIn": mark_in, "MarkOut": mark_out})
    if values:
        if values.get("TargetDir"):  # Resolve accepts a folder that does not exist and then renders nothing
            target = c.rt.safety.check_write_path(values["TargetDir"])
            if not c.planning:
                target.mkdir(parents=True, exist_ok=True)
        c.api(p, "Project.SetRenderSettings", values)
        r["settings"] = values
    return r


@tool("render", write=True)
def set_render(
    c: Ctx,
    preset: str = "",
    format: Annotated[str, Field(description="e.g. mp4, mov")] = "",
    codec: Annotated[str, Field(description="e.g. H264, ProRes422HQ")] = "",
    folder: Annotated[str, Field(description="Where files go; must be an allowed folder")] = "",
    file_name: str = "",
    mark_in: Annotated[int | None, Field(description="First timeline frame")] = None,
    mark_out: Annotated[int | None, Field(description="Last timeline frame")] = None,
    mode: Literal["", "single_clip", "individual_clips"] = "",
    settings: Annotated[dict[str, Any] | None, Field(description=SETTINGS_HELP)] = None,
) -> dict[str, Any]:
    """Set up the Deliver page without rendering: preset, format and codec, folder, file name, range. Settings stay until changed, so
    load a preset first when you want a clean start. Opens the Deliver page."""
    r = apply_render_settings(c, preset, format, codec, folder, file_name, mark_in, mark_out, mode, settings)
    need(r, "BAD_ARGUMENTS", "Nothing to change was given.")
    return {"results": r}


@tool("render", destructive=True, timeout=60)
def render_jobs(
    c: Ctx,
    action: Literal["add", "start", "stop", "delete", "delete_all", "workstations", "set_workstation"],
    job_ids: list[str] = [],  # noqa: B006
    workstation: Annotated[str, Field(description="set_workstation: a hostname from action=workstations, '*' any, '' this computer")] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """The render queue: add a job from the current settings, start some or all jobs, stop, or delete jobs; list remote rendering systems
    and send jobs to one (set_workstation). Deleting, and overwriting
    an existing file, need the user's agreement. See progress with get_render_info. render_timeline does everything in one call."""
    p = c.project
    if action == "add":
        job_id = need(c.api(p, "Project.AddRenderJob"), "CALL_FAILED", "No job was added.", "Set a folder with set_render first.")
        return {"job_id": job_id, "job": c.json(job_info(c, job_id))}
    if action == "workstations":  # Resolve 21.2.1 remote rendering
        jobs = c.api(p, "Project.GetRenderJobList") or []
        return {
            "workstations": c.api(p, "Project.GetRemoteRenderingWorkstations") or [],
            "jobs": {j["JobId"]: c.api(p, "Project.GetRenderJobRemoteWorkstation", j["JobId"]) for j in jobs if j.get("JobId")},
            "meaning": "'' = this computer, '*' = any remote system, '?' = an unknown system",
        }
    if action == "set_workstation":
        missing(job_ids=job_ids)
        known = c.api(p, "Project.GetRemoteRenderingWorkstations") or []
        need(workstation in ("", "*", *known), "NOT_FOUND", f"'{workstation}' is not a remote rendering system.", f"Use one of {known}, '*' or ''.")
        ids = {j.get("JobId") for j in c.api(p, "Project.GetRenderJobList") or []}
        need(set(job_ids) <= ids, "NOT_FOUND", f"Not in the render queue: {sorted(set(job_ids) - ids)}.", "See the queue with get_render_info.")
        c.ask("send render jobs to another computer" if workstation else "render jobs on this computer", jobs=job_ids, workstation=workstation)
        return {
            "set": {
                j: c.put(p, "Project.SetRenderJobRemoteWorkstation", j, workstation, getter="GetRenderJobRemoteWorkstation", getter_args=(j,))
                for j in job_ids
            }
        }
    if action == "stop":
        c.api(p, "Project.StopRendering")
        end = time.monotonic() + 10
        while (busy := bool(c.api(p, "Project.IsRenderingInProgress"))) and time.monotonic() < end:
            time.sleep(0.25)
        out: dict[str, Any] = {"rendering": busy, "verify": "mismatch" if busy else "verified"}
        if busy:  # measured on 21.2.0.6 after Windows ran out of memory: cancelled, but never finished
            out["next"] = "Resolve did not stop within 10 seconds. If it stays like this, ask the user to save and restart Resolve."
        return out
    jobs = c.api(p, "Project.GetRenderJobList") or []
    wanted = [j for j in jobs if not job_ids or j.get("JobId") in job_ids]
    if action == "start":
        need(wanted, "NOT_FOUND", "There are no such jobs in the queue.")
        check_overwrite(c, wanted)
        ok = c.api(p, "Project.StartRendering", [j["JobId"] for j in wanted], allow_false=True)
        return {"started": ok, "rendering": c.api(p, "Project.IsRenderingInProgress"), "next": "Ask get_render_info until it is finished."}
    c.ask("delete render jobs", jobs=[j.get("RenderJobName") or j.get("JobId") for j in (jobs if action == "delete_all" else wanted)])
    if action == "delete_all":
        c.api(p, "Project.DeleteAllRenderJobs")
    else:
        missing(job_ids=job_ids)
        for j in wanted:
            c.api(p, "Project.DeleteRenderJob", j["JobId"])
    return {"jobs_left": len(c.api(p, "Project.GetRenderJobList") or [])}


def check_overwrite(c: Ctx, jobs: list[dict[str, Any]]) -> None:
    there = [str(f) for j in jobs if j.get("OutputFilename") and (f := Path(str(j.get("TargetDir", ""))) / str(j["OutputFilename"])).is_file()]
    for j in jobs:
        if j.get("TargetDir"):
            c.rt.safety.check_write_path(j["TargetDir"])
    if there:
        c.ask("overwrite existing files", files=there)


@tool("render", destructive=True)
async def render_timeline(
    a: AsyncCtx,
    timeline: TimelineRef = "current",
    preset: Annotated[str, Field(description="Render preset, e.g. 'H.264 Master' or 'YouTube - 1080p'")] = "",
    format: str = "",
    codec: str = "",
    folder: Annotated[str, Field(description="Empty = the server's renders folder")] = "",
    file_name: str = "",
    mark_in: int | None = None,
    mark_out: int | None = None,
    settings: Annotated[dict[str, Any] | None, Field(description=SETTINGS_HELP)] = None,
    quick_export: Annotated[str, Field(description="Use this Quick Export preset instead (no queue)")] = "",
    upload: Annotated[bool, Field(description="quick_export: also upload to the preset's website (needs confirm)")] = False,
    job_id: Annotated[str, Field(description="Continue waiting for a job from an earlier call")] = "",
    wait_seconds: Wait = 20,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Render a timeline from start to finish: settings, queue, start, progress, and a check that the file is really there. A final render
    needs the user's yes, asked in the app or in a window on the computer (what the AI writes never counts). If it takes longer than
    wait_seconds the render goes on; call again with the returned job_id."""
    if not job_id:  # a new final render: licences first, then the person decides, not the AI
        from .assets import licence_gate
        from .loop import decision

        await a.run(lambda c: licence_gate(c, c.timeline(timeline)))
        if not standing_render_ok(a, await a.run(lambda c: timeline_minutes(c, timeline)), upload):
            await decision(a, "a final render", {"timeline": timeline, "preset": preset or quick_export or "current settings", "folder": folder or "the renders folder",
                                                 "file_name": file_name or "from the timeline", "upload": upload})  # fmt: skip
    return await render_steps(
        a, timeline, preset, format, codec, folder, file_name, mark_in, mark_out, settings, quick_export, upload, job_id, wait_seconds, final=True
    )


def timeline_minutes(c: Any, timeline: str) -> float:
    tl = c.timeline(timeline)
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24) or 24.0
    return (int(c.api(tl, "Timeline.GetEndFrame")) - int(c.api(tl, "Timeline.GetStartFrame"))) / fps / 60


def standing_render_ok(a: AsyncCtx, minutes: float, upload: bool) -> bool:
    """Class 3 (W.7): with the person's standing permission allow_renders, a render up to max_render_minutes needs no question.
    An upload is class 4 (network): it is asked every time."""
    cfg = a.config
    ok = cfg.allow_renders and not upload and minutes <= cfg.max_render_minutes
    if ok:
        a.rt.safety.audit(event="approval_standing", what="final render", minutes=round(minutes, 2), permission="allow_renders")
    return bool(ok)


async def render_steps(
    a: AsyncCtx,
    timeline: str,
    preset: str = "",
    format: str = "",
    codec: str = "",
    folder: str = "",
    file_name: str = "",
    mark_in: int | None = None,
    mark_out: int | None = None,
    settings: dict[str, Any] | None = None,
    quick_export: str = "",
    upload: bool = False,
    job_id: str = "",
    wait_seconds: float = 45,
    final: bool = False,
) -> dict[str, Any]:
    def begin(c: Ctx) -> dict[str, Any]:
        p = c.project
        if c.api(p, "Project.IsRenderingInProgress"):
            raise ResolveError("RESOLVE_BUSY", "Resolve is already rendering.", "Wait for it, or stop it with render_jobs action=stop.")
        tl = c.timeline(timeline)
        if final:  # a final render: no file on the timeline may forbid the project's use
            from .assets import licence_gate

            licence_gate(c, tl)
        c.open_timeline(tl)
        target = folder or str(c.rt.config.subdir("renders"))
        if quick_export:
            if upload:
                c.ask("upload the finished video to the website of the preset", preset=quick_export, timeline=tl.GetName())
            opts = pick(TargetDir=target, CustomName=file_name or None, EnableUpload=upload)
            c.rt.safety.check_write_path(target)
            res = c.api(p, "Project.RenderWithQuickExport", quick_export, opts)
            return {"quick_export": quick_export, "folder": target, "first_status": c.json(res)}
        whole = mark_in is None and mark_out is None and not {"MarkIn", "MarkOut", "SelectAllFrames"} & set(settings or {})
        # without a range: the whole timeline, also after a test render set marks (seen live on 2026-12-05: a final render was only 5 s)
        extra = {"SelectAllFrames": True, **(settings or {})} if whole else settings
        set_up = apply_render_settings(c, preset, format, codec, target, file_name, mark_in, mark_out, "single_clip", extra)
        new_id = need(
            c.api(p, "Project.AddRenderJob"),
            "CALL_FAILED",
            "Resolve did not add the render job.",
            "Check preset, format and codec with get_render_info.",
        )
        job = job_info(c, new_id)
        try:
            check_overwrite(c, [job or {}])
        except ResolveError:
            c.api(p, "Project.DeleteRenderJob", new_id, approved=True)  # only the job this call just added
            raise
        c.api(p, "Project.StartRendering", [new_id], allow_false=True)  # the returned value is not reliable
        return {"job_id": new_id, "file": (job or {}).get("OutputFilename"), "folder": target, "settings": set_up}

    out: dict[str, Any] = {"job_id": job_id} if job_id else await a.run(begin, timeout=120, write=True)
    state: dict[str, Any] = {"seen": False, "n": 0, "still": 0.0}

    def look(c: Ctx) -> tuple[bool, float | None, Any]:
        p = c.project
        if "quick_export" in out:
            st = c.json(c.api(p, "Project.GetRenderWithQuickExportStatus")) or {}
        else:
            st = c.json(c.api(p, "Project.GetRenderJobStatus", out["job_id"])) or {}
        percent = float(st.get("CompletionPercentage") or 0)
        busy = bool(c.api(p, "Project.IsRenderingInProgress"))
        state["seen"] = state["seen"] or busy
        state["n"] += 1
        # Resolve translates its status words: rely on percent, error, and on "was rendering, is not any more"
        if busy and "quick_export" not in out:
            state["still"] = movement(c, out["job_id"], st)
        if state["still"] >= STUCK_AFTER:
            return True, percent, st
        finished = percent >= 100 or bool(st.get("Error")) or (state["seen"] and not busy) or (not busy and state["n"] > 5)
        return finished, percent, st

    finished, st = await a.wait(look, wait_seconds, "Rendering")
    if state["still"] >= STUCK_AFTER:
        raise ResolveError(
            "CALL_FAILED",
            f"The render is stuck at {float(st.get('CompletionPercentage') or 0):.0f} %: nothing moved for {state['still']:.0f} seconds.",
            "Stop it with render_jobs action=stop, close other programs to free memory, and render again; if it does not stop, restart Resolve.",
            job_id=out.get("job_id"),
            stuck=True,
        )
    if not finished:
        return {**out, "finished": False, "status": st, "next": "Still rendering: call render_timeline with this job_id, or ask get_render_info."}
    if st.get("Error"):
        raise ResolveError(
            "CALL_FAILED",
            f"Rendering failed: {st['Error']}",
            "Read the message, correct the render settings, and render again.",
            job_id=out.get("job_id"),
        )
    if "quick_export" in out:
        return {**out, "finished": True, "status": st}
    check = await a.run(lambda c: file_check(job_info(c, out["job_id"])))
    if check["status"] == "missing" and float(st.get("CompletionPercentage") or 0) < 100:
        return {
            **out,
            "finished": False,
            "status": st,
            "check": check,
            "next": "Rendering did not start: call render_jobs action=start with this job_id.",
        }
    return {**out, "finished": True, "status": st, "check": check}
