"""photo: albums and photos of the Photo page (Resolve 21.1.2 and newer)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import need
from ..registry import tool
from ..serialize import page as paginate
from .common import ClipRefs, Color16, Confirm, MarkerColor, missing
from .vision import MaxSize, frame_file, picture

Album = Annotated[str, Field(description="Photo album handle or name; 'current' = the open one")]


@tool("photo")
def get_photos(
    c: Ctx,
    album: Annotated[str, Field(description="Album handle or name; 'current'; empty = list the albums")] = "",
    photo: Annotated[str, Field(description="Show one photo (handle) in full")] = "",
    limit: int = 100,
    cursor: int = 0,
) -> dict[str, Any]:
    """Photo albums of the project, the photos in one, or everything about one photo (rating, flags, crop, rotation, look)."""
    p = c.project
    if photo:
        ph, _ = c.any(photo, ("PhotoAlbumItem",))
        return {
            **(c.ref(ph, "PhotoAlbumItem") or {}),
            "unique_id": c.api(ph, "PhotoAlbumItem.GetUniqueId"),
            "rating": c.api(ph, "PhotoAlbumItem.GetRatings"),
            "flags": c.api(ph, "PhotoAlbumItem.GetFlagList"),
            "clip_color": c.api(ph, "PhotoAlbumItem.GetClipColor"),
            "properties": c.json(c.api(ph, "PhotoAlbumItem.GetProperties")),
            "media": c.ref(c.api(ph, "PhotoAlbumItem.GetMediaPoolItem"), "MediaPoolItem"),
        }
    if not album:
        n = int(c.api(p, "Project.GetPhotoAlbumCount") or 0)
        cur = c.api(p, "Project.GetCurrentPhotoAlbum")
        return {
            "current": c.ref(cur, "PhotoAlbum"),
            "albums": [c.ref(c.api(p, "Project.GetPhotoAlbumByIndex", i), "PhotoAlbum") for i in range(1, n + 1)],
        }
    al = c.album(album)
    current = c.api(al, "PhotoAlbum.GetCurrentItem")
    rows = [
        {**(c.ref(ph, "PhotoAlbumItem") or {}), "rating": c.api(ph, "PhotoAlbumItem.GetRatings")} for ph in c.api(al, "PhotoAlbum.GetPhotoList") or []
    ]
    return {
        "album": c.ref(al, "PhotoAlbum"),
        "unique_id": c.api(al, "PhotoAlbum.GetUniqueId"),
        "media_pool_item": c.ref(c.api(al, "PhotoAlbum.GetMediaPoolItem"), "MediaPoolItem"),
        "current": c.ref(current, "PhotoAlbumItem"),
        "nodes": c.api(c.api(al, "PhotoAlbum.GetNodeGraph"), "Graph.GetNumNodes"),
        **paginate(rows, limit, cursor),
    }


@tool("photo", destructive=True)
def manage_photos(
    c: Ctx,
    action: Literal["create_album", "open_album", "rename_album", "delete_album", "add_photos", "remove_photos", "grab_still", "grab_all_stills"],
    album: Album = "current",
    name: str = "",
    clips: ClipRefs = [],  # noqa: B006
    photos: Annotated[list[str], Field(description="Photo handles")] = [],
    confirm: Confirm = False,  # noqa: B006
) -> dict[str, Any]:
    """Photo albums: create (empty or from media pool stills), open, rename, delete, add or remove photos, grab stills. Deleting needs
    the user's agreement. On 21.2 add_photos may add nothing (Resolve bug): create a new album from the photos instead."""
    if action == "create_album":
        missing(name=name)
        made = (
            c.api(c.pool, "MediaPool.CreatePhotoAlbumFromPhotos", name, c.clips(clips))
            if clips
            else c.api(c.pool, "MediaPool.CreateEmptyPhotoAlbum", name)
        )
        need(made, "CALL_FAILED", "The album was not created.")
        return {"album": c.ref(made, "PhotoAlbum"), "photos": len(c.api(made, "PhotoAlbum.GetPhotoList") or [])}
    al = c.album(album)
    if action == "open_album":
        return {"opened": c.api(c.project, "Project.SetCurrentPhotoAlbum", al)}
    if action == "rename_album":
        missing(name=name)
        return {"verify": c.put(al, "PhotoAlbum.SetName", name)}
    if action == "delete_album":
        c.ask("delete a photo album", album=c.api(al, "PhotoAlbum.GetName"), photos=len(c.api(al, "PhotoAlbum.GetPhotoList") or []))
        return {"deleted": c.api(c.pool, "MediaPool.DeletePhotoAlbums", [al])}
    before = len(c.api(al, "PhotoAlbum.GetPhotoList") or [])
    if action == "add_photos":
        missing(clips=clips)
        c.api(c.project, "Project.SetCurrentPhotoAlbum", al)
        c.api(c.pool, "MediaPool.AddToPhotoAlbum", c.clips(clips), allow_false=True)
    elif action == "remove_photos":
        missing(photos=photos)
        objs = [c.any(p, ("PhotoAlbumItem",))[0] for p in photos]
        c.ask("remove photos from an album", photos=[c.api(o, "PhotoAlbumItem.GetName") for o in objs])
        c.api(al, "PhotoAlbum.DeletePhotos", objs)
    elif action == "grab_still":
        return {"grabbed": c.api(al, "PhotoAlbum.GrabStill") is not None}
    else:
        return {"grabbed": len(c.api(al, "PhotoAlbum.GrabAllStills") or [])}
    after = len(c.api(al, "PhotoAlbum.GetPhotoList") or [])
    return {"photos_before": before, "photos_now": after, "verify": "verified" if after != before else "silent_failure"}


@tool("photo", write=True)
def set_photo(
    c: Ctx,
    photos: Annotated[list[str], Field(min_length=1, description="Photo handles")],
    name: str = "",
    rating: Annotated[int | None, Field(ge=0, le=5)] = None,
    properties: Annotated[
        dict[str, Any] | None,
        Field(description="{Pan, Tilt, ZoomX, RotationAngle, CropRatio: '16X9', SourceLookType: 'WARM', ImageOrientation: '90_DEG_RIGHT' ...}"),
    ] = None,
    clip_color: Annotated[Color16 | None, Field(description="'' removes it")] = None,
    add_flags: list[MarkerColor] = [],
    clear_flags: bool = False,  # noqa: B006
    burn_in_preset: str = "",
) -> dict[str, Any]:
    """Change photos: rating, name, position, crop, rotation, look, color, flags. Read back. For grading use the color tools with the
    photo's handle."""
    prefixes = {"CropRatio": "PHOTO_CROP_RATIO_", "SourceLookType": "PHOTO_LOOK_", "ImageOrientation": "PHOTO_ORIENTATION_"}
    out = []
    for h in photos:
        ph, _ = c.any(h, ("PhotoAlbumItem",))
        r: dict[str, Any] = {}
        if name:
            r["name"] = c.put(ph, "PhotoAlbumItem.SetName", name)
        if rating is not None:
            r["rating"] = c.put(ph, "PhotoAlbumItem.SetRatings", rating)
        if properties:
            r["properties"] = c.put(
                ph,
                "PhotoAlbumItem.SetProperties",
                {k: c.enum(v, prefixes[k]) if k in prefixes and isinstance(v, str) else c.consts(v) for k, v in properties.items()},
            )
        if clip_color:
            r["clip_color"] = c.put(ph, "PhotoAlbumItem.SetClipColor", clip_color)
        elif clip_color == "":
            c.api(ph, "PhotoAlbumItem.ClearClipColor")
            r["clip_color"] = {"now": ""}
        if clear_flags:
            c.api(ph, "PhotoAlbumItem.ClearFlags", "All")
        for color in add_flags:
            c.api(ph, "PhotoAlbumItem.AddFlag", color)
        if clear_flags or add_flags:
            r["flags"] = c.api(ph, "PhotoAlbumItem.GetFlagList")
        if burn_in_preset:
            r["burn_in"] = c.api(ph, "PhotoAlbumItem.LoadBurnInPreset", burn_in_preset)
        need(r, "BAD_ARGUMENTS", "Nothing to change was given.")
        out.append({**(c.ref(ph, "PhotoAlbumItem") or {}), "results": r})
    return {"photos": out}


@tool("photo")
def photo_sheet(
    c: Ctx,
    photos: Annotated[list[int], Field(min_length=1, max_length=64, description="Photo numbers in the album, from 1")],
    album: Album = "current",
    max_size: MaxSize = 1600,
) -> Any:
    """Many photos of an album in one picture, for a quick look (Resolve 21.2+)."""
    al = c.album(album)
    path = frame_file(c, "jpg")
    res = (
        c.api(
            al,
            "PhotoAlbum.ExportThumbnails",
            photos,
            {"outputType": "file", "filePath": str(path), "encodedImageFormat": "jpg", "maxDimension": max_size},
        )
        or {}
    )
    need(res.get("success") and path.is_file(), "CALL_FAILED", f"Resolve made no picture: {res.get('error') or 'no reason given'}.")
    return picture(path, max_size, photos=photos)


@tool("photo", write=True, timeout=300)
def render_photos(
    c: Ctx,
    action: Literal["settings", "quick_export"],
    preset: str = "",
    folder: str = "",
    file_name: str = "",
    settings: Annotated[
        dict[str, Any] | None,
        Field(description="settings: PhotoRenderSettings fields, e.g. {Format: 'JPEG', ScaleMode: 'LONG_SIDE', ScaleLongSide: 2048}"),
    ] = None,
) -> dict[str, Any]:
    """Export photos of the open album: set the photo render settings (then use render_jobs add and start), or Quick Export with a preset."""
    prefixes = {
        "Format": "PHOTO_FORMAT_",
        "AutoQualityLevel": "PHOTO_AUTO_QUALITY_",
        "TiffCompressionType": "PHOTO_TIFF_COMPRESSION_",
        "ScaleMode": "PHOTO_SCALE_",
        "ResolutionUnit": "PHOTO_RESOLUTION_UNIT_",
    }
    target = folder or str(c.rt.config.subdir("photos"))
    c.rt.safety.check_write_path(target)
    values = {
        "TargetDir": target,
        **({"CustomName": file_name} if file_name else {}),
        **{k: c.enum(v, prefixes[k]) if k in prefixes and isinstance(v, str) else v for k, v in (settings or {}).items()},
    }
    if action == "settings":
        return {"set": c.api(c.project, "Project.SetPhotoRenderSettings", values), "folder": target}
    missing(preset=preset, file_name=file_name)
    return {"status": c.json(c.api(c.project, "Project.RenderPhotosWithQuickExport", preset, values)), "folder": target}
