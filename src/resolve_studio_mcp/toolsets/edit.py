"""edit: timelines, tracks, timeline clips, titles, effects, scene cuts, subtitles, interchange files."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import guards, watchdogs
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import timelines, uid
from ..registry import tool
from ..serialize import page as paginate
from .common import (
    AsyncCtx,
    Color16,
    Confirm,
    ItemRef,
    ItemRefs,
    MarkerColor,
    TimelineRef,
    TrackType,
    Wait,
    add_transition,
    by_edges,
    check_track,
    end_frame,
    frame_of,
    free_track,
    import_timeline_preserving_settings,
    insert_safely,
    job_begin,
    job_started,
    job_status,
    job_wait,
    missing,
    pick,
    rate,
    settings_write,
)
from .fusion_ops import set_title_text

EXPORTS = {  # format -> (constant, file ending, what is lost; see guide topic 'interchange')
    "drt": ("EXPORT_DRT", ".drt", "Nothing: Resolve's own format."),
    "otio": ("EXPORT_OTIO", ".otio", "Source times are absolute timecodes; a wrong start time imports as an empty timeline."),
    "fcpxml": ("EXPORT_FCPXML_1_10", ".fcpxml", "Clip colors, markers, fades. Resolve writes a folder that holds Info.fcpxml."),
    "fcpxml_1_8": ("EXPORT_FCPXML_1_8", ".fcpxml", "Clip colors, markers, fades."),
    "fcpxml_1_9": ("EXPORT_FCPXML_1_9", ".fcpxml", "Clip colors, markers, fades."),
    "xml": (
        "EXPORT_FCP_7_XML",
        ".xml",
        "Markers, clip colors, some transforms. A steady speed stays (measured); a speed ramp does not arrive as one.",
    ),
    "aaf": ("EXPORT_AAF", ".aaf", "The clip speed (measured: 50 % arrived as 100 %), clip colors, transforms."),
    "edl": ("EXPORT_EDL", ".edl", "Markers, and everything except one video track, dissolves and a steady speed."),
    "ale": ("EXPORT_ALE", ".ale", "A list of clips, not an edit."),
    "ale_cdl": ("EXPORT_ALE_CDL", ".ale", "A list of clips with CDL values, not an edit."),
    "csv": ("EXPORT_TEXT_CSV", ".csv", "A list, not an edit."),
    "tab": ("EXPORT_TEXT_TAB", ".txt", "A list, not an edit."),
    "hdr10_a": ("EXPORT_HDR_10_PROFILE_A", ".xml", "HDR10+ metadata only."),
    "hdr10_b": ("EXPORT_HDR_10_PROFILE_B", ".xml", "HDR10+ metadata only."),
    "dolby_vision_2_9": ("EXPORT_DOLBY_VISION_VER_2_9", ".xml", "Dolby Vision metadata only."),
    "dolby_vision_4_0": ("EXPORT_DOLBY_VISION_VER_4_0", ".xml", "Dolby Vision metadata only."),
    "dolby_vision_5_1": ("EXPORT_DOLBY_VISION_VER_5_1", ".xml", "Dolby Vision metadata only."),
}
SUBTYPES = {
    "": "EXPORT_NONE",
    "new": "EXPORT_AAF_NEW",
    "existing": "EXPORT_AAF_EXISTING",
    "cdl": "EXPORT_CDL",
    "sdl": "EXPORT_SDL",
    "missing_clips": "EXPORT_MISSING_CLIPS",
    "none": "EXPORT_NONE",
}


@tool("edit")
def list_timelines(c: Ctx) -> dict[str, Any]:
    """All timelines of the open project with handles, and which one is open."""
    p = c.project
    current = c.api(p, "Project.GetCurrentTimeline")
    count = c.api(p, "Project.GetTimelineCount")
    rows = [c.ref(c.api(p, "Project.GetTimelineByIndex", i), "Timeline") for i in range(1, int(count or 0) + 1)]
    return {"current": c.ref(current, "Timeline"), "timelines": [r for r in rows if r]}


NOT_OPEN = (
    "enabled is null: Resolve 21.2 reads every track of a timeline that is not open as off (quirk track-enabled-not-open). "
    "Open it (manage_timeline action=switch) to read it."
)


def is_open(c: Ctx, tl: Any) -> bool:
    current = c.api(c.project, "Project.GetCurrentTimeline")
    return current is not None and uid(current) == uid(tl)


def track_summary(c: Ctx, tl: Any, kinds: list[str], items: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    readable = is_open(c, tl)  # GetIsTrackEnabled answers False for every track of a timeline that is not open (measured on 21.2.0.6)
    for tt in kinds:
        tracks = []
        for i in range(1, int(c.api(tl, "Timeline.GetTrackCount", tt) or 0) + 1):
            clips = c.api(tl, "Timeline.GetItemListInTrack", tt, i) or []
            row = {
                "index": i,
                "name": c.api(tl, "Timeline.GetTrackName", tt, i),
                "enabled": c.api(tl, "Timeline.GetIsTrackEnabled", tt, i) if readable else None,
                "locked": c.api(tl, "Timeline.GetIsTrackLocked", tt, i),
                "clips": len(clips),
            }
            if tt == "audio":
                row["format"] = c.api(tl, "Timeline.GetTrackSubType", tt, i)
            if items:
                row["items"] = [item_row(c, it) for it in clips[:200]]
            tracks.append(row)
        out[tt] = tracks
    return out


def item_row(c: Ctx, it: Any) -> dict[str, Any]:
    return {**(c.ref(it, "TimelineItem") or {}), "start": c.api(it, "TimelineItem.GetStart"), "end": c.api(it, "TimelineItem.GetEnd")}


@tool("edit")
def get_timeline(
    c: Ctx,
    timeline: TimelineRef = "current",
    include_items: bool = True,
    track_type: Literal["", "video", "audio", "subtitle"] = "",
    settings_contain: Annotated[str, Field(description=("Also return timeline settings whose name contains this text; '*' = all"))] = "",
) -> dict[str, Any]:
    """One timeline: tracks, clips with handles and frame positions, start timecode, marks and, if asked, settings."""
    tl = c.timeline(timeline)
    out = {
        **(c.ref(tl, "Timeline") or {}),
        "start_frame": c.api(tl, "Timeline.GetStartFrame"),
        "end_frame": c.api(tl, "Timeline.GetEndFrame"),
        "start_timecode": c.api(tl, "Timeline.GetStartTimecode"),
        "marks": c.json(c.api(tl, "Timeline.GetMarkInOut")),
        "unique_id": c.api(tl, "Timeline.GetUniqueId"),
        "media_pool_item": c.ref(c.api(tl, "Timeline.GetMediaPoolItem"), "MediaPoolItem"),
        "tracks": track_summary(c, tl, [track_type] if track_type else ["video", "audio", "subtitle"], include_items),
    }
    if not is_open(c, tl):
        out["tracks_note"] = NOT_OPEN
    if c.supported(tl, "Timeline", "GetIsEnabled"):
        out["enabled"] = c.api(tl, "Timeline.GetIsEnabled")
    if settings_contain:
        key = "" if settings_contain == "*" else settings_contain.lower()
        out["settings"] = c.json({k: v for k, v in (c.api(tl, "Timeline.GetSettings") or {}).items() if key in k.lower()})
        out["output_blanking"] = c.json(c.api(tl, "Timeline.GetOutputBlanking"))
    return out


@tool("edit", destructive=True)
def manage_timeline(
    c: Ctx,
    action: Literal[
        "create",
        "create_from_clips",
        "duplicate",
        "rename",
        "delete",
        "switch",
        "enable",
        "disable",
        "set_start_timecode",
        "set_settings",
        "set_output_blanking",
        "convert_to_stereo",
        "set_marks",
        "clear_marks",
    ],
    timeline: TimelineRef = "current",
    name: str = "",
    timecode: str = "",
    clips: Annotated[list[dict[str, Any]], Field(description="create_from_clips: [{clip, in_frame?, out_frame?, record_frame?}]")] = [],  # noqa: B006
    settings: Annotated[
        dict[str, Any] | None,
        Field(description=("set_settings: {name: value}; useCustomSettings is switched on for you. set_output_blanking: {Top, Bottom, Left, Right}")),
    ] = None,
    mark_in: int | None = None,
    mark_out: int | None = None,
    mark_type: Literal["all", "video", "audio"] = "all",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Create, duplicate, rename, delete, open, enable or disable a timeline; change its settings, start timecode, blanking or in/out
    marks. Deleting and convert_to_stereo need the user's agreement. After a duplicate the original stays the open timeline; open the
    copy with action=switch."""
    if action in ("create", "create_from_clips"):
        missing(name=name)
        need(all(t.GetName() != name for t in timelines(c.project)), "BAD_ARGUMENTS", f"A timeline named '{name}' already exists.")
        if action == "create":
            tl = c.api(c.pool, "MediaPool.CreateEmptyTimeline", name, timecode or None)
        else:
            missing(clips=clips)
            infos = [
                pick(
                    mediaPoolItem=c.clip(i["clip"]),
                    startFrame=i.get("in_frame"),
                    endFrame=end_frame(i.get("out_frame")),
                    recordFrame=i.get("record_frame"),
                )
                for i in clips
            ]
            # Resolve only finds clips that are in the open bin
            c.api(c.pool, "MediaPool.SetCurrentFolder", c.api(infos[0]["mediaPoolItem"], "MediaPoolItem.GetParentFolder"))
            tl = c.api(c.pool, "MediaPool.CreateTimelineFromClips", name, infos)
        return {
            "timeline": c.ref(need(tl, "CALL_FAILED", f"Resolve did not create '{name}'."), "Timeline"),
            "tracks": track_summary(c, tl, ["video", "audio"], False),
        }
    tl = c.timeline(timeline)
    if action == "switch":
        c.open_timeline(tl)
        return {"current": c.ref(c.timeline(), "Timeline")}
    if action == "duplicate":
        missing(name=name)
        dup = need(
            c.api(tl, "Timeline.DuplicateTimeline", name), "CALL_FAILED", "The timeline was not duplicated.", "Choose a name that is not in use."
        )
        metadata = watchdogs.copy_timeline_metadata(c, tl, dup)  # a scripted copy leaves out what the Media page copy keeps
        c.open_timeline(tl)  # Resolve opens the copy; this call was about the original
        return {"timeline": c.ref(dup, "Timeline"), "current": c.ref(tl, "Timeline"), "metadata": metadata}
    if action == "delete":
        c.ask("delete a timeline", timeline=tl.GetName())
        label = tl.GetName()
        c.api(c.pool, "MediaPool.DeleteTimelines", [tl])
        return {"deleted": label, "still_there": any(t.GetName() == label for t in timelines(c.project))}
    if action == "convert_to_stereo":
        c.ask("convert every audio track of a timeline to stereo", timeline=tl.GetName())
        return {"converted": c.api(tl, "Timeline.ConvertTimelineToStereo")}
    if action == "rename":
        missing(name=name)
        return {"verify": c.put(tl, "Timeline.SetName", name)}
    if action in ("enable", "disable"):
        done = c.put(tl, "Timeline.SetIsEnabled", action == "enable")
        now = c.api(c.project, "Project.GetCurrentTimeline")
        return {"verify": done, "open_timeline": c.ref(now, "Timeline") if now is not None else "none: open one with action=switch"}
    if action == "set_start_timecode":
        missing(timecode=timecode)
        return {"verify": c.put(tl, "Timeline.SetStartTimecode", timecode)}
    if action == "set_output_blanking":
        missing(settings=settings)
        return {"verify": c.put(tl, "Timeline.SetOutputBlanking", settings)}
    if action == "set_settings":
        missing(settings=settings)
        return {"results": settings_write(c, tl, "Timeline", {"useCustomSettings": "1", **(settings or {})}, first="useCustomSettings")}
    if action == "set_marks":
        missing(mark_in=mark_in, mark_out=mark_out)
        c.api(tl, "Timeline.SetMarkInOut", mark_in, mark_out, mark_type)
    else:
        c.api(tl, "Timeline.ClearMarkInOut", mark_type)
    return {"marks": c.json(c.api(tl, "Timeline.GetMarkInOut"))}


@tool("edit", write=True, timeout=180, session=True)
def append_clips(
    c: Ctx,
    clips: Annotated[
        list[dict[str, Any]],
        Field(
            description=(
                "In order: [{clip, in_frame?, out_frame?, track?, record_frame?, media?: 'video'|'audio'}]. in_frame and out_frame are source "
                "frames; out_frame is the first frame NOT used. record_frame places the clip at a timeline frame; without it clips follow each other."
            )
        ),
    ],
    timeline: TimelineRef = "current",
    new_timeline: Annotated[str, Field(description="Make a new timeline with this name and fill it (a rough cut)")] = "",
) -> dict[str, Any]:
    """Put clips, or parts of clips, on a timeline. With new_timeline it builds a rough cut and leaves your other timelines alone.
    Checks how many clips and frames really arrived."""
    missing(clips=clips)
    infos: list[dict[str, Any]] = []
    spans: list[tuple[Any, int]] = []  # (clip, source frames) to compare with what arrives
    for n, i in enumerate(clips):
        need("clip" in i, "BAD_ARGUMENTS", f"Entry {n} has no clip.")
        a, b = i.get("in_frame"), i.get("out_frame")
        need((a is None) == (b is None), "BAD_ARGUMENTS", f"Entry {n}: give both in_frame and out_frame, or neither.")
        if a is not None:
            need(0 <= int(a) < int(b), "BAD_ARGUMENTS", f"Entry {n}: out_frame must be greater than in_frame.")
            spans.append((c.clip(i["clip"]), int(b) - int(a)))
        infos.append(
            pick(
                mediaPoolItem=c.clip(i["clip"]),
                startFrame=None if a is None else int(a),
                endFrame=end_frame(b),
                trackIndex=i.get("track"),
                recordFrame=i.get("record_frame"),
                mediaType={"video": 1, "audio": 2}.get(i.get("media", "")),
            )
        )
    if new_timeline:
        need(all(t.GetName() != new_timeline for t in timelines(c.project)), "BAD_ARGUMENTS", f"A timeline named '{new_timeline}' already exists.")
        tl = need(c.api(c.pool, "MediaPool.CreateEmptyTimeline", new_timeline), "CALL_FAILED", f"Resolve did not create '{new_timeline}'.")
    else:
        tl = c.timeline(timeline)
    for i in clips if not new_timeline else []:
        check_track(c, tl, "audio" if i.get("media") == "audio" else "video", i.get("track"))
    c.open_timeline(tl)
    if new_timeline:
        c.use_timeline(tl)

    def frames() -> int:
        return sum(
            int(c.api(x, "TimelineItem.GetDuration"))
            for k in range(1, int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) + 1)
            for x in c.api(tl, "Timeline.GetItemListInTrack", "video", k) or []
        )

    before = frames()
    placed = [p for p in c.api(c.pool, "MediaPool.AppendToTimeline", infos) or [] if p is not None]
    added = frames() - before
    has_video = all(i.get("media") != "audio" for i in clips)
    ranges_known = all(i.get("in_frame") is not None for i in clips)
    # in_frame and out_frame are source frames: a 30 fps clip on a 24 fps timeline arrives with 24 frames per 30 (measured on 21.2.0.6)
    fps = rate(c, tl)[0]
    expected = 0
    for clip, n in spans:
        try:
            own = float(c.api(clip, "MediaPoolItem.GetClipProperty", "FPS") or 0)
        except (TypeError, ValueError):
            own = 0.0
        expected += round(n * fps / own) if own > 0 else n
    ok = bool(placed) and (not ranges_known or not has_video or abs(added - expected) <= len(spans))  # one frame of rounding per clip
    return {
        "timeline": c.ref(tl, "Timeline"),
        "placed": c.refs(placed, "TimelineItem")[:200],
        "asked_for": len(clips),
        "frames_expected": expected if ranges_known else None,
        "frames_added": added,
        "verify": "verified" if ok else "mismatch",
    }


@tool("edit", destructive=True, session=True)
def manage_tracks(
    c: Ctx,
    action: Literal["add", "delete", "rename", "lock", "unlock", "enable", "disable"],
    track_type: TrackType,
    index: int = 0,
    name: str = "",
    audio_format: Annotated[str, Field(description="add audio: mono, stereo, 5.1, 7.1, adaptive1 … adaptive36")] = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Add, delete, rename, lock, unlock, enable or disable tracks. Deleting a track (and its clips) needs the user's agreement."""
    tl = c.timeline(timeline)
    if action == "add":
        c.api(tl, "Timeline.AddTrack", track_type, audio_format or None)
        index = int(c.api(tl, "Timeline.GetTrackCount", track_type))
        if name:
            c.api(tl, "Timeline.SetTrackName", track_type, index, name)
    else:
        need(1 <= index <= int(c.api(tl, "Timeline.GetTrackCount", track_type) or 0), "NOT_FOUND", f"There is no {track_type} track {index}.")
    if action == "delete":
        c.ask(
            "delete a track and its clips",
            track=f"{track_type} {index}",
            clips=len(c.api(tl, "Timeline.GetItemListInTrack", track_type, index) or []),
        )
        c.api(tl, "Timeline.DeleteTrack", track_type, index)
    elif action == "rename":
        missing(name=name)
        c.api(tl, "Timeline.SetTrackName", track_type, index, name)
    elif action in ("lock", "unlock"):
        c.api(tl, "Timeline.SetTrackLock", track_type, index, action == "lock")
    elif action in ("enable", "disable"):
        c.api(tl, "Timeline.SetTrackEnable", track_type, index, action == "enable")
    return {"action": action, "tracks": track_summary(c, tl, [track_type], False)[track_type]}


@tool("edit")
def get_item(
    c: Ctx,
    item: ItemRef = "current",
    include: Annotated[
        list[Literal["properties", "timing", "speed", "fades", "effects", "flags", "takes", "audio", "cache", "stereo", "linked"]],
        Field(description="What to read"),
    ] = ["timing", "properties"],  # noqa: B006
) -> dict[str, Any]:
    """Everything about one timeline clip: position, Inspector properties (zoom, pan, crop, opacity...), speed, fades, effects, takes."""
    it = c.item(item)
    out: dict[str, Any] = {
        **(c.ref(it, "TimelineItem") or {}),
        "unique_id": c.api(it, "TimelineItem.GetUniqueId"),
        "track": c.api(it, "TimelineItem.GetTrackTypeAndIndex"),
        "enabled": c.api(it, "TimelineItem.GetClipEnabled"),
        "media": c.ref(c.api(it, "TimelineItem.GetMediaPoolItem"), "MediaPoolItem"),
    }
    if c.supported(it, "TimelineItem", "GetType"):
        out["type"] = c.api(it, "TimelineItem.GetType")
    if "timing" in include:
        out["timing"] = {
            **item_row(c, it),
            "duration": c.api(it, "TimelineItem.GetDuration"),
            "left_handle": c.api(it, "TimelineItem.GetLeftOffset"),
            "right_handle": c.api(it, "TimelineItem.GetRightOffset"),
            "source_start": c.api(it, "TimelineItem.GetSourceStartFrame"),
            "source_end": c.api(it, "TimelineItem.GetSourceEndFrame"),
            "source_start_time": c.api(it, "TimelineItem.GetSourceStartTime"),
            "source_end_time": c.api(it, "TimelineItem.GetSourceEndTime"),
        }
        if c.supported(it, "TimelineItem", "GetPosition"):
            out["timing"]["position"] = c.json(c.api(it, "TimelineItem.GetPosition"))
    if "properties" in include:
        out["properties"] = c.json(c.api(it, "TimelineItem.GetProperties"))
    if "speed" in include:
        out["speed"] = c.json(c.api(it, "TimelineItem.GetSpeed"))
    if "fades" in include:
        out["fades"] = c.json(c.api(it, "TimelineItem.GetFades"))
    if "effects" in include:
        out["effects"] = effect_rows(c, it, "TimelineItem")
    if "flags" in include:
        out["flags"], out["clip_color"] = c.api(it, "TimelineItem.GetFlagList"), c.api(it, "TimelineItem.GetClipColor")
    if "takes" in include:
        n = int(c.api(it, "TimelineItem.GetTakesCount") or 0)
        out["takes"] = {
            "selected": c.api(it, "TimelineItem.GetSelectedTakeIndex"),
            "list": [c.json(c.api(it, "TimelineItem.GetTakeByIndex", i), "MediaPoolItem") for i in range(1, n + 1)],
        }
    if "audio" in include:
        out["audio"] = {
            "channel_mapping": c.api(it, "TimelineItem.GetSourceAudioChannelMapping"),
            "voice_isolation": c.json(c.api(it, "TimelineItem.GetVoiceIsolationState")),
        }
    if "cache" in include:
        out["cache"] = {
            "color": c.api(it, "TimelineItem.GetIsColorOutputCacheEnabled"),
            "fusion": c.api(it, "TimelineItem.GetIsFusionOutputCacheEnabled"),
        }
        out["output_blanking"] = {
            "values": c.json(c.api(it, "TimelineItem.GetOutputBlanking")),
            "use_timeline": c.api(it, "TimelineItem.GetUseTimelineForOutputBlanking"),
        }
    if "stereo" in include:
        out["stereo"] = {
            "convergence": c.json(c.api(it, "TimelineItem.GetStereoConvergenceValues")),
            "left": c.json(c.api(it, "TimelineItem.GetStereoLeftFloatingWindowParams")),
            "right": c.json(c.api(it, "TimelineItem.GetStereoRightFloatingWindowParams")),
        }
    if "linked" in include:
        out["linked"] = c.refs(c.api(it, "TimelineItem.GetLinkedItems"), "TimelineItem")
    return out


ENUM_PROPERTIES = {
    "CompositeMode": "COMPOSITE_",
    "DynamicZoomEase": "DYNAMIC_ZOOM_EASE_",
    "RetimeProcess": "RETIME_",
    "MotionEstimation": "MOTION_EST_",
    "Scaling": "SCALE_",
    "ResizeFilter": "RESIZE_FILTER_",
    "AudioDialogueLevelerMode": "DIALOGUE_LEVELER_MODE_",
}


@tool("edit", write=True, session=True)
def set_item(
    c: Ctx,
    items: ItemRefs,
    name: str = "",
    enabled: bool | None = None,
    properties: Annotated[
        dict[str, Any] | None,
        Field(
            description=(
                "Inspector values, e.g. {ZoomX: 1.2, ZoomY: 1.2, Pan: 100, Tilt: 0, RotationAngle: 5, CropLeft: 50, Opacity: 80, CompositeMode: "
                "'screen', AudioVolume: -6}. Names as in get_item. All are applied, or none."
            )
        ),
    ] = None,
    speed_percent: Annotated[float | None, Field(description="100 = normal, 50 = half speed, 0 = freeze frame")] = None,
    speed_options: Annotated[dict[str, Any] | None, Field(description="{PitchCorrection, StretchKeyframesToFit, RippleTimeline}")] = None,
    fade_in: Annotated[int | None, Field(description="Frames")] = None,
    fade_out: Annotated[int | None, Field(description="Frames")] = None,
    trim_start: Annotated[float | None, Field(description="New left handle in frames: larger cuts more from the start")] = None,
    trim_end: Annotated[float | None, Field(description="New right handle in frames: larger cuts more from the end")] = None,
    start_frame: Annotated[float | None, Field(description="Move the clip to this timeline frame")] = None,
    start_edge: Annotated[
        float | None, Field(description="Trim: put the start edge on this timeline frame (21.2.1); never into the clip before")
    ] = None,
    end_edge: Annotated[float | None, Field(description="Trim: put the end edge on this timeline frame (21.2.1); never into the clip after")] = None,
    track: Annotated[int | None, Field(description="Move the clip to this track number")] = None,
    clip_color: Annotated[Color16 | None, Field(description="'' removes the color")] = None,
    add_flags: list[MarkerColor] = [],
    clear_flags: bool = False,  # noqa: B006
    color_cache: bool | None = None,
    fusion_cache: Literal["", "auto", "on", "off"] = "",
    output_blanking: Annotated[dict[str, int] | None, Field(description="{Top, Bottom, Left, Right} in pixels; {} = follow the timeline")] = None,
    burn_in_preset: str = "",
) -> dict[str, Any]:
    """Change timeline clips: on/off, name, zoom, position, crop, opacity, blend mode, speed, fades, trims, track and position, color,
    flags, cache. Everything is read back. On clips with keyframes the keyframes win: check with export_frame."""
    out = []
    for it in c.items(items):
        r: dict[str, Any] = {}
        if name:
            r["name"] = c.put(it, "TimelineItem.SetName", name)
        if enabled is not None:
            r["enabled"] = c.put(it, "TimelineItem.SetClipEnabled", enabled)
        if properties:
            values = {k: c.enum(v, ENUM_PROPERTIES[k]) if k in ENUM_PROPERTIES and isinstance(v, str) else c.consts(v) for k, v in properties.items()}
            r["properties"] = c.put(it, "TimelineItem.SetProperties", values)
        if speed_percent is not None:
            r["speed"] = c.put(it, "TimelineItem.SetSpeed", {"Percentage": speed_percent, **(speed_options or {})})
        if fade_in is not None or fade_out is not None:
            r["fades"] = c.put(it, "TimelineItem.SetFades", pick(FadeIn=fade_in, FadeOut=fade_out))
        if (trim_start is not None or trim_end is not None) and by_edges(c, it):
            need(False, "BAD_ARGUMENTS", "Titles, generators, Fusion clips and adjustment clips have no handles in this Resolve.",
                 "Use start_edge or end_edge (timeline frames) instead of trim_start/trim_end.")  # fmt: skip
        if trim_start is not None:
            r["trim_start"] = c.put(it, "TimelineItem.SetLeftOffset", trim_start, getter_args=())
        if trim_end is not None:
            r["trim_end"] = c.put(it, "TimelineItem.SetRightOffset", trim_end, getter_args=())
        if start_edge is not None:  # the watchdog checks the neighbours on the track before Resolve is asked
            r["start_edge"] = c.put(it, "TimelineItem.SetStart", start_edge, getter_args=())
        if end_edge is not None:
            r["end_edge"] = c.put(it, "TimelineItem.SetEnd", end_edge, getter_args=())
        if track is not None:
            check_track(c, c.timeline(), str(c.api(it, "TimelineItem.GetTrackTypeAndIndex")[0]), track)
        if start_frame is not None or track is not None:
            r["position"] = c.put(it, "TimelineItem.SetPosition", pick(startFrame=start_frame, trackIndex=track), getter_args=())
        if clip_color:
            r["clip_color"] = c.put(it, "TimelineItem.SetClipColor", clip_color)
        elif clip_color == "":
            c.api(it, "TimelineItem.ClearClipColor")
            r["clip_color"] = {"now": c.api(it, "TimelineItem.GetClipColor")}
        if clear_flags:
            c.api(it, "TimelineItem.ClearFlags", "All")
        for color in add_flags:
            c.api(it, "TimelineItem.AddFlag", color)
        if clear_flags or add_flags:
            r["flags"] = c.api(it, "TimelineItem.GetFlagList")
        if color_cache is not None:
            r["color_cache"] = c.put(it, "TimelineItem.SetColorOutputCache", color_cache, getter="GetIsColorOutputCacheEnabled", getter_args=())
        if fusion_cache:
            r["fusion_cache"] = c.put(it, "TimelineItem.SetFusionOutputCache", fusion_cache, getter="GetIsFusionOutputCacheEnabled", getter_args=())
        if output_blanking is not None:
            c.api(it, "TimelineItem.SetUseTimelineForOutputBlanking", not output_blanking)
            r["output_blanking"] = c.put(it, "TimelineItem.SetOutputBlanking", output_blanking) if output_blanking else {"use_timeline": True}
        if burn_in_preset:
            r["burn_in"] = {"loaded": c.api(it, "TimelineItem.LoadBurnInPreset", burn_in_preset)}
        need(r, "BAD_ARGUMENTS", "Nothing to change was given.")
        out.append({**(c.ref(it, "TimelineItem") or {}), "results": r})
    return {"items": out}


@tool("edit", destructive=True, timeout=180)
def arrange_items(
    c: Ctx,
    action: Literal[
        "delete",
        "ripple_delete",
        "delete_gaps",
        "link",
        "unlink",
        "move",
        "compound_clip",
        "decompose",
        "fusion_clip",
        "copy_attributes",
        "auto_align",
        "add_take",
        "select_take",
        "delete_take",
        "finalize_take",
        "update_sidecar",
        "flatten_multicam",
        "multicam_smart_switch",
    ],
    items: ItemRefs = [],  # noqa: B006
    targets: Annotated[list[str], Field(description="copy_attributes: clips that receive the attributes")] = [],  # noqa: B006
    start_frame: float | None = None,
    track: int | None = None,
    move_linked: bool = True,
    name: str = "",
    clip: Annotated[str, Field(description="add_take: media pool clip")] = "",
    in_frame: int | None = None,
    out_frame: int | None = None,
    take: Annotated[int, Field(description="Take number, from 1")] = 0,
    options: Annotated[
        dict[str, Any] | None,
        Field(
            description=(
                "copy_attributes: on/off values, e.g. {allVideoAttributes: true} or {opacity: true, colorCorrection: true}; auto_align: {by: waveform|timecode}; multicam: SmartSwitchSettings; "
                "flatten_multicam: {grade: copy_grade|retain_grade_from_angle}; decompose: {linked: true} also decomposes linked items"
            )
        ),
    ] = None,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Arrange timeline clips: delete (with or without closing the gap), close all gaps, link, unlink, move a group, make compound or
    Fusion clips, decompose compound clips in place, paste attributes, align by sound or timecode, takes, multicam. Deleting actions need the user's agreement.
    Resolve has no script command for the razor: to split, append the same source range twice and trim both with set_item."""
    tl = c.timeline()
    opts = options or {}
    if action == "delete_gaps":
        c.ask("close every gap on the timeline (clips move)", timeline=tl.GetName())
        return {"closed": c.api(tl, "Timeline.DeleteGaps")}
    missing(items=items)
    its = c.items(items)
    labels = [c.api(i, "TimelineItem.GetName") for i in its]
    one = its[0]
    if action in ("delete", "ripple_delete"):
        c.ask("delete clips from the timeline", clips=labels, close_gap=action == "ripple_delete")
        gone = [c.api(i, "TimelineItem.GetUniqueId") for i in its]
        c.api(c.app, "Resolve.OpenPage", "edit")  # DeleteClips is only reliable on the Edit page
        if not c.api(tl, "Timeline.DeleteClips", its, action == "ripple_delete", allow_false=True):
            c.api(tl, "Timeline.DeleteClips", its, action == "ripple_delete")  # the first try can fail right after a page change
        left = [u for _, _, i in all_items(c, tl) if (u := c.api(i, "TimelineItem.GetUniqueId")) in gone]
        return {"deleted": labels, "verify": "verified" if not left else "silent_failure"}
    if action in ("link", "unlink"):
        c.api(tl, "Timeline.SetClipsLinked", its, action == "link")
        return {"linked": {n: len(c.api(i, "TimelineItem.GetLinkedItems") or []) for n, i in zip(labels, its)}}
    if action == "move":
        need(start_frame is not None or track is not None, "BAD_ARGUMENTS", "Give start_frame or track.")
        check_track(c, tl, str(c.api(one, "TimelineItem.GetTrackTypeAndIndex")[0]), track)
        c.api(tl, "Timeline.MoveItems", its, pick(startFrame=start_frame, trackIndex=track), move_linked)
        return {"now": [item_row(c, i) for i in its]}
    if action == "compound_clip":
        made = c.api(tl, "Timeline.CreateCompoundClip", its, {"name": name} if name else None)
        return {"clip": c.ref(need(made, "CALL_FAILED", "The compound clip was not created."), "TimelineItem")}
    if action == "decompose":  # TimelineItem.DecomposeInPlace, Resolve 21.2.1: the compound clip is replaced by the clips inside it
        c.ask("decompose compound clips in place", clips=labels, linked_too=bool(opts.get("linked")))
        gone = [c.api(i, "TimelineItem.GetUniqueId") for i in its]
        for i in its:
            c.api(i, "TimelineItem.DecomposeInPlace", bool(opts.get("linked")))
        left = [u for _, _, i in all_items(c, tl) if (u := c.api(i, "TimelineItem.GetUniqueId")) in gone]
        return {"decomposed": labels, "verify": "verified" if not left else "silent_failure"}
    if action == "fusion_clip":
        return {"clip": c.ref(need(c.api(tl, "Timeline.CreateFusionClip", its), "CALL_FAILED", "The Fusion clip was not created."), "TimelineItem")}
    if action == "copy_attributes":
        missing(targets=targets, options=options)
        # Resolve can say yes to wrong options and copy nothing (measured on 21.2.0.6), so they are checked here
        known = {f["name"] for f in c.rt.index.typed_dicts.get("CopyAttributesOptions", {}).get("fields", [])}
        wrong = [k for k in opts if known and k not in known]
        need(not wrong, "BAD_ARGUMENTS", f"Unknown options: {wrong}.", f"Use some of: {', '.join(sorted(known))}.")
        nested = [k for k, v in opts.items() if k != "keyframeTiming" and not isinstance(v, bool)]
        need(not nested, "BAD_ARGUMENTS", f"These options must be true or false: {nested}.", "Example: {opacity: true, colorCorrection: true}.")
        need(
            any(v is True for v in opts.values()), "BAD_ARGUMENTS", "No option is on, so nothing would be copied.", "Set at least one option to true."
        )
        goal, page = c.items(targets), c.api(c.app, "Resolve.GetCurrentPage")
        if page != "edit":  # on the Color page Resolve refuses (measured on 21.2.0.6)
            c.api(c.app, "Resolve.OpenPage", "edit")
        try:
            return {"copied": c.api(one, "TimelineItem.CopyAttributes", goal, c.consts(opts)), "from": labels[0]}
        finally:
            if page and page != "edit":
                c.api(c.app, "Resolve.OpenPage", page)
    if action == "auto_align":
        by = c.enum(str(opts.get("by", "waveform")), "AUTO_ALIGN_CLIPS_USING_")
        return {"aligned": c.api(tl, "Timeline.AutoAlignClips", its, {"SyncUsing": by}), "now": [item_row(c, i) for i in its]}
    if action == "add_take":
        missing(clip=clip)
        c.api(one, "TimelineItem.AddTake", c.clip(clip), in_frame, out_frame)
    elif action == "select_take":
        missing(take=take)
        c.api(one, "TimelineItem.SelectTakeByIndex", take)
    elif action == "delete_take":
        missing(take=take)
        c.ask("delete a take", clip=labels[0], take=take)
        c.api(one, "TimelineItem.DeleteTakeByIndex", take)
    elif action == "finalize_take":
        c.ask("keep only the selected take", clip=labels[0])
        c.api(one, "TimelineItem.FinalizeTake")
    elif action == "update_sidecar":
        return {"updated": c.api(one, "TimelineItem.UpdateSidecar")}
    elif action == "flatten_multicam":
        c.ask("flatten multicam clips (the other angles can no longer be picked)", clips=labels)
        grade = c.enum(str(opts.get("grade", "copy_grade")), "FLATTEN_MULTICAM_")
        return {"flattened": [c.api(i, "TimelineItem.FlattenMulticam", grade) for i in its]}
    else:
        return {"switched": c.api(one, "TimelineItem.PerformMulticamSmartSwitch", c.consts(opts))}
    return {"takes": c.api(one, "TimelineItem.GetTakesCount"), "selected": c.api(one, "TimelineItem.GetSelectedTakeIndex")}


def all_items(c: Ctx, tl: Any) -> list[tuple[str, int, Any]]:
    return [
        (tt, i, it)
        for tt in ("video", "audio", "subtitle")
        for i in range(1, int(c.api(tl, "Timeline.GetTrackCount", tt) or 0) + 1)
        for it in c.api(tl, "Timeline.GetItemListInTrack", tt, i) or []
    ]


@tool("edit", write=True, session=True)
def insert_element(
    c: Ctx,
    kind: Literal["title", "fusion_title", "generator", "fusion_generator", "ofx_generator", "fusion_composition"],
    name: Annotated[str, Field(description="Name in the Effects Library, e.g. 'Text+', 'Lower 3rd', 'Solid Color'")] = "",
    text: Annotated[str, Field(description="fusion_title: the text to show")] = "",
    style: Annotated[
        dict[str, Any] | None, Field(description="fusion_title: Text+ inputs, e.g. {Size: 0.06, Font: 'Open Sans', Center: [0.5, 0.15], Red1: 1}")
    ] = None,
    timecode: Annotated[str, Field(description="Where it starts; empty = at the playhead")] = "",
    track: Annotated[int, Field(ge=0, description="Video track; 0 = the first free track above the other clips")] = 0,
) -> dict[str, Any]:
    """Insert a title, generator or empty Fusion composition and, for Fusion titles such as Text+, set its text and look. It is added
    after the last clip and then moved to its place, so no other clip is cut or pushed."""
    tl = c.timeline()
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
    place = frame_of(timecode or str(c.api(tl, "Timeline.GetCurrentTimecode")), fps)
    if track:
        check_track(c, tl, "video", track)
    if kind != "fusion_composition":
        missing(name=name)
    if not c.planning:
        c.changing(f"insert {kind} '{name}'")
    if kind == "title":
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertTitleIntoTimeline", name))
    elif kind == "fusion_title":
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertFusionTitleIntoTimeline", name))
    elif kind == "generator":
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertGeneratorIntoTimeline", name))
    elif kind == "fusion_generator":
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertFusionGeneratorIntoTimeline", name))
    elif kind == "ofx_generator":
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertOFXGeneratorIntoTimeline", name))
    else:
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertFusionCompositionIntoTimeline"))
    need(it, "CALL_FAILED", f"Resolve did not insert '{name or kind}'.", "Check the name in the Effects Library and unlock the target track.")
    want = {"startFrame": place, "trackIndex": track or free_track(c, tl, place, int(c.api(it, "TimelineItem.GetDuration")), it)}
    position = c.put(it, "TimelineItem.SetPosition", want, getter_args=())
    out: dict[str, Any] = {"item": item_row(c, it), "track": c.api(it, "TimelineItem.GetTrackTypeAndIndex"), "position": position}
    if text or style:
        need(kind == "fusion_title", "BAD_ARGUMENTS", "text and style only work with fusion_title.")
        out["text"] = set_title_text(c, it, text, style or {})
    return out


@tool("edit")
def playhead(
    c: Ctx,
    timecode: Annotated[str, Field(description="Move the playhead here, e.g. '01:00:05:00'; empty = only read")] = "",
    timeline: TimelineRef = "current",
) -> dict[str, Any]:
    """Read the playhead position, or move it to a timecode, and see which clip is under it."""
    tl = c.timeline(timeline)
    if timecode:
        c.api(tl, "Timeline.SetCurrentTimecode", timecode)
    it = c.api(tl, "Timeline.GetCurrentVideoItem")
    now = c.api(tl, "Timeline.GetCurrentTimecode")
    return {"timecode": now, "moved": now == timecode if timecode else None, "clip": item_row(c, it) if it else None}


def effect_rows(c: Ctx, it: Any, kind: str) -> list[dict[str, Any]]:
    rows = []
    for cat in ("fusion", "ofx", "audio"):
        if kind == "PhotoAlbumItem" and cat == "audio":
            continue
        for n, fx in enumerate(c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", cat, kind=kind) or [], 1):
            info = c.json(c.api(fx, "Effect.GetInfo")) or {}
            rows.append({**info, "category": cat, "number": n, "order": c.api(fx, "Effect.GetIndex"), "enabled": c.api(fx, "Effect.GetIsEnabled")})
    return rows


@tool("edit", destructive=True)
def clip_effects(
    c: Ctx,
    action: Literal["available", "list", "add", "enable", "disable", "reorder", "remove", "add_transition"],
    item: Annotated[str, Field(description="Timeline clip (or photo) handle; 'current' = under the playhead")] = "current",
    category: Literal["fusion", "ofx", "audio", "simple"] = "ofx",
    effect: Annotated[str, Field(description="Effect id from action=available, or transition name such as 'Cross Dissolve'")] = "",
    number: Annotated[int, Field(description="Which effect of that category, from 1")] = 1,
    new_order: int = 1,
    media: Literal["video", "audio", "photo"] = "video",
    query: str = "",
    position: Literal["start", "end"] = "end",
    alignment: Literal["left", "center", "right"] = "center",
    duration: Annotated[int, Field(description="Transition length in frames; 0 = default")] = 0,
    limit: int = 60,
    cursor: int = 0,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Effects and transitions on a timeline clip: list what is installed (available), add, switch on or off, reorder, remove, or add a
    transition at the start or end. Removing needs the user's agreement. A centered transition needs spare media on both clips.
    Resolve offers no script access to the settings of ResolveFX and OFX effects; Fusion effects can be edited with edit_fusion."""
    if action == "available":
        rows = c.api(c.app, "Resolve.GetEffectsList", media) or []
        hits = [c.json(r) for r in rows if query.lower() in str(r.get("name", "")).lower() or query.lower() in str(r.get("id", "")).lower()]
        return {"media": media, **paginate(hits, limit, cursor)}
    it, kind = c.any(item, ("TimelineItem", "PhotoAlbumItem"))
    if action == "list":
        return {"effects": effect_rows(c, it, kind)}
    if action == "add_transition":
        missing(effect=effect)
        made = add_transition(c, it, kind, category, type=effect, position=position, alignment=alignment, duration=duration or None)
        need(
            made, "CALL_FAILED", "The transition was not added.", "Trim the clips so there is spare media at the cut, or use alignment left or right."
        )
        return {"transition": c.ref(made, "TimelineItem"), "properties": c.json(c.api(made, "TimelineItem.GetProperties"))}
    if action == "add":
        missing(effect=effect)
        before = len(c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", category, kind=kind) or [])
        made = c.api(it, "TimelineItem|PhotoAlbumItem.AddEffect", category, effect, kind=kind)
        after = len(c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", category, kind=kind) or [])
        return {"added": c.json(c.api(made, "Effect.GetInfo")) if made else None, "verify": "verified" if after == before + 1 else "silent_failure"}
    found = c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", category, kind=kind) or []
    need(1 <= number <= len(found), "NOT_FOUND", f"There is no {category} effect number {number} on this clip.")
    fx = found[number - 1]
    if action in ("enable", "disable"):
        return {"verify": c.put(fx, "Effect.SetIsEnabled", action == "enable")}
    if action == "reorder":
        return {"verify": c.put(fx, "Effect.SetIndex", new_order)}
    c.ask("remove an effect", clip=c.api(it, "TimelineItem|PhotoAlbumItem.GetName", kind=kind), effect=c.json(c.api(fx, "Effect.GetInfo")))
    c.api(it, "TimelineItem|PhotoAlbumItem.DeleteEffects", [fx], kind=kind)
    left = len(c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", category, kind=kind) or [])
    return {"removed": True, "verify": "verified" if left == len(found) - 1 else "silent_failure"}


@tool("edit", write=True)
async def analyze_timeline(
    a: AsyncCtx,
    op: Literal["scene_cuts", "subtitles", "dolby_vision"],
    items: ItemRefs = [],  # noqa: B006
    language: Annotated[str, Field(description="subtitles: auto, english, hindi, french ...")] = "auto",
    preset: Literal["subtitle_default", "teletext", "netflix"] = "subtitle_default",
    chars_per_line: int = 0,
    line_break: Literal["", "single", "double"] = "",
    gap_frames: int = -1,
    extended_languages: Annotated[
        bool, Field(description="subtitles in the languages of the Extras package 'Extended AI Transcription Language Support' (extras_packages)")
    ] = False,
    wait_seconds: Wait = 20,
) -> dict[str, Any]:
    """Resolve's AI on the open timeline (Studio): find scene cuts and cut there, make subtitles from the sound, or analyze Dolby Vision.
    Reports progress; if it is not finished in time, ask async_jobs."""

    def start(c: Ctx) -> Any:
        tl = c.timeline()
        if op == "dolby_vision":
            return {"analyzed": c.api(tl, "Timeline.AnalyzeDolbyVision", c.items(items) if items else [], c.const("DLB_BLEND_SHOTS"))}
        job_begin(c, op)
        if op == "scene_cuts":
            res = c.api(tl, "Timeline.DetectSceneCuts")
        else:
            settings = pick(
                language=c.enum(language, "AUTO_CAPTION_"),
                captionPreset=c.enum(preset, "AUTO_CAPTION_"),
                charsPerLine=chars_per_line or None,
                gap=gap_frames if gap_frames >= 0 else None,
                lineBreak=c.enum(line_break, "AUTO_CAPTION_LINE_") if line_break else None,
                extendedLanguageSupport=True if extended_languages else None,
            )
            res = c.api(tl, "Timeline.CreateSubtitlesFromAudio", settings, allow_false=True)
            # live 21.2.0.6: Tamil was refused (False) without extendedLanguageSupport, even with the Extras package installed
            need(
                res is not False,
                "CALL_FAILED",
                "Resolve refused to make subtitles.",
                "For extended languages pass extended_languages=true (Extras package 'Extended AI Transcription Language Support 2', see extras_packages)."
                if not extended_languages and language not in ("auto", "english")
                else "Check that the timeline has sound and the track is not locked.",
            )
        job_started(c, op, res)
        return None

    direct = await a.run(start, timeout=120, write=True)
    if direct is not None:
        return direct
    out = await job_wait(a, op, wait_seconds)
    if out["finished"]:
        out["tracks"] = await a.run(
            lambda c: {k: sum(t["clips"] for t in v) for k, v in track_summary(c, c.timeline(), ["video", "audio", "subtitle"], False).items()}
        )
        if op == "subtitles":  # 0.2 b: Resolve writes them straight onto the timeline, so they are graded right after
            gate = guards.caption_gate(await a.run(lambda c: subtitle_lines(c, c.timeline())), language)
            out["caption_gate"] = {k: gate[k] for k in ("passed", "lines", "bad", "not_checked", "note")} | {"bad_lines": gate["bad_lines"][:8]}
            if not gate["passed"]:
                out["captions_usable"] = False
                out["next"] = (
                    "Do not deliver these subtitles: they failed the caption gate. Remove the subtitle track (manage_tracks) and make "
                    "captions from a checked transcript (plan_parts action=captions), or have the user correct the bad lines."
                )
    return out


def subtitle_lines(c: Ctx, tl: Any) -> list[dict[str, Any]]:
    """The subtitle clips of a timeline as caption lines (seconds from the timeline start); the text is GetName (live 21.2.0.6)."""
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
    zero = float(c.api(tl, "Timeline.GetStartFrame") or 0)
    out = []
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "subtitle") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "subtitle", n) or []:
            start, end = float(c.api(it, "TimelineItem.GetStart")), float(c.api(it, "TimelineItem.GetEnd"))
            out.append({"start": (start - zero) / fps, "end": (end - zero) / fps, "text": str(c.api(it, "TimelineItem.GetName") or "")})
    return sorted(out, key=lambda x: x["start"])


@tool("edit", write=True)
async def reframe_timeline(
    a: AsyncCtx,
    width: int = 1080,
    height: int = 1920,
    timeline: TimelineRef = "current",
    name: str = "",
    smart_reframe: Annotated[bool, Field(description="Run Smart Reframe on every video clip (Studio)")] = True,
    items: Annotated[list[str], Field(description="Clips still to reframe, from an earlier call")] = [],
    wait_seconds: Wait = 20,  # noqa: B006
) -> dict[str, Any]:
    """Make a vertical or square copy of a timeline for Reels, Shorts or TikTok. Your original timeline is not changed. Runs Smart
    Reframe clip by clip with progress; if time runs out it returns the remaining clips to pass in again."""

    def prepare(c: Ctx) -> dict[str, Any]:
        src = c.timeline(timeline)
        label = name or f"{src.GetName()} {width}x{height}"
        need(all(t.GetName() != label for t in timelines(c.project)), "BAD_ARGUMENTS", f"A timeline named '{label}' already exists.")
        dup = need(c.api(src, "Timeline.DuplicateTimeline", label), "CALL_FAILED", "The timeline was not duplicated.")
        c.open_timeline(dup)
        c.use_timeline(dup)
        settings = settings_write(
            c,
            dup,
            "Timeline",
            {
                "useCustomSettings": "1",
                "timelineResolutionWidth": str(width),
                "timelineResolutionHeight": str(height),
                "timelineInputResMismatchBehavior": "scaleToCrop",
            },
            first="useCustomSettings",
        )
        clips = [c.ref(i, "TimelineItem") for tt, _, i in all_items(c, dup) if tt == "video"]
        return {"timeline": c.ref(dup, "Timeline"), "settings": settings, "clips": clips}

    out: dict[str, Any] = {}
    new_handle = ""
    if not items:
        out = await a.run(prepare, timeout=120, write=True)
        items = [x["handle"] for x in out.pop("clips") if x and "handle" in x]
        new_handle = out["timeline"]["handle"]
    if not smart_reframe:
        return {**out, "next": "Check the framing with export_frame."}
    end = time.monotonic() + wait_seconds
    finished_items, failed, total = [], [], len(items)
    left = list(items)
    while left and (time.monotonic() < end or not finished_items and not failed):
        handle = left[0]

        def start(c: Ctx, h: str = handle) -> Any:
            job_begin(c, "smart_reframe")
            res = c.api(c.item(h), "TimelineItem.SmartReframe")
            job_started(c, "smart_reframe", res)
            return None

        await a.progress(total - len(left), total, f"Smart Reframe {total - len(left) + 1} of {total}")
        try:
            await a.run(start, timeout=120, write=True, on=new_handle)
            ok, _ = await a.wait(lambda c: job_status(c, "smart_reframe"), max(0.0, end - time.monotonic()), "Smart Reframe")
        except ResolveError as exc:
            if exc.code != "CALL_FAILED":
                raise
            failed.append({"item": handle, "reason": exc.message})
            left.pop(0)
            continue
        if not ok:
            left.pop(0)  # still running in Resolve: it will finish on its own
            return {
                **out,
                "reframed": finished_items,
                "running": handle,
                "still_to_do": left,
                "failed": failed,
                "next": "Ask async_jobs job=smart_reframe; when finished call reframe_timeline again with items=still_to_do.",
            }
        finished_items.append(handle)
        left.pop(0)
    return {
        **out,
        "reframed": finished_items,
        "failed": failed,
        "still_to_do": left,
        "next": "Call again with items=still_to_do." if left else "Check the framing with export_frame.",
    }


@tool("edit", write=True, timeout=300)
def interchange(
    c: Ctx,
    action: Literal["import", "import_into_current", "export"],
    path: str = "",
    format: Annotated[str, Field(description="export: drt, otio, fcpxml, xml, aaf, edl, ale, csv, tab, hdr10_a, dolby_vision_5_1 ...")] = "otio",
    subtype: Annotated[str, Field(description="aaf: new or existing; edl: cdl, sdl, missing_clips or none")] = "",
    timeline: TimelineRef = "current",
    name: Annotated[str, Field(description="import: name of the new timeline")] = "",
    import_source_clips: bool = True,
    source_clips_path: str = "",
    options: Annotated[dict[str, Any] | None, Field(description="import_into_current: AAFImportOptions fields")] = None,
    overwrite: Annotated[bool, Field(description="export: replace a file that is there already (still needs the user's agreement)")] = False,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Exchange timelines with other apps: import AAF, EDL, XML, FCPXML, DRT, ADL or OTIO as a new timeline, add an AAF to the open one,
    or export. The answer says what the format loses and how many clips arrived. Overwriting a file needs overwrite=true and the user's agreement."""
    if action == "export":
        need(format in EXPORTS, "BAD_ARGUMENTS", f"Unknown format '{format}'.", f"Use one of: {', '.join(EXPORTS)}.")
        const, ending, lost = EXPORTS[format]
        sub = SUBTYPES.get(subtype.lower() or ("new" if format == "aaf" else ""))
        need(sub, "BAD_ARGUMENTS", f"Unknown subtype '{subtype}'.")
        tl = c.timeline(timeline)
        safe = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in tl.GetName())
        file = path or str(c.rt.config.subdir("exports") / (safe + ending))
        c.allow_overwrite = overwrite  # the watchdog refuses to replace a file otherwise
        c.api(tl, "Timeline.Export", file, c.const(const), c.const(sub))
        made = next((p for p in (Path(file), Path(file + "d"), Path(file).with_suffix(".fcpxmld")) if p.exists()), None)
        return {"file": str(made or file), "exists": made is not None, "lost_in_this_format": lost}
    missing(path=path)
    need(Path(path).expanduser().exists(), "NOT_FOUND", f"There is no file {path}.")
    if Path(path).expanduser().is_dir():  # Resolve writes FCPXML as a folder, but reads only the file in it (measured on 21.2.0.6)
        inside = Path(path).expanduser() / "Info.fcpxml"
        path = str(need(inside if inside.is_file() else None, "NOT_FOUND", "There is no Info.fcpxml in this folder."))
    if action == "import_into_current":
        tl = c.timeline()
        c.api(tl, "Timeline.ImportIntoTimeline", path, options)
    else:
        drt = path.lower().endswith(".drt")  # Resolve ignores these options for DRT
        taken = {x.GetName() for x in timelines(c.project)}
        if name:
            need(name not in taken, "BAD_ARGUMENTS", f"A timeline named '{name}' already exists.")
        elif not drt:  # Resolve imports nothing, without a word, if the name is taken (measured on 21.2.0.6)
            stem = Path(path).parent.stem if Path(path).name == "Info.fcpxml" else Path(path).stem
            name = next(x for x in (stem, *(f"{stem} {n}" for n in range(2, 1000))) if x not in taken)
        opts = {} if drt else pick(timelineName=name or None, importSourceClips=import_source_clips, sourceClipsPath=source_clips_path or None)
        tl = import_timeline_preserving_settings(c, path, opts)
        need(tl, "CALL_FAILED", "Resolve did not import the file.", "Check the file type and use a timeline name that is not in use.")
    tracks = track_summary(c, tl, ["video", "audio", "subtitle"], False)
    total = sum(t["clips"] for v in tracks.values() for t in v)
    return {"timeline": c.ref(tl, "Timeline"), "tracks": tracks, "verify": "verified" if total else "empty_timeline"}
