"""media: disks, media pool, clips, markers, sync, media analysis."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import mediacheck
from ..engine import Ctx
from ..errors import need
from ..registry import tool
from ..serialize import page as paginate
from .common import (
    MARKED,
    AsyncCtx,
    ClipRef,
    ClipRefs,
    Color16,
    Confirm,
    FolderRef,
    MarkerColor,
    Wait,
    job_begin,
    job_started,
    job_wait,
    missing,
    pick,
    refuse_text,
)


@tool("media")
def browse_storage(
    c: Ctx, path: Annotated[str, Field(description="Folder on disk; empty lists the drives Resolve can see")] = "", limit: int = 200, cursor: int = 0
) -> dict[str, Any]:
    """Look at disks and folders through Resolve (Media page). Use it to find files before import_media."""
    st = c.storage
    if not path:
        return {"volumes": c.api(st, "MediaStorage.GetMountedVolumeList")}
    files = c.api(st, "MediaStorage.GetFileList", path) or []
    return {"path": path, "folders": c.api(st, "MediaStorage.GetSubFolderList", path) or [], "files": paginate(files, limit, cursor)}


@tool("media")
def list_media(
    c: Ctx,
    folder: FolderRef = "root",
    query: Annotated[str, Field(description="Only clips whose name contains this")] = "",
    recursive: bool = True,
    selected_only: bool = False,
    properties: Annotated[list[str], Field(description="Clip properties to add, e.g. ['Duration','FPS','Resolution','Type']")] = [],  # noqa: B006
    limit: int = 100,
    cursor: int = 0,
) -> dict[str, Any]:
    """Bins and clips in the media pool, with handles for the other tools. query searches clip names."""
    if selected_only:
        rows = [(None, clip) for clip in c.api(c.pool, "MediaPool.GetSelectedClips") or []]
        bins: list[Any] = []
    else:
        start = c.folder(folder)
        parent = c.api(start, "Folder.GetParentFolder") if c.supported(start, "Folder", "GetParentFolder") else None
        bins = []

        def walk(f: Any, path: str) -> list[tuple[str | None, Any]]:
            subs = c.api(f, "Folder.GetSubFolderList") or []
            clips = [(path, clip) for clip in c.api(f, "Folder.GetClipList") or []]
            bins.append({**(c.ref(f, "Folder") or {}), "path": path, "clips": len(clips), "bins": len(subs)})
            for sub in subs if recursive else []:
                clips += walk(sub, f"{path}/{c.api(sub, 'Folder.GetName')}")
            return clips

        rows = walk(start, c.api(start, "Folder.GetName"))
    rows = [r for r in rows if query.lower() in str(c.api(r[1], "MediaPoolItem.GetName")).lower()]
    out = []
    for path, clip in rows[cursor : cursor + limit]:
        entry = {**(c.ref(clip, "MediaPoolItem") or {}), "bin": path}
        if properties:
            entry["properties"] = {p: c.api(clip, "MediaPoolItem.GetClipProperty", p) for p in properties}
        out.append(entry)
    result: dict[str, Any] = {"clips": out, "total": len(rows)}
    if cursor + limit < len(rows):
        result["next_cursor"] = cursor + limit
    if bins and not cursor:
        result["bins"] = bins[:200]
        result["parent_bin"] = c.ref(parent, "Folder")
        result["timeline_mattes"] = len(c.api(c.pool, "MediaPool.GetTimelineMatteList", c.folder(folder)) or [])
    return result


@tool("media", write=True, timeout=300)
def import_media(
    c: Ctx,
    paths: Annotated[list[str], Field(description="Files or folders to import")] = [],  # noqa: B006
    folder: FolderRef = "current",
    ranges: Annotated[list[dict[str, Any]], Field(description="Parts of files: [{media, startFrame, endFrame}]")] = [],  # noqa: B006
    sequence: Annotated[dict[str, Any] | None, Field(description="Image sequence: {FilePath: 'C:/x/shot.%04d.exr', StartIndex, EndIndex}")] = None,
    bin_file: Annotated[str, Field(description="A .drb file (an exported bin)")] = "",
    source_clips_path: str = "",
) -> dict[str, Any]:
    """Import files, folders, image sequences, parts of files or a .drb bin into a bin of the media pool. Says which files
    were not imported, or were there already. Subtitle files (.srt) are added to the pool; drag them to the timeline by hand."""
    need(paths or ranges or sequence or bin_file, "BAD_ARGUMENTS", "Give paths, ranges, sequence or bin_file.")
    absent = [p for p in [*paths, *([bin_file] if bin_file else []), *[r.get("media", "") for r in ranges]] if not Path(p).expanduser().exists()]
    need(not absent, "NOT_FOUND", f"These do not exist: {absent[:5]}.")
    c.changing("import media", files=paths[:20], ranges=ranges[:20], sequence=sequence, bin=folder)
    c.api(c.pool, "MediaPool.SetCurrentFolder", c.folder(folder))
    got: list[Any] = []
    if paths:
        got += c.api(c.storage, "MediaStorage.AddItemListToMediaPool", [{"media": str(Path(p).expanduser())} for p in paths]) or []
    if ranges:
        got += c.api(c.storage, "MediaStorage.AddItemListToMediaPool", ranges) or []
    if sequence:
        got += c.api(c.pool, "MediaPool.ImportMedia", [sequence]) or []
    if bin_file:
        c.api(c.pool, "MediaPool.ImportFolderFromFile", bin_file, source_clips_path or None)
    files = [p for p in paths if Path(p).expanduser().is_file()]
    names = {c.api(g, "MediaPoolItem.GetName") for g in got}
    skipped = [p for p in files if Path(p).name not in names and Path(p).stem not in names] if got else files
    there: list[Any] = []
    if skipped:  # measured: Resolve returns nothing for a sound file that is in the pool already
        wanted = {_same(p): p for p in skipped}
        for f in c.all_folders():
            for x in c.api(f, "Folder.GetClipList") or []:
                p = wanted.pop(_same(str(c.api(x, "MediaPoolItem.GetClipProperty", "File Path") or "")), None)
                if p is not None:
                    there.append(x)
                    skipped.remove(p)
    out = {
        "imported": c.refs(got, "MediaPoolItem")[:200],
        "already_there": c.refs(there, "MediaPoolItem")[:200],
        "count": len(got),
        "not_imported": skipped,
        "bin": c.ref(c.folder("current"), "Folder"),
    }
    hdr = [{"file": Path(p).name, "hdr": kind} for p in files[:40] if (kind := mediacheck.hdr_transfer(Path(p).expanduser()))]
    if hdr:  # live 2026-12-16: iPhone HLG clips came out blown out in a Rec.709 timeline and nothing said why
        out["hdr_footage"] = hdr
        out["hdr_advice"] = (
            "These files are HDR. In a Rec.709 (SDR) timeline Resolve shows them too bright and clips the highlights. Either give each "
            "clip set_clip properties {'Input Color Space': 'Rec.709', 'Input Gamma': 'Gamma 2.4'} (the SDR look phone apps and CapCut "
            "give; measured live), or use a colour-managed timeline with input 'Rec.2100 HLG' and tone mapping to Rec.709. Check with scopes."
        )
    return out


def _same(path: str) -> str:
    return os.path.normcase(os.path.abspath(Path(path).expanduser())) if path else ""


@tool("media")
def get_clip(
    c: Ctx,
    clip: ClipRef,
    include: Annotated[
        list[Literal["properties", "metadata", "third_party", "markers", "marks", "flags", "audio_mapping", "transcription", "mattes"]],
        Field(description="What to read"),
    ] = ["properties", "flags"],  # noqa: B006
) -> dict[str, Any]:
    """Everything about one media pool clip: properties, metadata, markers, in/out marks, flags, audio channels, transcription."""
    m = c.clip(clip)
    out: dict[str, Any] = {
        **(c.ref(m, "MediaPoolItem") or {}),
        "bin": c.ref(c.api(m, "MediaPoolItem.GetParentFolder"), "Folder"),
        "media_id": c.api(m, "MediaPoolItem.GetMediaId"),
        "unique_id": c.api(m, "MediaPoolItem.GetUniqueId"),
    }
    for what, name in (("timeline", "MediaPoolItem.GetTimeline"), ("photo_album", "MediaPoolItem.GetPhotoAlbum")):
        if c.supported(m, "MediaPoolItem", name.split(".")[1]):
            obj = c.api(m, name)
            if obj is not None:
                out[what] = c.ref(obj, "Timeline" if what == "timeline" else "PhotoAlbum")
    if "properties" in include:
        out["properties"] = c.json(c.api(m, "MediaPoolItem.GetClipProperty"))
    if "metadata" in include:
        out["metadata"] = c.json(c.api(m, "MediaPoolItem.GetMetadata"))
    if "third_party" in include:
        out["third_party"] = c.json(c.api(m, "MediaPoolItem.GetThirdPartyMetadata"))
    if "markers" in include:
        out["markers"] = c.json(c.api(m, "MediaPoolItem.GetMarkers"))
    if "marks" in include:
        out["marks"] = c.json(c.api(m, "MediaPoolItem.GetMarkInOut"))
    if "flags" in include:
        out["flags"] = c.api(m, "MediaPoolItem.GetFlagList")
        out["clip_color"] = c.api(m, "MediaPoolItem.GetClipColor")
    if "audio_mapping" in include:
        out["audio_mapping"] = c.json(c.api(m, "MediaPoolItem.GetAudioMapping"))
    if "transcription" in include:
        out["transcription"] = c.json(c.api(m, "MediaPoolItem.GetTranscription"))
    if "mattes" in include:
        out["mattes"] = c.api(c.pool, "MediaPool.GetClipMatteList", m)
    return out


@tool("media", write=True)
def set_clip(
    c: Ctx,
    clip: ClipRef,
    name: str = "",
    properties: Annotated[dict[str, Any] | None, Field(description="Clip properties, e.g. {'Comments': 'good take', 'Super Scale': 2}")] = None,
    metadata: Annotated[dict[str, str] | None, Field(description="Metadata, e.g. {'Scene': '12', 'Good Take': 'true'}")] = None,
    third_party_metadata: dict[str, str] | None = None,
    clip_color: Annotated[Color16 | None, Field(description="'' removes the color")] = None,
    add_flags: list[MarkerColor] = [],
    clear_flags: bool = False,  # noqa: B006
    mark_in: int | None = None,
    mark_out: int | None = None,
    mark_type: Literal["all", "video", "audio"] = "all",
    clear_marks: bool = False,
    audio_mapping: Annotated[str, Field(description="JSON text as returned by get_clip include=['audio_mapping']")] = "",
    transcription: Annotated[
        dict[str, Any] | None, Field(description="{language, segments: [{start, end, text, speaker}]} (Studio, 21.1.2+)")
    ] = None,
) -> dict[str, Any]:
    """Change one media pool clip: name, properties, metadata, color, flags, in/out marks, audio channels, transcription text.
    Every change is read back."""
    m = c.clip(clip)
    r: dict[str, Any] = {}
    if name:
        r["name"] = c.put(m, "MediaPoolItem.SetName", name)
    for key, value in (properties or {}).items():
        r[f"property:{key}"] = c.put(m, "MediaPoolItem.SetClipProperty", key, value)
    if metadata:
        r["metadata"] = c.put(m, "MediaPoolItem.SetMetadata", metadata, getter_args=())
    if third_party_metadata:
        r["third_party_metadata"] = c.put(m, "MediaPoolItem.SetThirdPartyMetadata", third_party_metadata, getter_args=())
    if clip_color:
        r["clip_color"] = c.put(m, "MediaPoolItem.SetClipColor", clip_color)
    elif clip_color == "":
        c.api(m, "MediaPoolItem.ClearClipColor")
        r["clip_color"] = {"now": c.api(m, "MediaPoolItem.GetClipColor")}
    if clear_flags:
        c.api(m, "MediaPoolItem.ClearFlags", "All")
    for color in add_flags:
        c.api(m, "MediaPoolItem.AddFlag", color)
    if clear_flags or add_flags:
        r["flags"] = c.api(m, "MediaPoolItem.GetFlagList")
    if clear_marks:
        c.api(m, "MediaPoolItem.ClearMarkInOut", mark_type)
    if mark_in is not None or mark_out is not None:
        missing(mark_in=mark_in, mark_out=mark_out)
        c.api(m, "MediaPoolItem.SetMarkInOut", mark_in, mark_out, mark_type)
    if clear_marks or mark_in is not None:
        r["marks"] = c.json(c.api(m, "MediaPoolItem.GetMarkInOut"))
    if audio_mapping:
        r["audio_mapping"] = {"set": c.api(m, "MediaPoolItem.SetAudioMapping", audio_mapping)}
    if transcription:
        r["transcription"] = {"set": c.api(m, "MediaPoolItem.SetTranscription", transcription)}
    need(r, "BAD_ARGUMENTS", "Nothing to change was given.")
    return {**(c.ref(m, "MediaPoolItem") or {}), "results": r}


@tool("media", destructive=True, timeout=180)
def manage_media(
    c: Ctx,
    action: Literal[
        "create_bin",
        "rename_bin",
        "delete_bins",
        "move_bins",
        "open_bin",
        "export_bin",
        "refresh",
        "move_clips",
        "delete_clips",
        "select",
        "relink",
        "unlink",
        "replace",
        "replace_keep_subclip",
        "link_proxy",
        "unlink_proxy",
        "link_full_resolution",
        "monitor_growing",
        "add_mattes",
        "delete_mattes",
        "add_timeline_mattes",
        "export_metadata",
    ],
    clips: ClipRefs = [],  # noqa: B006
    bins: Annotated[list[str], Field(description="Bin handles, names or paths")] = [],  # noqa: B006
    target: Annotated[FolderRef, Field(description="Parent bin for create_bin, destination for moves")] = "current",
    name: str = "",
    path: Annotated[str, Field(description="File or folder path this action needs")] = "",
    paths: Annotated[list[str], Field(description="Matte files")] = [],  # noqa: B006
    stereo_eye: Literal["", "left", "right"] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Organize the media pool: create, rename, move, delete, open or export bins; move, delete, select, relink, unlink or replace clips;
    proxies, full-resolution media, mattes, metadata CSV. Deleting, unlinking and replacing need the user's agreement."""
    pool = c.pool
    items = c.clips(clips) if clips else []
    folders = [c.folder(b) for b in bins]
    labels = [c.api(i, "MediaPoolItem.GetName") for i in items]
    if action == "create_bin":
        missing(name=name)
        parent = c.folder(target)
        existing = next((f for f in c.api(parent, "Folder.GetSubFolderList") or [] if c.api(f, "Folder.GetName") == name), None)
        if existing is not None:  # Resolve would create a second bin with the same name
            return {"bin": c.ref(existing, "Folder"), "already_there": True}
        return {"bin": c.ref(need(c.api(pool, "MediaPool.AddSubFolder", parent, name), "CALL_FAILED", "The bin was not created."), "Folder")}
    if action == "rename_bin":  # Folder.SetName, Resolve 21.2.1
        missing(bins=bins, name=name)
        need(len(folders) == 1, "BAD_ARGUMENTS", "Rename one bin at a time.", "Pass one bin in bins.")
        before = c.api(folders[0], "Folder.GetName")
        parent = c.api(folders[0], "Folder.GetParentFolder")
        siblings = [c.api(f, "Folder.GetName") for f in c.api(parent, "Folder.GetSubFolderList") or []] if parent else []
        need(
            name == before or name not in siblings,
            "NAME_TAKEN",
            f"Another bin here is already called '{name}'.",
            "Choose a name no bin beside it has.",
        )
        return {"bin": c.ref(folders[0], "Folder"), "before": before, "name": c.put(folders[0], "Folder.SetName", name)}
    if action in ("delete_bins", "move_bins", "open_bin", "export_bin"):
        missing(bins=bins)
        if action == "delete_bins":
            c.ask(
                "delete bins and everything in them",
                bins=[
                    {
                        "name": c.api(f, "Folder.GetName"),
                        "clips": len(c.api(f, "Folder.GetClipList") or []),
                        "bins": len(c.api(f, "Folder.GetSubFolderList") or []),
                    }
                    for f in folders
                ],
            )
            return {"deleted": c.api(pool, "MediaPool.DeleteFolders", folders)}
        if action == "move_bins":
            return {"moved": c.api(pool, "MediaPool.MoveFolders", folders, c.folder(target))}
        if action == "open_bin":
            c.api(pool, "MediaPool.SetCurrentFolder", folders[0])
            return {"open_bin": c.ref(c.api(pool, "MediaPool.GetCurrentFolder"), "Folder")}
        missing(path=path)
        return {"exported": c.api(folders[0], "Folder.Export", path), "file": path, "stale": c.api(folders[0], "Folder.GetIsFolderStale")}
    if action == "refresh":
        return {"refreshed": c.api(pool, "MediaPool.RefreshFolders")}
    if action == "export_metadata":
        missing(path=path)
        return {"exported": c.api(pool, "MediaPool.ExportMetadata", path, items or None), "file": path}
    if action == "add_timeline_mattes":
        missing(paths=paths)
        return {"added": c.refs(c.api(c.storage, "MediaStorage.AddTimelineMattesToMediaPool", paths), "MediaPoolItem")}
    missing(clips=clips)
    if action == "move_clips":
        return {"moved": c.api(pool, "MediaPool.MoveClips", items, c.folder(target)), "clips": labels}
    if action == "delete_clips":
        c.ask(
            "delete clips from the media pool (they disappear from timelines too)",
            clips=[{"name": n, "used": c.api(i, "MediaPoolItem.GetClipProperty", "Usage")} for n, i in zip(labels, items)],
        )
        return {"deleted": c.api(pool, "MediaPool.DeleteClips", items), "clips": labels}
    if action == "relink":
        missing(path=path)
        return {"relinked": c.api(pool, "MediaPool.RelinkClips", items, path), "clips": labels}
    if action == "unlink":
        c.ask("unlink clips (they go offline)", clips=labels)
        return {"unlinked": c.api(pool, "MediaPool.UnlinkClips", items), "clips": labels}
    if action == "select":
        return {"selected": c.api(pool, "MediaPool.SetSelectedClip", items[0])}
    one = items[0]
    if action in ("replace", "replace_keep_subclip"):
        missing(path=path)
        need(Path(path).exists(), "NOT_FOUND", f"There is no file {path}.")
        c.ask("replace the clip's media everywhere it is used", clip=labels[0], with_file=path)
        if action == "replace":
            return {"replaced": c.api(one, "MediaPoolItem.ReplaceClip", path)}
        return {"replaced": c.api(one, "MediaPoolItem.ReplaceClipPreserveSubClip", path)}
    if action == "link_proxy":
        missing(path=path)
        return {"linked": c.api(one, "MediaPoolItem.LinkProxyMedia", path), "proxy": c.api(one, "MediaPoolItem.GetClipProperty", "Proxy")}
    if action == "unlink_proxy":
        return {"unlinked": c.api(one, "MediaPoolItem.UnlinkProxyMedia"), "proxy": c.api(one, "MediaPoolItem.GetClipProperty", "Proxy")}
    if action == "link_full_resolution":
        missing(path=path)
        return {"linked": c.api(one, "MediaPoolItem.LinkFullResolutionMedia", path)}
    if action == "monitor_growing":
        return {"monitoring": c.api(one, "MediaPoolItem.MonitorGrowingFile")}
    missing(paths=paths)
    if action == "add_mattes":
        return {"added": c.api(c.storage, "MediaStorage.AddClipMattesToMediaPool", one, paths, stereo_eye or None)}
    c.ask("delete mattes of a clip", clip=labels[0], mattes=paths)
    return {"deleted": c.api(pool, "MediaPool.DeleteClipMattes", one, paths)}


@tool("media", "edit")
def get_markers(
    c: Ctx,
    target: Annotated[str, Field(description="'timeline', or a handle of a timeline, timeline clip or media pool clip")] = "timeline",
    custom_data: Annotated[str, Field(description="Only the marker with this custom data")] = "",
) -> dict[str, Any]:
    """Markers of a timeline, a timeline clip or a media pool clip. Frames count from the start of that object."""
    obj, kind = c.any(target, MARKED)
    if custom_data:
        return {"target": target, "marker": c.json(c.api(obj, "Timeline|TimelineItem|MediaPoolItem.GetMarkerByCustomData", custom_data, kind=kind))}
    marks = c.api(obj, "Timeline|TimelineItem|MediaPoolItem.GetMarkers", kind=kind) or {}
    return {"target": target, "markers": [{"frame": int(float(f)), **c.json(m)} for f, m in sorted(marks.items(), key=lambda kv: float(kv[0]))]}


@tool("media", "edit", destructive=True, session=True)
def edit_markers(
    c: Ctx,
    action: Literal["add", "delete_frames", "delete_color", "delete_custom_data", "set_custom_data"],
    target: Annotated[str, Field(description="'timeline', or a handle of a timeline, timeline clip or media pool clip")] = "timeline",
    markers: Annotated[list[dict[str, Any]], Field(description="add: [{frame, color?, name?, note?, duration?, custom_data?}]")] = [],  # noqa: B006
    frames: list[int] = [],
    color: Annotated[str, Field(description="Marker color, or All")] = "",
    custom_data: str = "",  # noqa: B006
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Add or delete markers, or change a marker's hidden custom data. Frames count from the start of the timeline or clip.
    Deleting needs the user's agreement. To change a marker's text, delete it and add it again."""
    obj, kind = c.any(target, MARKED)
    before = c.api(obj, "Timeline|TimelineItem|MediaPoolItem.GetMarkers", kind=kind) or {}
    have = {int(float(f)) for f in before}
    if action == "add":
        missing(markers=markers)
        need(all(isinstance(m.get("frame"), (int, float)) for m in markers), "BAD_ARGUMENTS", "Every marker needs a frame number.")
        clash = [m["frame"] for m in markers if int(m["frame"]) in have]
        for m in markers:
            if int(m["frame"]) not in have:
                c.api(
                    obj,
                    "Timeline|TimelineItem|MediaPoolItem.AddMarker",
                    int(m["frame"]),
                    m.get("color", "Blue"),
                    m.get("name", ""),
                    m.get("note", ""),
                    int(m.get("duration", 1)),
                    m.get("custom_data") or None,
                    kind=kind,
                    allow_false=True,
                )
        wanted = {int(m["frame"]) for m in markers} - set(clash)
    elif action == "set_custom_data":
        missing(frames=frames)
        c.api(obj, "Timeline|TimelineItem|MediaPoolItem.UpdateMarkerCustomData", frames[0], custom_data, kind=kind)
        now = c.api(obj, "Timeline|TimelineItem|MediaPoolItem.GetMarkerCustomData", frames[0], kind=kind)
        return {"frame": frames[0], "custom_data": now}
    else:
        c.ask("delete markers", target=target, frames=frames, color=color, custom_data=custom_data, markers_now=len(have))
        if action == "delete_frames":
            missing(frames=frames)
            for f in frames:
                c.api(obj, "Timeline|TimelineItem|MediaPoolItem.DeleteMarkerAtFrame", f, kind=kind, allow_false=True)
        elif action == "delete_color":
            missing(color=color)
            c.api(obj, "Timeline|TimelineItem|MediaPoolItem.DeleteMarkersByColor", color, kind=kind)
        else:
            missing(custom_data=custom_data)
            c.api(obj, "Timeline|TimelineItem|MediaPoolItem.DeleteMarkerByCustomData", custom_data, kind=kind)
        wanted, clash = set(), []
    after = {int(float(f)) for f in c.api(obj, "Timeline|TimelineItem|MediaPoolItem.GetMarkers", kind=kind) or {}}
    ok = wanted <= after if action == "add" else not (set(frames) & after) and (bool(frames) or after != have or not have)
    return {"markers_before": len(have), "markers_now": len(after), "already_had_a_marker": clash, "verify": "verified" if ok else "silent_failure"}


@tool("media", write=True, timeout=600)
def sync_clips(
    c: Ctx,
    action: Literal["sync_audio", "create_multicam", "create_stereo"],
    clips: ClipRefs,
    sync_by: Literal["waveform", "timecode", "in", "out", "marker"] = "timecode",
    name: str = "",
    channel: Annotated[str, Field(description="sync_audio: 'automatic', 'mix' or a channel number")] = "automatic",
    keep_embedded_audio: bool = False,
    keep_video_metadata: bool = False,
    options: Annotated[dict[str, Any] | None, Field(description="create_multicam: more MulticamOptions fields")] = None,
) -> dict[str, Any]:
    """Sync sound to picture, make a multicam clip from several cameras, or join a left and right video for 3D pictures (not for sound; it replaces both clips).
    Sync needs at least one video and one audio clip. Check the result with get_clip ('Synced Audio' property)."""
    items = c.clips(clips)
    need(len(items) >= 2, "BAD_ARGUMENTS", "At least two clips are needed.")
    if action == "create_stereo":
        need(len(items) == 2, "BAD_ARGUMENTS", "Give exactly two clips: left, right.")
        return {
            "clip": c.ref(
                need(
                    c.api(c.pool, "MediaPool.CreateStereoClip", *items),
                    "CALL_FAILED",
                    "The 3D clip was not created.",
                    "Give two videos, left and right, of the same size and length. Sounds do not work.",
                ),
                "MediaPoolItem",
            )
        }
    if action == "create_multicam":
        modes = {"waveform": "AUDIO"}
        opts = {"angleSyncMode": c.enum(modes.get(sync_by, sync_by), "MULTICAM_ANGLE_SYNC_"), **pick(name=name or None), **c.consts(options or {})}
        made = need(c.api(c.pool, "MediaPool.CreateMulticamClip", items, opts), "CALL_FAILED", "The multicam clip was not created.")
        return {"clips": c.refs(made, "MediaPoolItem")}
    chan = int(channel) if channel.isdigit() else c.enum(channel, "AUDIO_SYNC_CHANNEL_")
    settings = {
        "syncMode": c.enum(sync_by, "AUDIO_SYNC_"),
        "channelNumber": chan,
        "retainEmbeddedAudio": keep_embedded_audio,
        "retainVideoMetadata": keep_video_metadata,
    }
    c.api(c.pool, "MediaPool.AutoSyncAudio", items, settings)
    return {"synced": {c.api(i, "MediaPoolItem.GetName"): c.api(i, "MediaPoolItem.GetClipProperty", "Synced Audio") for i in items}}


@tool("media", destructive=True)
async def analyze_media(
    a: AsyncCtx,
    op: Literal["transcribe", "clear_transcription", "classify_audio", "clear_classification", "intellisearch", "slate", "remove_motion_blur"],
    clip: Annotated[str, Field(description="Media pool clip handle or name; leave empty to use a whole bin")] = "",
    folder: FolderRef = "",
    detect_speakers: bool = False,
    identify_faces: bool = False,
    better_quality: bool = False,
    options: Annotated[dict[str, Any] | None, Field(description="remove_motion_blur: DeblurOptions fields")] = None,
    wait_seconds: Wait = 20,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Resolve's AI analysis of a clip or bin (Studio): transcribe speech, classify audio, IntelliSearch, find slates, remove motion
    blur. Some need a package from Resolve's Extras. Transcribe and slate report progress; if not finished in time, ask async_jobs."""
    job = {"transcribe": "transcribe", "slate": "slate"}.get(op)

    def start(c: Ctx) -> Any:
        missing(clip_or_folder=clip or folder)
        obj, kind = (c.clip(clip), "MediaPoolItem") if clip else (c.folder(folder), "Folder")
        if job:
            job_begin(c, job)
        if op == "transcribe":
            res = c.api(obj, "MediaPoolItem|Folder.TranscribeAudio", detect_speakers, kind=kind)
        elif op == "slate":
            res = c.api(obj, "MediaPoolItem|Folder.AnalyzeForSlate", c.const("MARKER_BLUE"), kind=kind)
        elif op == "clear_transcription":
            res = c.api(obj, "MediaPoolItem|Folder.ClearTranscription", kind=kind)
        elif op == "classify_audio":
            res = c.api(obj, "MediaPoolItem|Folder.PerformAudioClassification", kind=kind)
        elif op == "clear_classification":
            res = c.api(obj, "MediaPoolItem|Folder.ClearAudioClassification", kind=kind)
        elif op == "intellisearch":
            res = c.api(obj, "MediaPoolItem|Folder.AnalyzeForIntellisearch", identify_faces, better_quality, kind=kind)
        else:
            res = c.api(obj, "MediaPoolItem|Folder.RemoveMotionBlur", options or {}, kind=kind)
        if job:
            job_started(c, job, res)
        refuse_text(res)
        return c.json(res, "MediaPoolItem")

    result = await a.run(start, timeout=600, write=True)
    return await job_wait(a, job, wait_seconds) if job else {"op": op, "result": result}
