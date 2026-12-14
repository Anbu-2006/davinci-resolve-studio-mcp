"""vision: pictures of the viewer, so the AI can see what it did."""

from __future__ import annotations

import io
import time
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from .common import TimelineRef

MaxSize = Annotated[int, Field(ge=128, le=2048, description="Longest side of the picture in pixels")]
VIEWABLE = ("Timeline", "TimelineItem", "MediaPoolItem", "PhotoAlbumItem")
LIMIT = 700_000  # bytes; larger pictures are refused by some AI apps


class Picture(dict):
    """A result that carries pictures for the AI next to its facts."""

    def __init__(self, data: bytes, mime: str, **facts: Any) -> None:
        super().__init__(facts)
        self.pictures: list[tuple[bytes, str]] = [(data, mime)] if data else []
        self.links: list[str] = []
        self.embedded: list[tuple[str, str]] = []  # (uri, text): EmbeddedResource items (only the payload test uses them)

    @property
    def data(self) -> bytes:
        return self.pictures[0][0]


def shrink(path: Path, max_size: int) -> tuple[bytes, str, int, int]:
    """Make a picture small enough for AI apps (JPEG)."""
    from PIL import Image

    with Image.open(path) as img:
        img = img.convert("RGB")
        img.thumbnail((max_size, max_size))
        for quality in (88, 75, 60, 45):
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=quality)
            if buf.tell() <= LIMIT:
                break
        return buf.getvalue(), "image/jpeg", img.width, img.height


def frame_file(c: Ctx, ending: str) -> Path:
    folder = c.rt.config.data_subdir("frames")
    for old in sorted(folder.glob("rsmcp_*"), key=lambda f: f.stat().st_mtime)[:-40]:  # only this server's own pictures
        old.unlink(missing_ok=True)
    return folder / f"rsmcp_{time.strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:6]}.{ending}"


def picture(path: Path, max_size: int, **facts: Any) -> Picture:
    need(
        path.is_file() and path.stat().st_size,
        "CALL_FAILED",
        "Resolve wrote no picture.",
        "Open a timeline with a clip under the playhead and try again.",
    )
    data, mime, w, h = shrink(path, max_size)
    pic = Picture(data, mime, file=str(path), width=w, height=h, **facts)
    pic.links.append(str(path))
    return pic


def write_frame(c: Ctx, obj: Any, kind: str, frame: int, max_size: int) -> Path:
    path = frame_file(c, "jpg")
    opts = {"outputType": "file", "filePath": str(path), "encodedImageFormat": "jpg"}
    if "maxDimension" in {f["name"] for f in c.rt.index.typed_dicts.get("ExportFrameOptions", {}).get("fields", [])}:
        opts["maxDimension"] = max_size
    if kind == "PhotoAlbumItem":
        res = c.api(obj, "Timeline|TimelineItem|MediaPoolItem|PhotoAlbumItem.ExportFrame", opts, kind=kind) or {}
    else:
        res = c.api(obj, "Timeline|TimelineItem|MediaPoolItem|PhotoAlbumItem.ExportFrame", frame, opts, kind=kind) or {}
    need(
        res.get("success") and path.is_file(),
        "CALL_FAILED",
        f"Resolve made no picture: {res.get('error') or 'no reason given'}.",
        "Frames count from 0 at the start of the timeline or clip: check the number.",
    )
    return path


@tool("vision")
def export_current_frame(c: Ctx, max_size: MaxSize = 1280) -> Any:
    """See the viewer: returns a picture of the frame at the playhead of the open timeline, with grades, titles and effects.
    Use it to check your work."""
    tl = c.timeline()
    path = frame_file(c, "png")
    facts = {"timeline": tl.GetName(), "timecode": c.api(tl, "Timeline.GetCurrentTimecode"), "project": c.project_name()}
    c.api(c.project, "Project.ExportCurrentFrameAsStill", str(path))
    end = time.monotonic() + 5
    while not (path.is_file() and path.stat().st_size) and time.monotonic() < end:
        time.sleep(0.1)
    if not path.is_file() and c.supported(tl, "Timeline", "ExportFrame"):  # second way
        path = write_frame(c, tl, "Timeline", playhead_offset(c, tl), max_size)
    return picture(path, max_size, **facts)


def timecode_frames(tc: str, fps: float) -> int:
    """Frame number of a timecode; drop-frame (';') counts like broadcast timecode."""
    parts = [int(x) for x in tc.replace(";", ":").split(":") if x.isdigit()]
    need(len(parts) == 4, "BAD_ARGUMENTS", f"'{tc}' is not a timecode like 01:00:05:00.")
    base = round(fps)
    h, m, s, f = parts
    total = ((h * 60 + m) * 60 + s) * base + f
    if ";" in tc and base in (30, 60):
        minutes = h * 60 + m
        total -= (base // 15) * (minutes - minutes // 10)
    return total


def playhead_offset(c: Ctx, tl: Any, timecode: str = "") -> int:
    tc = timecode or c.api(tl, "Timeline.GetCurrentTimecode")
    rate = str((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24).split()[0]
    fps = float(rate)
    return max(0, timecode_frames(tc, fps) - timecode_frames(c.api(tl, "Timeline.GetStartTimecode"), fps))


@tool("vision")
def export_frame(
    c: Ctx,
    target: Annotated[str, Field(description="'timeline', or a handle of a timeline, timeline clip, media pool clip or photo")] = "timeline",
    timecode: Annotated[str, Field(description="For a timeline: the moment to look at, e.g. 01:00:05:00")] = "",
    frame: Annotated[int, Field(ge=0, description="Frame number from the start of the target (if no timecode)")] = 0,
    max_size: MaxSize = 1280,
) -> Any:
    """Picture of any frame, without moving the playhead: at a timecode of a timeline, or a frame of a clip or photo (Resolve 21.1.2+)."""
    obj, kind = c.any(target, VIEWABLE)
    if timecode:
        need(kind == "Timeline", "BAD_ARGUMENTS", "timecode only works with a timeline.", "Use frame for clips.")
        frame = playhead_offset(c, obj, timecode)
    return picture(write_frame(c, obj, kind, frame, max_size), max_size, target=target, frame=frame)


@tool("vision")
def contact_sheet(
    c: Ctx,
    frames: Annotated[list[int], Field(min_length=1, max_length=64, description="Frame numbers from the start of the target")],
    target: Annotated[str, Field(description="'timeline', or a handle of a timeline, timeline clip or media pool clip")] = "timeline",
    max_size: MaxSize = 1600,
) -> Any:
    """Many frames in one picture (Resolve 21.2+): a quick look over a whole timeline or clip."""
    obj, kind = c.any(target, ("Timeline", "TimelineItem", "MediaPoolItem"))
    return sheet_of(c, obj, kind, frames, max_size)


def sheet_of(c: Ctx, obj: Any, kind: str, frames: list[int], max_size: int) -> Picture:
    path = frame_file(c, "jpg")
    opts: dict[str, Any] = {"outputType": "file", "filePath": str(path), "encodedImageFormat": "jpg", "maxDimension": max_size}
    res = c.api(obj, "Timeline|TimelineItem|MediaPoolItem.ExportThumbnails", frames, opts, kind=kind) or {}
    need(res.get("success") and path.is_file(), "CALL_FAILED", f"Resolve made no picture: {res.get('error') or 'no reason given'}.")
    return picture(path, max_size, frames=frames, columns=res.get("columns"), rows=res.get("rows"))


@tool("vision")
def clip_thumbnail(c: Ctx) -> Any:
    """Small picture of the clip under the playhead. Only works on the Color page; use export_current_frame elsewhere."""
    raw = c.api(c.timeline(), "Timeline.GetCurrentClipThumbnailImage") or {}
    need(raw.get("data"), "CALL_FAILED", "Resolve gave no thumbnail.", "Open the Color page, or use export_current_frame.")
    import base64

    from PIL import Image

    w, h = int(raw["width"]), int(raw["height"])
    try:
        img = Image.frombytes("RGB", (w, h), base64.b64decode(raw["data"]))
    except ValueError as exc:
        raise ResolveError("CALL_FAILED", f"The thumbnail could not be read: {exc}.", "Use export_current_frame instead.") from exc
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return Picture(buf.getvalue(), "image/jpeg", width=w, height=h)


@tool("vision", write=True)
def grab_still(c: Ctx, all_clips: bool = False, frame: Literal["first", "middle"] = "middle", label: str = "") -> dict[str, Any]:
    """Save the current grade and picture as a still in the gallery (of every clip with all_clips). Needs the Color page."""
    gal = c.gallery
    album = need(c.api(gal, "Gallery.GetCurrentStillAlbum"), "NOT_FOUND", "There is no still album.")
    before = len(c.api(album, "GalleryStillAlbum.GetStills") or [])
    if all_clips:
        c.api(c.timeline(), "Timeline.GrabAllStills", 1 if frame == "first" else 2)
    else:
        still = need(
            c.api(c.timeline(), "Timeline.GrabStill"), "CALL_FAILED", "No still was grabbed.", "Open the Color page with a clip under the playhead."
        )
        if label:
            c.api(album, "GalleryStillAlbum.SetLabel", still, label)
    after = len(c.api(album, "GalleryStillAlbum.GetStills") or [])
    return {
        "album": c.api(gal, "Gallery.GetAlbumName", album),
        "stills_before": before,
        "stills_now": after,
        "verify": "verified" if after > before else "silent_failure",
    }


# ------------------------------------------------------------------------------------ Phase 4: live eyes (background capture)
ScreenPanel = Literal["viewer", "timeline", "inspector", "nodes", "scopes", "mixer", "full_resolve"]


def _screen_pic(c: Ctx, img: Any, max_size: int = 1600, **facts: Any) -> Picture:
    """One screen picture: saved in the server's frames folder, its path in the text (never over 2,576 px)."""
    from .. import wincap

    data = wincap.jpeg(img, max_size)
    path = frame_file(c, "jpg")
    path.write_bytes(data)
    pic = Picture(data, "image/jpeg", file=str(path), **facts)
    pic.links.append(str(path))
    return pic


def _window(c: Ctx) -> int:
    from .. import screen, wincap

    wincap.windows_only()
    return screen.Window().handle


def _page(c: Ctx) -> str:
    try:
        return str(c.api(c.app, "Resolve.GetCurrentPage") or "edit")
    except ResolveError:
        return "edit"


def _grab(c: Ctx) -> Any:
    from .. import wincap

    img = wincap.capture(_window(c))
    if wincap.is_black(img):
        raise ResolveError(
            "CALL_FAILED", "The picture of Resolve's window came back black (its GPU picture cannot be read this way here).",
            "Use export_frame for the viewer; the better capture engine needs a dependency card (Phase 9).",
        )  # fmt: skip
    return img


def _live(c: Ctx) -> Any:
    from .. import wincap

    ring = c.rt.__dict__.get("live_ring")
    if ring is None:
        handle = _window(c)
        ring = wincap.Ring(grab=lambda: wincap.capture(handle))
        c.rt.__dict__["live_ring"] = ring
    return ring


@tool("vision", gate="enable_ui_look", timeout=30)
def screen_now(c: Ctx, panel: ScreenPanel = "viewer", max_size: Annotated[int, Field(ge=320, le=2576)] = 1600) -> Any:
    """What Resolve's window shows NOW, taken in the background (Resolve may stay behind other windows; it is never brought to the
    front). For what is SET and shown in the UI; for final picture quality use export_frame. Panel crops follow the standard layout."""
    from .. import wincap

    page = _page(c)
    img = _grab(c)
    part, exact = wincap.crop(img, page, panel)
    c.rt.__dict__["last_look"] = img
    pic = _screen_pic(c, part, max_size, page=page, panel=panel, crop=exact, size=list(part.size))
    return pic


@tool("vision", gate="enable_ui_look", timeout=30)
def what_changed(c: Ctx, panel: ScreenPanel = "full_resolve") -> Any:
    """The picture now, with boxes around what changed since the last screen_now or what_changed, and one line saying where."""
    from .. import wincap

    page = _page(c)
    img = _grab(c)
    before = c.rt.__dict__.get("last_look")
    c.rt.__dict__["last_look"] = img
    if before is None or before.size != img.size:
        part, exact = wincap.crop(img, page, panel)
        return _screen_pic(c, part, summary="First look: nothing to compare with yet.", page=page, crop=exact)
    a, _ = wincap.crop(before, page, panel)
    b, exact = wincap.crop(img, page, panel)
    ratio, boxes = wincap.change(a, b)
    where = []
    for name in wincap.PANELS.get(page, {}):
        pa, _ = wincap.crop(before, page, name)
        pb, _ = wincap.crop(img, page, name)
        r, _ = wincap.change(pa, pb)
        if r >= 0.02:
            where.append(f"{name} {r:.0%}")
    text = f"{ratio:.0%} of the {panel} changed" + (f"; by panel: {', '.join(where)}" if where else "; no panel changed") + "."
    return _screen_pic(c, wincap.mark(b, boxes), summary=text, page=page, crop=exact, boxes=boxes)


@tool("vision", gate="enable_ui_look", timeout=45)
def live_eyes(
    c: Ctx,
    action: Literal["start", "stop", "events", "strip"],
    seconds: Annotated[float, Field(ge=1, le=30, description="events, strip: the last N seconds")] = 10,
    cells: Annotated[int, Field(ge=2, le=12, description="strip: pictures in the strip")] = 6,
) -> Any:
    """Live mode: a picture of Resolve's window every second in the background, kept for 30 s. events: what changed, as text
    lines (almost no tokens while you wait). strip: ONE picture of the last seconds. Stops by itself when Resolve closes."""
    from .. import wincap

    ring = _live(c)
    if action == "start":
        ring.start()
        return {"live": True, "every_s": ring.every, "keeps_s": ring.seconds, "next": "live_eyes action=events seconds=10"}
    if action == "stop":
        ring.stop()
        return {"live": False}
    got = ring.since(seconds)
    need(got, "NOT_FOUND", "No pictures in that time.", "live_eyes action=start, then wait a few seconds.")
    if action == "events":
        page = _page(c)
        tc = None
        try:
            tl = c.api(c.project, "Project.GetCurrentTimeline")
            tc = str(c.api(tl, "Timeline.GetCurrentTimecode")) if tl else None
        except ResolveError:
            pass
        lines = wincap.events(got, page)
        return {"page": page, "timecode_now": tc, "samples": len(got), "events": lines or ["nothing changed"], "live": ring.running}
    step = max(1, len(got) // cells)
    chosen = got[::step][:cells]
    sheet = wincap.grid_sheet([(time.strftime("%H:%M:%S", time.localtime(s.t)), s.img) for s in chosen], columns=min(3, len(chosen)))
    return _screen_pic(c, sheet, cells=len(chosen), order="left to right, top to bottom", seconds=seconds)


@tool("vision", write=True, gate="enable_ui_look", timeout=45)
def watch(
    c: Ctx,
    timeline: TimelineRef,
    start: Annotated[int, Field(ge=0, description="First frame, counted from 0 at the start of the timeline")] = 0,
    frames: Annotated[int, Field(ge=2, le=600, description="How many frames to watch")] = 48,
    cells: Annotated[int, Field(ge=4, le=16)] = 12,
    panel: ScreenPanel = "viewer",
) -> Any:
    """Watch a part of the timeline like a person: the server steps the playhead (no keys, no clicks), takes a background picture of
    the viewer at each step, and returns ONE timestamped grid plus a motion summary. The playhead is put back afterwards."""
    from .. import wincap
    from .common import timecode_of

    tl = c.timeline(timeline)
    fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
    drop = ";" in str(c.api(tl, "Timeline.GetStartTimecode") or "")
    first = int(c.api(tl, "Timeline.GetStartFrame"))
    back = str(c.api(tl, "Timeline.GetCurrentTimecode"))
    page = _page(c)
    shots: list[tuple[str, Any]] = []
    t0 = time.monotonic()
    try:
        for n in range(cells):
            f = start + round(n * (frames - 1) / max(1, cells - 1))
            c.api(tl, "Timeline.SetCurrentTimecode", timecode_of(first + f, fps, drop))
            time.sleep(0.12)  # the viewer redraws
            part, _ = wincap.crop(_grab(c), page, panel)
            shots.append((f"f{f}  {f / fps:.2f}s", part))
            if time.monotonic() - t0 > 35:
                break
    finally:
        c.api(tl, "Timeline.SetCurrentTimecode", back, allow_false=True)
    moves = [wincap.change(a[1], b[1])[0] for a, b in zip(shots, shots[1:])]
    still = sum(1 for m in moves if m < 0.02)
    summary = (f"{len(shots)} pictures over {frames} frames; picture changed between {len(moves) - still} of {len(moves)} steps"
               f" (average {sum(moves) / max(1, len(moves)):.0%}).")  # fmt: skip
    return _screen_pic(c, wincap.grid_sheet(shots), summary=summary, motion=[round(m, 3) for m in moves], page=page)


ViewCorner = Literal["top_right", "top_left", "bottom_right", "bottom_left"]


def _view_window() -> bool:
    """Is the agent view's window there? (FindWindow by its class: no input, nothing activated.)"""
    import ctypes

    return bool(ctypes.windll.user32.FindWindowW("RSMCPAgentView", None))


@tool("vision", gate="enable_ui_look", offline=True, timeout=20)
def agent_view(c: Ctx, action: Literal["show", "hide", "move", "pin", "unpin", "status"], corner: ViewCorner = "top_right") -> dict[str, Any]:
    """A small window for the PERSON: what the AI sees of Resolve, the AI's cursor and clicks, and a frame around Resolve (amber =
    the AI works, blue = it waits for the person). Clicks go through it and it never takes the focus. show/hide; move to a corner;
    pin = always on top."""
    import os
    import subprocess
    import sys

    from .. import agentview, wincap

    wincap.windows_only()
    data = c.rt.config.data_dir
    st = agentview.read_state(data)
    running = bool(st.get("run")) and agentview.alive(int(st.get("pid") or 0))
    if action == "show":
        if running:
            st = agentview.write_state(data, hidden=False, corner=corner)
        else:
            agentview.write_state(data, run=True, hidden=False, corner=corner, pid=0)  # first: the view ends at once without it
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
            p = subprocess.Popen(  # noqa: S603 - our own module, fixed arguments
                [sys.executable, "-m", "resolve_studio_mcp.agentview", str(data), str(os.getpid())],
                creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )  # fmt: skip
            st = agentview.write_state(data, pid=p.pid)
        seen = False
        for _ in range(20):
            if seen := _view_window():
                break
            time.sleep(0.1)
        return {"shown": True, "corner": st["corner"], "pinned": st["pinned"], "verify": "verified" if seen else "unverifiable",
                "note": "Click-through, never takes the focus; the person can ask to hide or move it."}  # fmt: skip
    need(running or action == "status", "NOT_FOUND", "The agent view is not open.", "agent_view action=show.")
    if action == "hide":
        agentview.write_state(data, run=False)
        return {"shown": False, "verify": "verified"}
    if action == "move":
        st = agentview.write_state(data, corner=corner)
    elif action in ("pin", "unpin"):
        st = agentview.write_state(data, pinned=action == "pin")
    return {"shown": running and not st.get("hidden"), "corner": st.get("corner"), "pinned": st.get("pinned"),
            "waiting_for_person": float(st.get("waiting_until") or 0) > time.time()}  # fmt: skip
