"""edit: cuts, inserts and ripples that Resolve has no script command for, built from trims, moves and appends. Everything is read back."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import need
from ..handles import track_items, uid
from ..registry import tool
from .common import Confirm, FolderRef, ItemRef, TimelineRef, missing, pick

EVERYTHING = {"allClipAttributes": True, "allVideoAttributes": True, "allAudioAttributes": True}


def span(c: Ctx, it: Any) -> tuple[int, int]:
    return int(c.api(it, "TimelineItem.GetStart")), int(c.api(it, "TimelineItem.GetEnd"))


def lane(c: Ctx, it: Any) -> tuple[str, int]:
    kind, n = c.api(it, "TimelineItem.GetTrackTypeAndIndex")[:2]
    return str(kind), int(n)


def rate_of(c: Ctx, tl: Any) -> float:
    return float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)


def same_rate(c: Ctx, tl: Any, clip: Any) -> bool:
    try:
        fps = float(c.api(clip, "MediaPoolItem.GetClipProperty", "FPS") or 0)
    except (TypeError, ValueError):
        return True  # a sound file has no frame rate
    return not fps or abs(fps - rate_of(c, tl)) < 0.01


def place(c: Ctx, tl: Any, clip: Any, src_in: int, src_out: int, frame: int, track: tuple[str, int] | None, both: bool = False) -> Any:
    """Append one piece and check that it is really there."""
    info = pick(
        mediaPoolItem=clip,
        startFrame=src_in,
        endFrame=src_out,
        recordFrame=frame,
        trackIndex=track[1] if track else None,
        mediaType=None if both or track is None else {"video": 1, "audio": 2}[track[0]],
    )
    got = [g for g in c.api(c.pool, "MediaPool.AppendToTimeline", [info]) or [] if g is not None]
    there = {uid(i) for _, _, i in track_items(tl)}
    new = next((g for g in got if uid(g) in there), None)
    return need(new, "CALL_FAILED", "Resolve did not place the clip.", "Something may be in the way on that track. Look with get_timeline.")


def cut(c: Ctx, tl: Any, it: Any, frame: int) -> list[Any]:
    """Cut a clip and its linked sound at a timeline frame. Returns the new right-hand pieces."""
    s, e = span(c, it)
    need(s < frame < e, "BAD_ARGUMENTS", f"Frame {frame} is not inside the clip ({s} to {e}).")
    group = [it, *(c.api(it, "TimelineItem.GetLinkedItems") or [])]
    whole = [g for g in group if span(c, g) == (s, e)]  # a linked sound of another length cannot be cut at the same place
    need(len(whole) == len(group), "NOT_SUPPORTED_IN_THIS_VERSION", "The linked sound has another length.", "Unlink it first, or cut with the razor key.")
    plan = []
    for g in group:
        clip = c.api(g, "TimelineItem.GetMediaPoolItem")
        need(clip, "NOT_SUPPORTED_IN_THIS_VERSION", "Titles and generators cannot be cut this way.", "Use keyboard_command command=editBladeRazor.")
        speed = float((c.api(g, "TimelineItem.GetSpeed") or {}).get("Percentage") or 100)
        need(abs(speed - 100) < 0.01, "NOT_SUPPORTED_IN_THIS_VERSION", "Clips with changed speed cannot be cut this way.", "Use the razor key.")
        need(same_rate(c, tl, clip), "NOT_SUPPORTED_IN_THIS_VERSION", "The clip has another frame rate than the timeline.", "Use the razor key.")
        plan.append((g, clip, int(c.api(g, "TimelineItem.GetSourceStartFrame") or 0), lane(c, g)))
    spare = float(c.api(it, "TimelineItem.GetRightOffset") or 0)
    c.api(it, "TimelineItem.SetRightOffset", spare + (e - frame))
    for g, *_ in plan:
        need(span(c, g)[1] == frame, "CALL_FAILED", "Resolve did not trim the clip at the right frame.", "Roll back with timeline_versions.")
    made = [place(c, tl, clip, src + frame - s, src + e - s, frame, where) for _, clip, src, where in plan]
    if len(made) > 1:
        c.api(tl, "Timeline.SetClipsLinked", made, True, allow_false=True)
    page = c.api(c.app, "Resolve.GetCurrentPage")
    if page != "edit":
        c.api(c.app, "Resolve.OpenPage", "edit")  # CopyAttributes refuses on other pages
    for (g, *_), new in zip(plan, made):
        if not c.api(g, "TimelineItem.CopyAttributes", [new], EVERYTHING, allow_false=True):
            c.warnings.append("The second half may not have the same effects and color: check it.")
    if page and page != "edit":
        c.api(c.app, "Resolve.OpenPage", page)
    return made


def at(c: Ctx, tl: Any, frame: int, kinds: tuple[str, ...] = ("video", "audio"), track: int = 0) -> list[Any]:
    """Clips that a frame cuts through."""
    return [i for tt, n, i in track_items(tl) if tt in kinds and (not track or n == track) and i.GetStart() < frame < i.GetEnd()]


def cut_all(c: Ctx, tl: Any, frame: int, kinds: tuple[str, ...] = ("video", "audio"), track: int = 0) -> int:
    n = 0
    while True:
        todo = at(c, tl, frame, kinds, track)
        if not todo:
            return n
        cut(c, tl, todo[0], frame)
        n += 1
        need(n < 200, "CALL_FAILED", "Too many clips to cut.")


def shift(c: Ctx, tl: Any, start: int, by: int) -> int:
    """Move every clip that starts at or after a frame. Returns how many."""
    later = [i for _, _, i in track_items(tl) if i.GetStart() >= start]
    if not later or not by:
        return 0
    first = min(int(i.GetStart()) for i in later)
    before = {uid(i): int(i.GetStart()) for i in later}
    c.api(tl, "Timeline.MoveItems", later, {"startFrame": first + by})
    wrong = [i for i in later if int(i.GetStart()) != before[uid(i)] + by]
    need(not wrong, "CALL_FAILED", f"{len(wrong)} clips did not move to the right place.", "Roll back with timeline_versions.")
    return len(later)


def rows(tl: Any, start: int) -> list[dict[str, Any]]:
    return [
        {"handle": f"ti:{uid(i)}", "track": f"{tt}{n}", "name": i.GetName(), "start": int(i.GetStart()) - start, "end": int(i.GetEnd()) - start}
        for tt, n, i in track_items(tl)
    ]


@tool("edit", destructive=True, timeout=180)
def timeline_edit(
    c: Ctx,
    action: Literal["split", "insert", "overwrite", "ripple_trim", "fit_to_fill"],
    frame: Annotated[int, Field(ge=0, description="Frame from the start of the timeline: where to cut or place")] = 0,
    item: Annotated[ItemRef, Field(description="split: one clip, empty = every clip at this frame; ripple_trim: the clip")] = "",
    clip: Annotated[str, Field(description="insert, overwrite, fit_to_fill: media pool clip")] = "",
    in_frame: Annotated[int, Field(ge=0)] = 0,
    out_frame: Annotated[int, Field(ge=0, description="First source frame that is NOT used")] = 0,
    length: Annotated[int, Field(ge=0, description="fit_to_fill: frames to fill on the timeline")] = 0,
    track: Annotated[int, Field(ge=1)] = 1,
    media: Literal["both", "video", "audio"] = "both",
    edge: Annotated[Literal["start", "end"], Field(description="ripple_trim")] = "end",
    by: Annotated[int, Field(description="ripple_trim: frames to cut off; negative gives frames back")] = 0,
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Cut a clip in two, insert a clip and push the rest, overwrite a part, trim and close the gap, or fill a gap by changing the speed.
    Works without keys or mouse. For titles, changed speeds and other frame rates it says so: use the razor key then."""
    tl = c.timeline(timeline)
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    spot = start + frame
    if action == "split":
        todo = [c.item(item)] if item else at(c, tl, spot)
        need(todo, "NOT_FOUND", f"No clip is at frame {frame}.", "Look at the frames with get_timeline.")
        if c.planning:
            c.changing("cut clips", frame=frame, clips=[i.GetName() for i in todo])
        done: set[str | None] = set()
        for i in todo:
            if uid(i) in done:  # its linked picture was cut already
                continue
            done |= {uid(i), *(uid(x) for x in c.api(i, "TimelineItem.GetLinkedItems") or [])}
            cut(c, tl, i, spot)
        return {"clips": rows(tl, start), "verify": "verified" if not at(c, tl, spot) or item else "mismatch"}
    if action == "ripple_trim":
        missing(item=item, by=by)
        it = c.item(item)
        s, e = span(c, it)
        need(by < e - s, "BAD_ARGUMENTS", "That would leave nothing of the clip.")
        c.ask("trim a clip and move everything after it", clip=it.GetName(), edge=edge, frames=by)
        if edge == "end":
            c.api(it, "TimelineItem.SetRightOffset", float(c.api(it, "TimelineItem.GetRightOffset") or 0) + by)
            need(span(c, it) == (s, e - by), "CALL_FAILED", "The clip has not enough spare frames for that.", "Use a smaller number.")
            moved = shift(c, tl, e, -by)
        else:
            c.api(it, "TimelineItem.SetLeftOffset", float(c.api(it, "TimelineItem.GetLeftOffset") or 0) + by)
            need(span(c, it) == (s + by, e), "CALL_FAILED", "The clip has not enough spare frames for that.", "Use a smaller number.")
            moved = shift(c, tl, s + by, -by)
        return {"clips": rows(tl, start), "moved": moved, "verify": "verified"}
    missing(clip=clip, out_frame=out_frame)
    need(out_frame > in_frame, "BAD_ARGUMENTS", "out_frame must be greater than in_frame.")
    m = c.clip(clip)
    need(same_rate(c, tl, m), "NOT_SUPPORTED_IN_THIS_VERSION", "The clip has another frame rate than the timeline.", "Use edit_plan for it.")
    size = out_frame - in_frame
    where = None if media == "both" else (media, track)
    kinds = ("video", "audio") if media == "both" else (media,)
    if action == "insert":
        if c.planning:
            c.changing("insert a clip and push the rest", clip=m.GetName(), frame=frame, frames=size)
        cuts = cut_all(c, tl, spot)
        moved = shift(c, tl, spot, size)
        new = place(c, tl, m, in_frame, out_frame, spot, where or ("video", track), both=where is None)
        return {"placed": c.ref(new, "TimelineItem"), "cut": cuts, "moved": moved, "clips": rows(tl, start), "verify": check(c, new, spot, size)}
    if action == "fit_to_fill":
        missing(length=length)
        need(0.05 <= size / length <= 20, "BAD_ARGUMENTS", "The speed would be out of range.", "Choose another part of the clip.")
        busy = [i for tt, n, i in track_items(tl) if tt in kinds and n == track and i.GetStart() < spot + length and spot < i.GetEnd()]
        need(not busy, "BAD_ARGUMENTS", "The place is not empty.", "Use overwrite, or another track.")
        need(media == "video" or size == length, "BAD_ARGUMENTS", "Only the picture can be stretched.", "Use media=video.")
        if c.planning:
            c.changing("fill a gap by changing the speed", clip=m.GetName(), frames=length)
        new = place(c, tl, m, in_frame, min(out_frame, in_frame + length), spot, ("video", track))
        c.api(new, "TimelineItem.SetSpeed", {"Percentage": size / length * 100})
        s, e = span(c, new)
        if e - s < length:  # a slower clip starts shorter: open its end
            c.api(new, "TimelineItem.SetRightOffset", float(c.api(new, "TimelineItem.GetRightOffset") or 0) - (length - (e - s)), allow_false=True)
        return {"placed": c.ref(new, "TimelineItem"), "speed_percent": round(size / length * 100, 3), "verify": check(c, new, spot, length)}
    hit = [i for tt, n, i in track_items(tl) if tt in kinds and n == track and i.GetStart() < spot + size and spot < i.GetEnd()]
    c.ask("overwrite a part of the timeline", clip=m.GetName(), frame=frame, frames=size, touched=[i.GetName() for i in hit])
    for f in (spot, spot + size):
        cut_all(c, tl, f, kinds, track)
    inside = [i for tt, n, i in track_items(tl) if tt in kinds and n == track and i.GetStart() >= spot and i.GetEnd() <= spot + size]
    if inside:
        c.api(c.app, "Resolve.OpenPage", "edit")
        if not c.api(tl, "Timeline.DeleteClips", inside, False, allow_false=True):
            c.api(tl, "Timeline.DeleteClips", inside, False)
    new = place(c, tl, m, in_frame, out_frame, spot, where or ("video", track), both=where is None)
    return {"placed": c.ref(new, "TimelineItem"), "removed": len(inside), "clips": rows(tl, start), "verify": check(c, new, spot, size)}


def check(c: Ctx, it: Any, start: int, size: int) -> str:
    return "verified" if span(c, it) == (start, start + size) else "mismatch"


@tool("media", write=True)
def gather_clips(
    c: Ctx,
    where: Annotated[dict[str, str], Field(description="Property or metadata and the text it must contain, e.g. {Type: 'Audio', Scene: '4'}")],
    target: Annotated[FolderRef, Field(description="Bin to move them to; empty = only list them")] = "",
    folder: Annotated[FolderRef, Field(description="Look only in this bin; empty = everywhere")] = "",
) -> dict[str, Any]:
    """Like a smart bin: find clips by their properties and metadata (all must fit), and, if wanted, move them into one bin. Scripts cannot
    make real smart bins."""
    missing(where=where)
    found = []
    for f in [c.folder(folder)] if folder else c.all_folders():
        for m in c.api(f, "Folder.GetClipList") or []:
            facts = {**(c.api(m, "MediaPoolItem.GetClipProperty") or {}), **(c.api(m, "MediaPoolItem.GetMetadata") or {})}
            low = {str(k).lower(): str(v).lower() for k, v in facts.items()}
            if all(v.lower() in low.get(k.lower(), "") for k, v in where.items()):
                found.append(m)
    out: dict[str, Any] = {"found": len(found), "clips": c.refs(found, "MediaPoolItem")[:200]}
    if not target or not found:
        return out
    goal = c.folder(target)
    c.api(c.pool, "MediaPool.MoveClips", found, goal)
    have = {uid(m) for m in c.api(goal, "Folder.GetClipList") or []}
    return {**out, "moved_to": c.ref(goal, "Folder"), "verify": "verified" if all(uid(m) in have for m in found) else "mismatch"}
