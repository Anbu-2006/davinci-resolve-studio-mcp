"""Editing workflows built on the runtime. Every function runs on the worker thread as ``fn(rt, app, p)``.

Each workflow: validates its plan, returns the plan when ``dry_run`` is true (the default), otherwise executes through
``rt.invoke_sync`` (allowlist, confirm tokens, backups, audit) and reads the result back.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from . import errors as E
from .handles import _items, _walk_folders
from .routes import ASYNC_KINDS, _jsonable, fusion_op, import_op


def _ok(**kw: Any) -> dict[str, Any]:
    return {"ok": True, **kw}


def _need(cond: Any, msg: str, code: str = E.BAD_ARGUMENTS, fix: str = "") -> None:
    if not cond:
        raise E.ResolveStudioError(code, msg, fix=fix)


def _clip_handle(rt, app, ref: str) -> str:
    """Accept an mpi handle or a clip name (searched in the whole media pool)."""
    if ref.startswith("mpi:") or ref.startswith("mpi#"):
        rt.handles.get(ref, app)
        return ref
    pool = app.GetProjectManager().GetCurrentProject().GetMediaPool()
    matches = []
    for folder in _walk_folders(pool.GetRootFolder()):
        for clip in folder.GetClipList() or []:
            if clip.GetName() == ref:
                matches.append(clip)
    _need(matches, f"No media pool clip named '{ref}'.", E.NOT_FOUND, "Use find(kind='clips', query=...) to get a handle.")
    _need(len(matches) == 1, f"{len(matches)} clips are named '{ref}'; pass a handle instead.")
    return rt.handles.register(matches[0], "MediaPoolItem")


# ------------------------------------------------------------------------------------------------ rough cut
def rough_cut(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    name = p.get("name") or f"Rough cut {time.strftime('%Y-%m-%d %H%M')}"
    cuts = p.get("cuts") or []
    _need(cuts, "cuts must be a non-empty list of {clip, in, out, track?}.")
    plan = []
    for i, c in enumerate(cuts):
        _need("clip" in c and "in" in c and "out" in c, f"cut {i}: needs clip, in and out (source frames).")
        _need(int(c["out"]) > int(c["in"]) >= 0, f"cut {i}: out must be greater than in (source frames, out exclusive).")
        plan.append({"clip": _clip_handle(rt, app, str(c["clip"])), "in": int(c["in"]), "out": int(c["out"]),
                     "track": int(c.get("track", 1)), "media_type": c.get("media_type")})
    total = sum(x["out"] - x["in"] for x in plan)
    if p.get("dry_run", True):
        return _ok(dry_run=True, timeline_name=name, cuts=plan, total_frames=total,
                   next="Repeat with dry_run=false to build a NEW timeline (the source timelines are not touched).")
    created = rt.invoke_sync(app, "pool", "CreateEmptyTimeline", [name], verify=False)
    ref = created.get("result")
    _need(isinstance(ref, dict) and ref.get("handle"), f"Could not create timeline '{name}' (name already used?).",
          E.CALL_FAILED)
    tl_handle = ref["handle"]
    rt.invoke_sync(app, "project", "SetCurrentTimeline", [{"$handle": tl_handle}])
    infos = []
    for x in plan:
        info = {"mediaPoolItem": {"$handle": x["clip"]}, "startFrame": x["in"], "endFrame": x["out"] - 1,
                "trackIndex": x["track"]}
        if x["media_type"]:
            info["mediaType"] = int(x["media_type"])
        infos.append(info)
    appended = rt.invoke_sync(app, "pool", "AppendToTimeline", [infos], verify=False)
    tl, _ = rt.handles.get(tl_handle, app)
    video = tl.GetItemListInTrack("video", 1) or []
    placed = int(tl.GetEndFrame()) - int(tl.GetStartFrame())
    status = "verified" if len(appended.get("result") or []) >= len(plan) and abs(placed - total) <= len(plan) else "mismatch"
    return _ok(timeline=tl_handle, timeline_name=name, appended=len(appended.get("result") or []),
               verify={"status": status, "expected_frames": total, "timeline_frames": placed, "video_items": len(video)},
               next="export_frame(handle='timeline', frame=0) to check the first shot visually.")


# ------------------------------------------------------------------------------------------------ markers
def markers_bulk(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    target = p.get("target", "timeline")
    obj, kind = rt.handles.get(target, app)
    _need(kind in ("Timeline", "TimelineItem", "MediaPoolItem"), "target must be a timeline, timeline item or clip handle.")
    action = p.get("action", "add")
    markers = p.get("markers") or []
    existing = obj.GetMarkers() or {}
    if action == "add":
        plan = [{"frame": int(m["frame"]), "color": m.get("color", "Blue"), "name": m.get("name", ""),
                 "note": m.get("note", ""), "duration": int(m.get("duration", 1)), "custom_data": m.get("custom_data", "")}
                for m in markers]
        clashes = [m["frame"] for m in plan if m["frame"] in existing or str(m["frame"]) in existing]
        if p.get("dry_run", True):
            return _ok(dry_run=True, target=target, add=plan, existing=len(existing), frames_already_marked=clashes)
        results = []
        for m in plan:
            res = rt.invoke_sync(app, target, "AddMarker", [m["frame"], m["color"], m["name"], m["note"], m["duration"],
                                                            m["custom_data"]], verify=False)
            results.append(bool(res.get("result")))
        after = obj.GetMarkers() or {}
        missing = [m["frame"] for m in plan if m["frame"] not in after and str(m["frame"]) not in after]
        return _ok(added=sum(results), requested=len(plan),
                   verify={"status": "verified" if not missing else "silent_failure", "missing_frames": missing})
    if action == "delete":
        frames = [int(m["frame"] if isinstance(m, dict) else m) for m in markers]
        if p.get("dry_run", True):
            return _ok(dry_run=True, delete=frames, present=[f for f in frames if f in existing or str(f) in existing])
        # one confirm token + one backup for all deletions (batch_sync handles both)
        res = rt.batch_sync(app, [{"handle": target, "method": "DeleteMarkerAtFrame", "args": [f], "verify": False}
                                  for f in frames], stop_on_error=False, confirm_token=p.get("confirm_token"),
                            dry_run=False)
        after = obj.GetMarkers() or {}
        left = [f for f in frames if f in after or str(f) in after]
        return _ok(deleted=len(frames) - len(left), backup=res.get("backup"),
                   verify={"status": "verified" if not left else "silent_failure", "left": left})
    if action == "list":
        return _ok(target=target, markers=_jsonable(existing))
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be add, delete or list.")


# ------------------------------------------------------------------------------------------------ titles
def titles(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    text = p.get("text")
    _need(text, "text is required.")
    template = p.get("template", "Text+")
    plan = {"timecode": p.get("timecode"), "template": template, "text": text, "inputs": p.get("inputs") or {}}
    if p.get("dry_run", True):
        return _ok(dry_run=True, plan=plan, note="Inserts a Fusion title at the playhead on the current timeline.")
    if p.get("timecode"):
        rt.invoke_sync(app, "timeline", "SetCurrentTimecode", [p["timecode"]], verify=False)
    res = rt.invoke_sync(app, "timeline", "InsertFusionTitleIntoTimeline", [template], verify=False)
    ref = res.get("result")
    _need(isinstance(ref, dict) and ref.get("handle"), f"Could not insert Fusion title '{template}'.", E.CALL_FAILED,
          "Check the title name with capabilities(query='title'); Fusion titles are listed in the Effects Library.")
    item = ref["handle"]
    text_res = fusion_op(rt, app, {"item": item}, "set_text", {"text": text})
    extra = {}
    if plan["inputs"]:
        tool = text_res.get("tool")
        extra = fusion_op(rt, app, {"item": item}, "set_inputs", {"tool": tool, "inputs": plan["inputs"]})
    return _ok(item=item, text=text_res.get("verify"), inputs=extra.get("verify"),
               next="export_frame(handle='timeline', frame=<offset>) to check placement visually.")


# ------------------------------------------------------------------------------------------------ captions
def captions(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    mode = p.get("mode", "auto")
    if mode == "srt":
        if p.get("dry_run", True):
            return _ok(dry_run=True, plan={"import": p.get("path")})
        return import_op(rt, app, "subtitles", {"path": p["path"], "folder": p.get("folder")})
    _need(mode == "auto", "mode must be 'auto' (CreateSubtitlesFromAudio, Studio) or 'srt'.")
    settings = p.get("settings") or {}
    if p.get("dry_run", True):
        return _ok(dry_run=True, plan={"call": "Timeline.CreateSubtitlesFromAudio", "settings": settings},
                   note="Runs asynchronously; poll async_jobs(action='status', job_id=...).")
    return start_job(rt, app, "subtitles", "timeline", "CreateSubtitlesFromAudio", [settings] if settings else [])


# ------------------------------------------------------------------------------------------------ multicam
def multicam(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    action = p.get("action")
    if action == "create":
        clips = [{"$handle": _clip_handle(rt, app, c)} for c in p.get("clips", [])]
        _need(len(clips) >= 2, "create needs at least 2 clips.")
        call = ("pool", "CreateMulticamClip", [clips, p.get("options") or {}])
    elif action == "auto_align":
        items = [{"$handle": h} for h in p.get("items", [])]
        _need(len(items) >= 2, "auto_align needs at least 2 timeline item handles.")
        call = ("timeline", "AutoAlignClips", [items, p.get("options") or {}])
    elif action == "smart_switch":
        call = (p["item"], "PerformMulticamSmartSwitch", [p.get("settings") or {}])
    elif action == "flatten":
        call = (p["item"], "FlattenMulticam", [p.get("grade_option", 0)])
    else:
        raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be create, auto_align, smart_switch or flatten.")
    if p.get("dry_run", True):
        return _ok(dry_run=True, plan={"handle": call[0], "method": call[1], "args": call[2]})
    return rt.invoke_sync(app, call[0], call[1], call[2], confirm_token=p.get("confirm_token"))


# ------------------------------------------------------------------------------------------------ audio
def audio_cleanup(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    action = p.get("action")
    if action == "voice_isolation":
        state = {"isEnabled": bool(p.get("enabled", True)), "amount": int(p.get("amount", 100))}
        call = (p["item"], "SetVoiceIsolationState", [state]) if p.get("item") else \
            ("timeline", "SetVoiceIsolationState", [int(p.get("track", 1)), state])
    elif action == "normalize":
        items = [{"$handle": h} for h in p.get("items", [])]
        _need(items, "normalize needs audio timeline item handles in 'items'.")
        call = ("timeline", "NormalizeAudioLevel", [items, p.get("options") or {}])
    elif action == "analyze":
        call = (p["item"], "AnalyzeAudioLevels", [p.get("standard", "EBU R128")])
    elif action == "ripple_delete_silence":
        call = (p["item"], "RippleDeleteSilence", [p.get("options") or {}])
    elif action == "modes":
        return rt.invoke_sync(app, "timeline", "GetNormalizeAudioModes", [])
    else:
        raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be voice_isolation, normalize, analyze, "
                                                    "ripple_delete_silence or modes.")
    if p.get("dry_run", True) and action != "analyze":
        return _ok(dry_run=True, plan={"handle": call[0], "method": call[1], "args": call[2]})
    return rt.invoke_sync(app, call[0], call[1], call[2], confirm_token=p.get("confirm_token"))


# ------------------------------------------------------------------------------------------------ AI operations
AI_OPS = {
    # op: (default handle, method, kind for async status or None)
    "transcribe": ("clip", "TranscribeAudio", "transcribe"),
    "scene_cuts": ("timeline", "DetectSceneCuts", "scene_cuts"),
    "smart_reframe": ("item", "SmartReframe", "smart_reframe"),
    "subtitles": ("timeline", "CreateSubtitlesFromAudio", "subtitles"),
    "audio_classification": ("clip", "PerformAudioClassification", None),
    "intellisearch": ("clip", "AnalyzeForIntellisearch", None),
    "slate": ("clip", "AnalyzeForSlate", "slate"),
    "motion_deblur": ("clip", "RemoveMotionBlur", None),
}


JOB_AFTER = {
    "subtitles": "The return value is unreliable: check the subtitle track with state_snapshot() (subtitle items).",
    "scene_cuts": "Cuts are applied to the timeline: check item counts with state_snapshot().",
    "smart_reframe": "Check framing with export_frame(handle=<item>).",
    "transcribe": "Transcripts are used by text-based editing in Resolve; IntelliSearch can search them.",
    "slate": "AnalyzeForSlate only adds a marker; it does not read slate text. List markers with find(kind='markers').",
}


def start_job(rt, app, kind: str, handle: str, method: str, args: list[Any], confirm_token: str | None = None) -> dict[str, Any]:
    running = [k for k, j in rt.jobs.items() if j["kind"] == kind and not j.get("done")]
    if running and ASYNC_KINDS.get(kind):
        raise E.ResolveStudioError(E.RESOLVE_BUSY, f"A '{kind}' job ({running[0]}) is still running.",
                                   fix="Resolve tracks one job per kind; poll async_jobs(action='status') until done.",
                                   retryable=True)
    res = rt.invoke_sync(app, handle, method, args, confirm_token=confirm_token, verify=False)
    if isinstance(res.get("result"), str) and res["result"]:
        # 21.x AI calls may return an error string (e.g. missing Extras package) instead of False
        raise E.ResolveStudioError(E.CALL_FAILED, f"{method} returned: {res['result'][:300]}",
                                   fix="Install the needed Extras package (Resolve > Extras) or check the target.")
    if res.get("result") is False:
        raise E.ResolveStudioError(E.CALL_FAILED, f"{method} returned False.",
                                   fix="Check the target and prerequisites with guide(topic='ai').")
    job_id = f"job-{uuid.uuid4().hex[:8]}"
    getter = ASYNC_KINDS.get(kind, (None, None))[1]
    rt.jobs[job_id] = {"kind": kind, "handle": handle, "method": method, "started": time.time(),
                       "status_getter": getter, "result": res.get("result"), "after": JOB_AFTER.get(kind),
                       "done": getter is None}
    res["job_id"] = job_id
    res["poll"] = f"async_jobs(action='status', job_id='{job_id}')" if getter else "no status getter; result is final"
    return res


def ai_ops(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    op = p.get("op")
    _need(op in AI_OPS, f"op must be one of {sorted(AI_OPS)}.")
    target_kind, method, kind = AI_OPS[op]
    handle = p.get("target") or ("timeline" if target_kind == "timeline" else None)
    _need(handle, f"{op} needs target=<{target_kind} handle>.")
    args = list(p.get("args") or [])
    if op == "transcribe" and not args and p.get("speaker_detection") is not None:
        args = [bool(p["speaker_detection"])]
    if op == "slate" and not args:
        args = [{"$const": "MARKER_BLUE"}]
    if op == "motion_deblur" and not args:
        args = [{}]
    if p.get("dry_run", True):
        m = rt.index.method(rt.handles.kind_of(handle) or "", method) or {}
        return _ok(dry_run=True, plan={"handle": handle, "method": method, "args": args},
                   studio_only=m.get("studio_only"), needs_extras=m.get("needs_extras"),
                   note="AI operations can take minutes and may need Extras packages (Resolve > Extras Download Manager).")
    return start_job(rt, app, kind or op, handle, method, args, p.get("confirm_token"))


# ------------------------------------------------------------------------------------------------ social reformat
def social_reformat(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    width, height = int(p.get("width", 1080)), int(p.get("height", 1920))
    source = p.get("timeline", "timeline")
    src, _ = rt.handles.get(source, app)
    name = p.get("name") or f"{src.GetName()} {width}x{height}"
    plan = {"duplicate": source, "new_name": name, "resolution": f"{width}x{height}",
            "smart_reframe_items": bool(p.get("smart_reframe", True))}
    if p.get("dry_run", True):
        return _ok(dry_run=True, plan=plan, note="Creates a NEW timeline; the source timeline is not changed.")
    dup = rt.invoke_sync(app, source, "DuplicateTimeline", [name], verify=False)
    ref = dup.get("result")
    _need(isinstance(ref, dict) and ref.get("handle"), "DuplicateTimeline failed.", E.CALL_FAILED)
    h = ref["handle"]
    rt.invoke_sync(app, "project", "SetCurrentTimeline", [{"$handle": h}])
    # SetSettings applies keys one by one; useCustomSettings must be '1' before other timeline keys change.
    # Smart Reframe also needs the mismatch behaviour set to scale-to-crop.
    rt.invoke_sync(app, h, "SetSettings", [{"useCustomSettings": "1"}])
    settings = {"timelineResolutionWidth": str(width), "timelineResolutionHeight": str(height),
                "timelineInputResMismatchBehavior": "scaleToCrop"}
    set_res = rt.invoke_sync(app, h, "SetSettings", [settings])
    jobs = []
    if plan["smart_reframe_items"]:
        tl, _ = rt.handles.get(h, app)
        items = tl.GetItemListInTrack("video", 1) or []
        # Resolve tracks one Smart Reframe job at a time: start the first, queue the rest for the caller.
        handles = [rt.handles.register(item, "TimelineItem") for item in items]
        if handles:
            jobs.append(start_job(rt, app, "smart_reframe", handles[0], "SmartReframe", []).get("job_id"))
        pending = handles[1:]
    else:
        pending = []
    return _ok(timeline=h, name=name, settings_verify=set_res.get("verify"), smart_reframe_jobs=jobs,
               pending_items=pending,
               next=("Poll async_jobs(action='status'); when done, start the next item with "
                     "ai_ops(op='smart_reframe', target=<item>, dry_run=false). Check framing with export_frame."))


WORKFLOWS = {"rough_cut": rough_cut, "markers_bulk": markers_bulk, "titles": titles, "captions": captions,
             "multicam": multicam, "audio_cleanup": audio_cleanup, "ai_ops": ai_ops, "social_reformat": social_reformat}

__all__ = ["WORKFLOWS", "start_job", "AI_OPS", "_items"]
