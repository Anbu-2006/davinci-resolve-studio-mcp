"""overlay / fairlight / color (pro upgrade M3): web graphics placed with an exact frame range, transparent overlays from outside
renderers by one ProRes 4444 law, an ffmpeg master at a loudness target, and a clip-level DRX grade that is read back.

Spec name render_external_alpha_overlay is longer than 24 characters (a linked chat puts about 36 in front): render_alpha_overlay.
render_alpha_overlay and audio_master_ffmpeg only write files in the server's own folders; putting a file into Resolve is
insert_ograf_or_lottie (or import_media + append_clips), with the usual dry run and confirm_token.
"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import alpha, apiflags, external, mastering, ograf
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import uid
from ..registry import tool
from .color import GRADED, Gradable, graph_of, lut_folder, node_rows, set_cdl
from .common import AsyncCtx, Confirm, TimelineRef, Wait, end_frame  # end_frame: the first frame NOT used (measured)
from .vision import playhead_offset

AlphaMode = Literal["", "premultiplied", "straight"]


# ---------------------------------------------------------------------- 1. OGraf / Lottie / alpha video onto the timeline
def importable(c: Ctx, path: Path, info: dict[str, Any]) -> Path:
    """The one file Resolve imports: a raw OGraf folder is packed, a .drfx gives its first template; others go as they are."""
    folder = c.rt.config.data_subdir("ograf") / uuid.uuid4().hex[:8]
    if info["kind"] == "ograf_folder":
        return ograf.pack_folder(Path(info["manifest"]), folder)
    if info["kind"] == "drfx":
        made = ograf.unpack_drfx(path, folder)
        need(made, "BAD_ARGUMENTS", f"{path.name} has no OGraf template.")
        return made[0]
    return path


def set_properties(c: Ctx, item: Any, props: dict[str, Any]) -> dict[str, Any]:
    """OGraf properties are inputs of the clip's Fusion OGraf loader: set each one and read it back (outside comp.Lock())."""
    out: dict[str, Any] = {}
    comp = c.api(item, "TimelineItem.GetFusionCompByIndex", 1) if c.supported(item, "TimelineItem", "GetFusionCompByIndex") else None
    loader = None
    if comp is not None:
        tools = comp.GetToolList(False) or {}
        loader = next((t for t in tools.values() if "ograf" in str((t.GetAttrs() or {}).get("TOOLS_RegID", "")).lower()), None)
    if loader is None:
        return {k: {"status": "unverifiable", "reason": "no OGraf loader in the clip's composition"} for k in props}
    for k, v in props.items():
        c.changing(f"set OGraf property {k}", value=v)
        loader.SetInput(k, v)
        now = loader.GetInput(k)
        out[k] = {"status": "verified" if str(now) == str(v) else "mismatch", "now": now}
    return out


@tool("overlay", write=True, title="Place OGraf or Lottie")
def insert_ograf_or_lottie(
    c: Ctx,
    package_path: Annotated[str, Field(description=".ograf, a folder or .ograf.json, .drfx, .lottie, Lottie .json, or a ProRes 4444 .mov")],
    timecode: Annotated[str, Field(description="Where the graphic starts on the timeline, e.g. 01:00:02:00")],
    duration_frames: Annotated[int, Field(ge=1, le=100_000, description="Exact length in frames")],
    track: Annotated[int, Field(ge=1, le=99, description="Video track; missing tracks are added")] = 2,
    schema_props: Annotated[dict[str, Any] | None, Field(description="OGraf property values (names from the manifest schema)")] = None,
    bin_name: Annotated[str, Field(description="Media pool bin; reused when it is there")] = "AI_Graphics",
    alpha_mode: Annotated[AlphaMode, Field(description="For a .mov with alpha: how Resolve reads the alpha")] = "",
    timeline: TimelineRef = "current",
) -> dict[str, Any]:
    """Check a web graphic (EBU OGraf v1 package: non-real-time, goToTime/setActionsSchedule, no internet, no video or audio; or a
    Lottie, or a ProRes 4444 overlay), import it into a bin (reused), and place it with an exact frame range on a video track.
    Answers the clip's handle and unique id, and reads back start, length and track."""
    path = Path(package_path).expanduser()
    info = ograf.inspect(path)
    need(not info["problems"], "BAD_ARGUMENTS", f"{path.name} cannot go into Resolve: {'; '.join(info['problems'][:6])}.",
         "Fix the package (Resolve's OGraf rules: Developer/OGraf HTML Templates/Documentation), then try again.")  # fmt: skip
    need(info["kind"] != "lottie_json", "NOT_SUPPORTED_IN_THIS_VERSION",
         "Resolve imports a Lottie .json as a 'Geometry' clip with no frames and does not play it (quirk lottie-json-is-geometry, 21.2.0.6).",
         "Render it to ProRes 4444 first (generate_asset engine='lottie'), then place that .mov here.")  # fmt: skip
    tl = c.timeline(timeline)
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    record = start + playhead_offset(c, tl, timecode)
    if int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) >= track:  # Resolve drops an append onto a taken spot without a word
        taken = [it for it in c.api(tl, "Timeline.GetItemListInTrack", "video", track) or []
                 if int(c.api(it, "TimelineItem.GetStart")) < record + duration_frames and record < int(c.api(it, "TimelineItem.GetEnd"))]  # fmt: skip
        need(not taken, "WOULD_OVERLAP", f"Video track {track} already has a clip between frames {record} and {record + duration_frames}.",
             "Use another track (a free one is added when the number is one higher), or another timecode.")  # fmt: skip
    pool = c.pool
    c.changing(
        "import and place a graphic", file=str(path), kind=info["kind"], track=track, record_frame=record, frames=duration_frames, bin=bin_name
    )
    file = importable(c, path, info)
    root = c.api(pool, "MediaPool.GetRootFolder")
    bin_ = need(c.api(pool, "MediaPool.AddSubFolder", root, bin_name), "CALL_FAILED", f"The bin '{bin_name}' could not be made.")
    c.api(pool, "MediaPool.SetCurrentFolder", bin_)
    # ImportMedia([{FilePath}]) imports nothing for a single file (quirk importmedia-still-dict, measured): the media storage route works
    clips = c.api(c.storage, "MediaStorage.AddItemListToMediaPool", [{"media": str(file)}]) or []
    if not clips:  # already in this bin from an earlier call: Resolve gives nothing back then
        clips = [x for x in c.api(bin_, "Folder.GetClipList") or [] if str(c.api(x, "MediaPoolItem.GetClipProperty", "File Path") or "") == str(file)]
    clip = need(
        clips[0] if clips else None,
        "CALL_FAILED",
        f"Resolve did not import {file.name}.",
        "Check that this Resolve can read the file type (21.1.2+).",
    )
    kind_now = str(c.api(clip, "MediaPoolItem.GetClipProperty", "Type") or "")
    # An OGraf clip shows Type 'Geometry' without frames, yet it renders once placed (measured on 21.2.1.7, quirk ograf-geometry-clip).
    # A Lottie that comes in as Geometry does not play (quirk lottie-json-is-geometry): stop before placing it.
    need(not (info["kind"].startswith("lottie") and "geometry" in kind_now.lower()), "NOT_SUPPORTED_IN_THIS_VERSION",
         f"Resolve imported {file.name} as '{kind_now}', which it does not play (quirk lottie-json-is-geometry). It stays in the bin, unplaced.",
         "Render the animation to ProRes 4444 (generate_asset engine='lottie' or render_alpha_overlay) and place that file.")  # fmt: skip
    alpha_result = None
    if alpha_mode:
        alpha_result = c.put(clip, "MediaPoolItem.SetClipProperty", "Alpha mode", alpha_mode.capitalize())
    while int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) < track:
        c.api(tl, "Timeline.AddTrack", "video")
    placed = c.api(pool, "MediaPool.AppendToTimeline", [{"mediaPoolItem": clip, "startFrame": 0, "endFrame": end_frame(duration_frames),
                                                        "recordFrame": record, "trackIndex": track, "mediaType": 1}]) or []  # fmt: skip
    item = need(placed[0] if placed else None, "CALL_FAILED", "Resolve did not place the graphic.", "Check that the track is not locked.")
    got_start, got_len = c.api(item, "TimelineItem.GetStart"), c.api(item, "TimelineItem.GetDuration")
    need(got_start is not None and got_len is not None, "CALL_FAILED", "Resolve did not place the graphic (the spot may be taken).",
         "Check the track at that timecode with get_timeline.")  # fmt: skip
    got_start, got_len = int(got_start), int(got_len)
    tt, idx = (list(c.api(item, "TimelineItem.GetTrackTypeAndIndex") or ["", 0]) + ["", 0])[:2]
    ok = got_start == record and got_len == duration_frames and str(tt) == "video" and int(idx) == track
    out: dict[str, Any] = {
        "item": c.ref(item, "TimelineItem"),
        "unique_id": uid(item),
        "media_pool_clip": c.ref(clip, "MediaPoolItem"),
        "kind": info["kind"],
        "imported_file": str(file),
        "placement": {
            "status": "verified" if ok else "mismatch",
            "start": got_start,
            "frames": got_len,
            "track": f"{tt}{idx}",
            "wanted": {"start": record, "frames": duration_frames, "track": f"video{track}"},
        },  # fmt: skip
        "warnings": info["warnings"],
        "next": f"Look at it: vision_inspect_frame timecode='{timecode}'.",
    }
    if alpha_result is not None:
        out["alpha_mode"] = alpha_result
    if schema_props:
        out["properties"] = set_properties(c, item, schema_props)
    return out


# ---------------------------------------------------------------------- 2. transparent overlays from outside renderers
@tool("overlay", write=True, tokenless=True, title="Alpha overlay from a renderer")
async def render_alpha_overlay(
    a: AsyncCtx,
    engine: Literal["hyperframes", "remotion", "manim", "blender"],
    entry_path: Annotated[str, Field(description="hyperframes: project folder with index.html; remotion: entry file; manim: .py; blender: .blend")],
    props_json: Annotated[dict[str, Any] | None, Field(description="Values for the graphic; remotion: composition; manim: scene")] = None,
    fps: Annotated[float, Field(gt=0, le=120)] = 30.0,
    width: Annotated[int, Field(ge=16, le=8192)] = 1080,
    height: Annotated[int, Field(ge=16, le=8192)] = 1920,
    duration_frames: Annotated[int, Field(ge=1, le=36_000)] = 90,
    track: Annotated[int, Field(ge=1, le=99, description="For the next step: the video track to place it on")] = 3,
    timecode: Annotated[str, Field(description="For the next step: where it starts")] = "01:00:00:00",
    alpha_mode: Literal["premultiplied", "straight"] = "premultiplied",
    slot: Annotated[str, Field(description="Name of the place in the edit; each render is a new version")] = "",
    job_id: Annotated[str, Field(description="Continue waiting for an earlier render")] = "",
    wait_seconds: Wait = 20,
) -> dict[str, Any]:
    """Render a transparent overlay with HyperFrames, Remotion, Manim or Blender on Windows itself (Node.js 22.19+, never WSL2) as RGBA
    pictures, then ProRes 4444 by one law (prores_ks, yuva444p10le, 16-bit alpha, qscale 9, vendor ap10), checked for real transparent
    pixels. WebM VP9 alpha and ProRes 422/HQ are refused. Remotion and Manim also need ENABLE_SCRIPT. The answer names the next call."""
    from .ingest import follow

    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "render_alpha_overlay")
    props = dict(props_json or {})
    bad = alpha.blocked(props)
    need(bad is None, "BAD_ARGUMENTS", f"Blocked format: {bad}. WebM VP9 alpha shows solid black in Resolve; ProRes 422/HQ has no alpha.",
         "Leave the format to this tool: it always makes ProRes 4444 with alpha.")  # fmt: skip
    entry = Path(entry_path).expanduser()
    need(entry.exists(), "NOT_FOUND", f"There is no {entry}.")
    work = a.config.data_subdir("overlays") / uuid.uuid4().hex[:10]
    cmd = alpha.command(engine, entry, props, fps, width, height, duration_frames, work, a.config)
    folder = external.slot_folder(a.config.subdir("generated"), slot or f"{engine}_overlay")
    have = external.versions(folder)
    number = (have[-1] if have else 0) + 1
    out = folder / f"v{number}.mov"
    folder.mkdir(parents=True, exist_ok=True)

    def done(_: str) -> dict[str, Any]:
        frames = alpha.pictures(work)[:duration_frames]
        alpha.encode(frames, fps, out)
        facts = alpha.verify(out)
        return {
            "file": str(out),
            "version": number,
            "frames_rendered": len(frames),
            "frames_wanted": duration_frames,
            "alpha": facts,
            "next": {
                "tool": "insert_ograf_or_lottie",
                "args": {
                    "package_path": str(out),
                    "timecode": timecode,
                    "duration_frames": duration_frames,
                    "track": track,
                    "alpha_mode": alpha_mode,
                },
            },  # fmt: skip
        }

    return await follow(
        a, a.rt.media.start(f"alpha {engine}", cmd, done, cwd=entry if entry.is_dir() else entry.parent), wait_seconds, "render_alpha_overlay"
    )


# ---------------------------------------------------------------------- 3. ffmpeg master
@tool("fairlight", write=True, tokenless=True, offline=True, timeout=45, title="Master audio with ffmpeg")
def audio_master_ffmpeg(
    c: Ctx,
    voice: Annotated[str, Field(description="Voice-over or dialogue file")],
    music: Annotated[str, Field(description="Music file, ducked under the voice; empty = voice only")] = "",
    denoise: Annotated[bool, Field(description="Add afftdn noise reduction on the voice")] = False,
    lufs: Annotated[float, Field(ge=-36, le=-5)] = -14.0,
    true_peak: Annotated[float, Field(ge=-9, le=0)] = -1.0,
    lra: Annotated[float, Field(ge=1, le=20)] = 7.0,
    out_name: Annotated[str, Field(description="File name of the master (.wav); empty = from the voice file")] = "",
) -> dict[str, Any]:
    """Master outside Resolve, because Fairlight's mixer and Deliver's loudness setting cannot be scripted: high-pass 80 Hz (and optional
    noise reduction) on the voice, the music ducked by the voice (sidechain compressor), mixed without halving (normalize=0), then
    two-pass loudnorm to the target and ebur128 proof of LUFS and true peak. Writes a 48 kHz stereo WAV; the answer names the next calls."""
    name = re.sub(r"[^\w.-]", "_", out_name or f"{Path(voice).stem}_master") + ("" if out_name.lower().endswith(".wav") else ".wav")
    out = c.rt.config.subdir("audio_master") / name
    need(not out.exists(), "FILE_EXISTS", f"{out} exists already.", "Choose another out_name.")
    res = mastering.master(Path(voice).expanduser(), Path(music).expanduser() if music else None, out, lufs, true_peak, lra, denoise, timeout=40)
    res["next"] = "import_media paths=[file], then append_clips with media='audio' on a free audio track; check with measure_audio."
    return res


# ---------------------------------------------------------------------- 4. clip-level DRX with read-back
def cube_size(path: Path) -> int | None:
    """LUT_3D_SIZE of a .cube file (None for a 1D LUT or no header)."""
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"\s*LUT_3D_SIZE\s+(\d+)", line)
            if m:
                return int(m.group(1))
            if re.match(r"\s*-?\d", line):
                break
    return None


def lut_dirs(extra: list[str]) -> list[Path]:
    env = [p for name in ("RESOLVE_STUDIO_MCP_LUT_DIRS", "RESOLVE_LUT_DIRS") for p in os.environ.get(name, "").split(os.pathsep) if p.strip()]
    return [Path(p).expanduser() for p in [*extra, *env]] + [lut_folder()]


def luts_in_drx(drx: Path, dirs: list[Path]) -> list[dict[str, Any]]:
    """The .cube LUTs a .drx names, where they are, and their 3D size."""
    text = drx.read_bytes().decode("latin-1", "replace")
    names = sorted({m.strip().strip('"').replace("\\", "/").split("/")[-1] for m in re.findall(r"[\w\-. /\\:]+\.cube", text, re.I)})
    out = []
    for n in names:
        found = next((p for d in dirs if d.is_dir() for p in d.rglob(n)), None)
        out.append({"lut": n, "file": str(found) if found else None, "size": cube_size(found) if found else None})
    return out


@tool("color", destructive=True, title="Safe DRX grade")
def apply_drx_safe(
    c: Ctx,
    drx_path: Annotated[str, Field(description="The .drx grade (a still exported from the gallery)")],
    item: Gradable = "current",
    grade_mode: Annotated[Literal["none", "source_timecode", "start_frames"], Field(description="How keyframes line up")] = "none",
    all_layers: Annotated[bool, Field(description="Apply to every node-stack layer (21.1.1+)")] = True,
    cdl: Annotated[dict[str, Any] | None, Field(description="Then this CDL on node 'node': {slope, offset, power, saturation}")] = None,
    node: Annotated[int, Field(ge=1)] = 1,
    extra_lut_dirs: Annotated[list[str], Field(description="More folders to look for the .cube LUTs the .drx names")] = [],  # noqa: B006
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Apply a .drx grade on the clip's own node graph (never the color group's pre-clip graph, reported to answer False on 21.2), after
    checking that every .cube LUT it names is at least 33x33x33 (smaller ones band). Then reads back every node: enabled (GetNodeEnabled)
    and its CDL (GetCDL), optionally writes a CDL, and says verified, mismatch or unverifiable. Replacing a grade needs the user's yes."""
    path = Path(drx_path).expanduser()
    need(path.is_file() and path.suffix.lower() == ".drx", "NOT_FOUND", f"There is no .drx file {path}.")
    luts = luts_in_drx(path, lut_dirs(extra_lut_dirs))
    small = [x for x in luts if x["size"] is not None and x["size"] < 33]
    need(not small, "BAD_ARGUMENTS", f"LUT {small[0]['lut'] if small else ''} is {small[0]['size'] if small else 0}^3; below 33^3 it bands.",
         "Use a 33^3 or 65^3 version of the LUT.")  # fmt: skip
    it, kind = c.any(item, GRADED)
    need(kind == "TimelineItem", "BAD_ARGUMENTS", "apply_drx_safe works on timeline clips.", "Use apply_grade for photos.")
    graph = graph_of(c, item, "clip", 0)
    before = node_rows(c, graph)
    can_cdl = apiflags.available(c.rt.index, c.rt.conn.version, "TimelineItem.GetCDL") or (
        not c.rt.index.available and c.supported(it, kind, "GetCDL")
    )
    cdl_before = {r["node"]: c.json(c.api(it, "TimelineItem.GetCDL", r["node"])) for r in before} if can_cdl else {}
    c.ask("replace the clip's grade with a .drx file", clip=c.api(it, "TimelineItem.GetName"), file=str(path), nodes_now=len(before),
          luts=[x["lut"] for x in luts])  # fmt: skip
    applied = c.api(
        graph, "Graph.ApplyGradeFromDRX", str(path), {"none": 0, "source_timecode": 1, "start_frames": 2}[grade_mode], all_layers, allow_false=True
    )
    if applied is False:
        raise ResolveError("CALL_FAILED", "Resolve refused the .drx (ApplyGradeFromDRX answered False).", "Open the Color page and try again.")
    after_graph = graph_of(c, item, "clip", 0)  # Resolve makes a new graph
    after = node_rows(c, after_graph)
    cdl_after = {r["node"]: c.json(c.api(it, "TimelineItem.GetCDL", r["node"])) for r in after} if can_cdl else {}
    changed = len(after) != len(before) or cdl_after != cdl_before or [r.get("label") for r in after] != [r.get("label") for r in before]
    status = "unverifiable" if not after else ("verified" if changed else "unchanged")
    out: dict[str, Any] = {
        "nodes_before": len(before),
        "nodes": [{**r, **({"cdl": cdl_after.get(r["node"])} if can_cdl else {})} for r in after],
        "luts": luts,
        "status": status,
        "note": "unchanged: the clip already had this grade, or Resolve kept the old one; look at it with vision_inspect_frame"
        if status == "unchanged"
        else "",
    }
    if cdl:
        out["cdl"] = set_cdl(c, it, kind, node, cdl)
    return out
