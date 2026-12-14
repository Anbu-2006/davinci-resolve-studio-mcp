"""advanced: precise addressing by unique id and a timeline copy that cannot hang Resolve (pro upgrade M1).

Both are in the 'advanced' toolset: the default toolset is at its limit of 40 tools (R24). The default tools get the same upgrades
on their own: handles (tl:, ti:) are found with Resolve 21.2.1's direct lookups, set_item start_edge/end_edge are checked against the
neighbours, and manage_timeline action=duplicate copies and reads back the timeline metadata.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from .. import apiflags, watchdogs
from ..editplan import free_name as ai_version_name
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import find_by_uid, timelines, track_items, uid
from ..registry import tool
from .common import TimelineRef


def bare(value: str, prefix: str) -> str:
    """'tl:abc' or 'abc' -> 'abc'."""
    value = value.strip()
    return value.split(":", 1)[1] if value.startswith(prefix + ":") else value


def place(c: Ctx, it: Any) -> dict[str, Any]:
    tt, idx = (list(c.api(it, "TimelineItem.GetTrackTypeAndIndex") or ["", 0]) + ["", 0])[:2]
    return {
        **(c.ref(it, "TimelineItem") or {}),
        "track": f"{tt}{idx}",
        "start": c.api(it, "TimelineItem.GetStart"),
        "end": c.api(it, "TimelineItem.GetEnd"),
    }


@tool("advanced", title="Find by unique id")
def resolve_by_uid(
    c: Ctx,
    timeline_uid: Annotated[str, Field(description="Unique id or handle (tl:...) of a timeline; empty = the open timeline")] = "",
    item_uids: Annotated[list[str], Field(description="Unique ids or handles (ti:...) of clips on that timeline")] = [],  # noqa: B006
) -> dict[str, Any]:
    """Find a timeline and its clips by unique id: with Resolve 21.2.1's direct lookups (Project.GetTimelineFromUniqueId,
    Timeline.GetItemsByUniqueIds) when they are there, else by walking the project. Ids stay right after ripples and trims; names and
    positions do not. Answers each clip's handle, track, start and end, and the ids that were not found."""
    proj = c.project
    direct_tl = apiflags.available(c.rt.index, c.rt.conn.version, "Project.GetTimelineFromUniqueId")
    direct_items = apiflags.available(c.rt.index, c.rt.conn.version, "Timeline.GetItemsByUniqueIds")
    if timeline_uid.strip():
        want = bare(timeline_uid, "tl")
        tl = c.api(proj, "Project.GetTimelineFromUniqueId", want) if direct_tl else find_by_uid(proj, "Timeline", want)
        tl = need(tl if tl is not None and uid(tl) == want else None, "NOT_FOUND", f"No timeline has the unique id '{want}'.",
                  "List the timelines with state_snapshot.")  # fmt: skip
    else:
        tl = need(c.api(proj, "Project.GetCurrentTimeline"), "NO_TIMELINE", "No timeline is open.")
    ids = [bare(x, "ti") for x in item_uids]
    found: dict[str, Any] = {}
    if ids and direct_items:
        got = c.api(tl, "Timeline.GetItemsByUniqueIds", ids) or []
        found = {u: it for u, it in zip(ids, list(got), strict=False) if it is not None and uid(it) == u}
    elif ids:
        have = {uid(it): it for _, _, it in track_items(tl)}
        found = {u: have[u] for u in ids if u in have}
    return {
        "timeline": c.ref(tl, "Timeline"),
        "items": [place(c, found[u]) for u in ids if u in found],
        "not_found": [u for u in ids if u not in found],
        "lookup": {
            "timeline": "direct (GetTimelineFromUniqueId)" if direct_tl and timeline_uid.strip() else "walk" if timeline_uid.strip() else "open",
            "items": "direct (GetItemsByUniqueIds)" if direct_items else "walk",
        },
    }


@tool("advanced", write=True, title="Safe timeline copy")
def safe_duplicate_timeline(
    c: Ctx,
    source_timeline_uid: Annotated[str, Field(description="Unique id or handle (tl:...) of the timeline to copy; empty = 'timeline'")] = "",
    target_name: Annotated[str, Field(description="Name of the copy; empty = '<name> AI vN'. A taken name gets _v2, _v3 ...")] = "",
    copy_metadata: Annotated[bool, Field(description="Copy settings, start timecode, marks, markers and track names, and read them back")] = True,
    timeline: TimelineRef = "current",
) -> dict[str, Any]:
    """Copy a timeline without the hang of a taken name: every timeline name is checked first (case-sensitive) and a taken name gets
    _v2, _v3. Then DuplicateTimeline, the metadata a scripted copy leaves out is copied and read back, and the original is opened
    again. The project is backed up (.drp) before the first change of the session."""
    src = c.timeline(f"tl:{bare(source_timeline_uid, 'tl')}" if source_timeline_uid.strip() else timeline)
    taken = watchdogs.timeline_names(c.project)
    wanted = target_name.strip() or ai_version_name(c, str(src.GetName()).split(" AI v")[0])
    name = watchdogs.free_name(taken, wanted)
    dup = c.api(src, "Timeline.DuplicateTimeline", name)
    if dup is None:
        raise ResolveError("CALL_FAILED", "Resolve did not copy the timeline.", "Check that the timeline is not locked, then try again.")
    metadata = watchdogs.copy_timeline_metadata(c, src, dup) if copy_metadata else {"status": "not copied (copy_metadata=false)"}
    c.open_timeline(src)  # Resolve opens the copy; the original stays the open one
    proj_key = uid(c.project) or str(c.project.GetName())
    return {
        "timeline": c.ref(dup, "Timeline"),
        "source": c.ref(src, "Timeline"),
        "name": name,
        **({"renamed_from": wanted} if name != wanted else {}),
        "metadata": metadata,
        "backup": c.backup or c.rt.backed_up.get(proj_key),
        "verification": "verified" if any(uid(t) == uid(dup) and t.GetName() == name for t in timelines(c.project)) else "mismatch",
    }
