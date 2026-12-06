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
