"""Short, stable names for Resolve objects.

A handle is '<prefix>:<unique id>', for example 'ti:3f2c…'. Nothing has to be remembered for it to work: if the cached
object is gone, the object is found again by its unique id, even after the server or Resolve restarted.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Iterator
from typing import Any

from .errors import ResolveError

PREFIX = {
    "Timeline": "tl",
    "TimelineItem": "ti",
    "MediaPoolItem": "mpi",
    "Folder": "fld",
    "PhotoAlbum": "pal",
    "PhotoAlbumItem": "pai",
    "Project": "proj",
}
KIND = {v: k for k, v in PREFIX.items()}
TRACK_TYPES = ("video", "audio", "subtitle")


def is_remote_object(value: Any) -> bool:
    return not isinstance(value, (str, int, float, bool, type(None), bytes, list, tuple, dict))


def walk_folders(folder: Any) -> Iterator[Any]:
    yield folder
    for sub in folder.GetSubFolderList() or []:
        yield from walk_folders(sub)


def timelines(project: Any) -> Iterator[Any]:
    for i in range(1, int(project.GetTimelineCount() or 0) + 1):
        tl = project.GetTimelineByIndex(i)
        if tl:
            yield tl


def photo_albums(project: Any) -> Iterator[Any]:
    try:
        count = int(project.GetPhotoAlbumCount() or 0)
    except Exception:  # noqa: BLE001 - before 21.1.2 there are no albums
        count = 0
    for i in range(1, count + 1):
        album = project.GetPhotoAlbumByIndex(i)
        if album:
            yield album


def track_items(timeline: Any) -> Iterator[tuple[str, int, Any]]:
    for tt in TRACK_TYPES:
        for idx in range(1, int(timeline.GetTrackCount(tt) or 0) + 1):
            for item in timeline.GetItemListInTrack(tt, idx) or []:
                yield tt, idx, item


def uid(obj: Any) -> str | None:
    try:
        return str(obj.GetUniqueId()) or None
    except Exception:  # noqa: BLE001
        return None


class HandleTable:
    """Handle -> Resolve object, as a speed-up only (a miss finds the object again by its unique id). Bounded: the oldest entries
    go first, so a long session does not keep every object it ever listed (the 30-minute soak grew 47 % before this, GAP 26)."""

    LIMIT = 4096

    def __init__(self) -> None:
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self.fast: Callable[[str], bool] = lambda qualified: False  # set by the runtime: may this Resolve method be used?

    def _keep(self, handle: str, obj: Any) -> None:
        self._cache[handle] = obj
        self._cache.move_to_end(handle)
        while len(self._cache) > self.LIMIT:
            self._cache.popitem(last=False)

    def clear(self) -> None:
        self._cache.clear()

    def register(self, obj: Any, kind: str) -> str | None:
        u = uid(obj)
        if u is None or kind not in PREFIX:
            return None
        handle = f"{PREFIX[kind]}:{u}"
        self._keep(handle, obj)
        return handle

    @staticmethod
    def kind_of(handle: Any) -> str | None:
        return KIND.get(handle.split(":", 1)[0]) if isinstance(handle, str) and ":" in handle else None

    def get(self, handle: str, project: Any) -> Any:
        kind = self.kind_of(handle)
        if kind is None:
            raise ResolveError("NOT_FOUND", f"'{handle}' is not a handle.")
        wanted = handle.split(":", 1)[1]
        obj = self._cache.get(handle)
        if obj is not None and uid(obj) == wanted:
            self._cache.move_to_end(handle)
            return obj
        obj = find_by_uid(project, kind, wanted, self.fast)
        if obj is None:
            self._cache.pop(handle, None)
            raise ResolveError("HANDLE_STALE", f"{kind} '{handle}' is not in the open project.")
        self._keep(handle, obj)
        return obj


def by_unique_id(project: Any, kind: str, wanted: str, fast: Callable[[str], bool]) -> Any:
    """Resolve 21.2.1's direct lookups (Project.GetTimelineFromUniqueId, Timeline.GetItemsByUniqueIds). None when they are not
    there or find nothing; the caller then walks the project, so an older Resolve still works."""
    try:
        if kind == "Timeline" and fast("Project.GetTimelineFromUniqueId"):
            tl = project.GetTimelineFromUniqueId(wanted)
            return tl if tl is not None and uid(tl) == wanted else None
        if kind == "TimelineItem" and fast("Timeline.GetItemsByUniqueIds"):
            current = project.GetCurrentTimeline()
            order = ([current] if current else []) + [t for t in timelines(project) if not current or uid(t) != uid(current)]
            for tl in order:
                found = tl.GetItemsByUniqueIds([wanted]) or {}
                items = list(found.values()) if isinstance(found, dict) else list(found)
                hit = next((i for i in items if i is not None and uid(i) == wanted), None)
                if hit is not None:
                    return hit
    except Exception:  # noqa: BLE001 - any trouble with the new methods: walk instead
        return None
    return None


def find_by_uid(project: Any, kind: str, wanted: str, fast: Callable[[str], bool] | None = None) -> Any:
    def match(objs: Any) -> Any:
        return next((o for o in objs if uid(o) == wanted), None)

    if fast is not None and kind in ("Timeline", "TimelineItem"):
        hit = by_unique_id(project, kind, wanted, fast)
        if hit is not None:
            return hit

    if kind == "Project":
        return project if uid(project) == wanted else None
    if kind == "Timeline":
        return match(timelines(project))
    if kind == "TimelineItem":
        current = project.GetCurrentTimeline()
        order = ([current] if current else []) + [t for t in timelines(project) if not current or uid(t) != uid(current)]
        return next((found for tl in order if (found := match(i for _, _, i in track_items(tl)))), None)
    if kind == "PhotoAlbum":
        return match(photo_albums(project))
    if kind == "PhotoAlbumItem":
        return match(p for a in photo_albums(project) for p in a.GetPhotoList() or [])
    folders = walk_folders(project.GetMediaPool().GetRootFolder())
    if kind == "Folder":
        return match(folders)
    return match(c for f in folders for c in f.GetClipList() or [])
