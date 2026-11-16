"""Stable handles for Resolve objects.

All methods here run on the connection's worker thread (they touch Resolve objects).

* Aliases (``resolve``, ``pm``, ``project``, ``pool``, ``timeline``, ``storage``, ``gallery``, ``fusion``,
  ``root_folder``, ``current_folder``) are resolved fresh on every use.
* Kinds with ``GetUniqueId`` get stable ids (``tl:<uid>``) and are re-located by uid when the cached object is stale.
* Other objects keep a locator (parent handle + method + args + element index) and are re-fetched on every use,
  which also covers objects Resolve invalidates (e.g. a Graph after ``ApplyGradeFromDRX``).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import errors as E

PREFIX = {
    "Resolve": "resolve", "ProjectManager": "pm", "Project": "proj", "MediaPool": "pool", "MediaStorage": "storage",
    "Gallery": "gallery", "Timeline": "tl", "TimelineItem": "ti", "MediaPoolItem": "mpi", "Folder": "fld",
    "Graph": "graph", "ColorGroup": "cg", "GalleryStillAlbum": "album", "GalleryStill": "still", "Effect": "fx",
    "PhotoAlbum": "palb", "PhotoAlbumItem": "pai", "FusionComp": "comp", "Fusion": "fusion",
}
UID_KINDS = {"Project", "Timeline", "TimelineItem", "MediaPoolItem", "Folder"}
PRIMITIVES = (str, int, float, bool, type(None), bytes)


def _pm(app: Any) -> Any:
    return app.GetProjectManager()


def _project(app: Any) -> Any:
    proj = _pm(app).GetCurrentProject()
    if not proj:
        raise E.ResolveStudioError(E.NOT_FOUND, "No project is open in Resolve.", fix="Open a project in Resolve.")
    return proj


def _timeline(app: Any) -> Any:
    tl = _project(app).GetCurrentTimeline()
    if not tl:
        raise E.ResolveStudioError(E.NOT_FOUND, "The current project has no current timeline.",
                                   fix="Create or open a timeline (call 'MediaPool.CreateEmptyTimeline').")
    return tl


ALIASES: dict[str, tuple[str, Callable[[Any], Any]]] = {
    "resolve": ("Resolve", lambda app: app),
    "pm": ("ProjectManager", _pm),
    "project": ("Project", _project),
    "pool": ("MediaPool", lambda app: _project(app).GetMediaPool()),
    "timeline": ("Timeline", _timeline),
    "storage": ("MediaStorage", lambda app: app.GetMediaStorage()),
    "gallery": ("Gallery", lambda app: _project(app).GetGallery()),
    "fusion": ("Fusion", lambda app: app.Fusion()),
    "root_folder": ("Folder", lambda app: _project(app).GetMediaPool().GetRootFolder()),
    "current_folder": ("Folder", lambda app: _project(app).GetMediaPool().GetCurrentFolder()),
}


def is_remote_object(value: Any) -> bool:
    return not isinstance(value, (*PRIMITIVES, list, tuple, dict))


@dataclass
class Entry:
    obj: Any
    kind: str
    uid: str | None = None
    locator: tuple | None = None  # (parent_handle, method, args, element_key)


class HandleTable:
    def __init__(self) -> None:
        self._entries: dict[str, Entry] = {}
        self._counter = itertools.count(1)

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        self._entries.clear()

    # ------------------------------------------------------------------ registration
    def register(self, obj: Any, kind: str | None, locator: tuple | None = None) -> str:
        kind = kind or "Object"
        prefix = PREFIX.get(kind, "obj")
        uid = None
        if kind in UID_KINDS:
            try:
                uid = str(obj.GetUniqueId())
            except Exception:  # noqa: BLE001
                uid = None
        if uid:
            handle = f"{prefix}:{uid}"
        else:
            # reuse an existing ephemeral handle for the same locator
            if locator is not None:
                for h, e in self._entries.items():
                    if e.locator == locator and e.kind == kind:
                        e.obj = obj
                        return h
            handle = f"{prefix}#{next(self._counter)}"
        self._entries[handle] = Entry(obj=obj, kind=kind, uid=uid, locator=locator)
        return handle

    # ------------------------------------------------------------------ lookup
    def kind_of(self, handle: str) -> str | None:
        if handle in ALIASES:
            return ALIASES[handle][0]
        entry = self._entries.get(handle)
        return entry.kind if entry else None

    def get(self, handle: str, app: Any) -> tuple[Any, str]:
        if handle in ALIASES:
            kind, getter = ALIASES[handle]
            obj = getter(app)
            if obj is None:
                raise E.ResolveStudioError(E.NOT_FOUND, f"'{handle}' is not available right now.")
            return obj, kind
        entry = self._entries.get(handle)
        if entry is None:
            raise E.ResolveStudioError(E.HANDLE_UNKNOWN, f"Unknown handle '{handle}'.",
                                       fix="Use a handle returned by an earlier call, or an alias: " + ", ".join(ALIASES))
        if entry.uid:
            try:
                if str(entry.obj.GetUniqueId()) == entry.uid:
                    return entry.obj, entry.kind
            except Exception:  # noqa: BLE001
                pass
            obj = relocate(app, entry.kind, entry.uid)
            if obj is None:
                raise E.ResolveStudioError(E.HANDLE_STALE, f"{entry.kind} '{handle}' no longer exists.",
                                           fix="It may have been deleted; look it up again with find or state_snapshot.")
            entry.obj = obj
            return obj, entry.kind
        if entry.locator is not None:
            obj = self._refetch(entry, app)
            if obj is not None:
                entry.obj = obj
                return obj, entry.kind
            raise E.ResolveStudioError(E.HANDLE_STALE, f"{entry.kind} '{handle}' could not be re-fetched.",
                                       fix="Fetch it again from its parent object.")
        return entry.obj, entry.kind

    def _refetch(self, entry: Entry, app: Any) -> Any:
        parent_handle, method, args, key = entry.locator  # type: ignore[misc]
        try:
            parent, _ = self.get(parent_handle, app)
            value = getattr(parent, method)(*args)
        except E.ResolveStudioError:
            return None
        except Exception:  # noqa: BLE001
            return None
        if key is None:
            return value
        try:
            if isinstance(value, dict):
                return value.get(key, value.get(str(key)))
            return value[key]
        except (IndexError, KeyError, TypeError):
            return None


# ---------------------------------------------------------------------- re-location by unique id
def _walk_folders(folder: Any):
    yield folder
    for sub in folder.GetSubFolderList() or []:
        yield from _walk_folders(sub)


def _timelines(project: Any):
    for i in range(1, int(project.GetTimelineCount() or 0) + 1):
        tl = project.GetTimelineByIndex(i)
        if tl:
            yield tl


def _items(timeline: Any):
    for track_type in ("video", "audio", "subtitle"):
        for idx in range(1, int(timeline.GetTrackCount(track_type) or 0) + 1):
            yield from timeline.GetItemListInTrack(track_type, idx) or []


def relocate(app: Any, kind: str, uid: str) -> Any:
    try:
        project = _project(app)
        if kind == "Project":
            return project if str(project.GetUniqueId()) == uid else None
        if kind == "Timeline":
            return next((t for t in _timelines(project) if str(t.GetUniqueId()) == uid), None)
        if kind == "TimelineItem":
            current = project.GetCurrentTimeline()
            order = [current] + [t for t in _timelines(project) if not current or t.GetUniqueId() != current.GetUniqueId()]
            for tl in order:
                if tl:
                    for item in _items(tl):
                        if str(item.GetUniqueId()) == uid:
                            return item
            return None
        root = project.GetMediaPool().GetRootFolder()
        for folder in _walk_folders(root):
            if kind == "Folder" and str(folder.GetUniqueId()) == uid:
                return folder
            if kind == "MediaPoolItem":
                for clip in folder.GetClipList() or []:
                    if str(clip.GetUniqueId()) == uid:
                        return clip
    except E.ResolveStudioError:
        return None
    except Exception:  # noqa: BLE001
        return None
    return None
