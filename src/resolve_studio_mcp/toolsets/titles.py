"""edit: put a title or a Fusion composition exactly where it belongs, without touching any other clip."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import frames, watchdogs
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import track_items, uid
from ..registry import tool
from .common import check_track, frame_of, free_track, missing, playhead_to_end, rate, timecode_of
from .edit import item_row
from .fusion import comp_handle, touched
from .fusion_ops import reg_id, set_inputs, tools_of

INSERT = {
    "fusion_title": "Timeline.InsertFusionTitleIntoTimeline",
    "title": "Timeline.InsertTitleIntoTimeline",
    "generator": "Timeline.InsertGeneratorIntoTimeline",
    "fusion_generator": "Timeline.InsertFusionGeneratorIntoTimeline",
    "fusion_composition": "Timeline.InsertFusionCompositionIntoTimeline",
}


def moment(c: Ctx, tl: Any, text: str) -> int:
    """Frames from the start of the timeline: '48' or '01:00:02:00'. A timecode before the timeline's start counts from zero ('00:00:02:00')."""
    if re.fullmatch(r"\d+", text.strip()):
        return int(text)
    fps, _ = rate(c, tl)
    need(
        re.fullmatch(r"\d\d:\d\d:\d\d[:;]\d\d", text.strip()),
        "BAD_ARGUMENTS",
        f"'{text}' is no frame number and no timecode.",
        "Use 48 or 00:00:02:00.",
    )
    at, first = frame_of(text.strip(), fps), frame_of(str(c.api(tl, "Timeline.GetStartTimecode")), fps)
    return at - first if at >= first else at


def others(tl: Any, skip: str | None = None) -> list[tuple[Any, ...]]:
    """Every clip of the timeline with its place, without one."""
    return [(tt, n, uid(i), i.GetStart(), i.GetEnd()) for tt, n, i in track_items(tl) if uid(i) != skip]


def insert_with_length(c: Ctx, tl: Any, kind: str, name: str, length: int) -> Any:
    """Insert after the last clip, with in and out marks around the wanted length, so that it is exact and nothing is cut or pushed.

    Measured on 21.2.0.6: inserting at the playhead always goes to V1, cuts the clip there and pushes the rest, also with a new track above, or with
    V1 switched off. With V1 locked Resolve refuses. A title cannot be made longer afterwards, but the marks set any length.
    """
    fps, drop = rate(c, tl)
    start, end = int(c.api(tl, "Timeline.GetStartFrame")), int(c.api(tl, "Timeline.GetEndFrame"))
    marks = c.api(tl, "Timeline.GetMarkInOut") or {}
    before = {uid(i) for _, _, i in track_items(tl)}
    try:
        c.api(tl, "Timeline.SetMarkInOut", end - start, end - start + length - 1)
        code = timecode_of(end, fps, drop)
        now = playhead_to_end(c, tl, code)
        need(
            now.replace(";", ":") == code.replace(";", ":"),
            "CALL_FAILED",
            f"The playhead did not move to the end of the timeline; it is at {now}.",
            "Nothing was inserted.",
        )
        args = () if kind == "fusion_composition" else (name,)
        it = c.api(tl, INSERT[kind], *args, allow_false=True)
    finally:
        c.api(tl, "Timeline.ClearMarkInOut")
        for mark, row in marks.items():
            if isinstance(row, dict) and "in" in row and "out" in row:
                c.api(tl, "Timeline.SetMarkInOut", int(row["in"]), int(row["out"]), mark)
    need(it, "CALL_FAILED", f"Resolve did not insert '{name or kind}'.", "Check the name in the Effects Library, and that V1 is not locked.")
    new = [i for _, _, i in track_items(tl) if uid(i) not in before]  # the new clip is found by what is different, not by what the call says
    need(len(new) == 1, "CALL_FAILED", f"Resolve made {len(new)} clips instead of one.")
    return new[0]


def comp_facts(c: Ctx, it: Any) -> dict[str, Any]:
    """The composition of a clip: its handle and its tools."""
    if not int(c.api(it, "TimelineItem.GetFusionCompCount") or 0):
        return {}
    comp = c.api(it, "TimelineItem.GetFusionCompByIndex", 1)
    handle = comp_handle(c, it)
    c.made.add(handle)
    touched(c, handle, comp)
    return {"comp": handle, "tools": {n: reg_id(t) for n, t in tools_of(comp).items()}}


def text_tool(comp: Any) -> Any:
    return next((t for t in tools_of(comp).values() if reg_id(t) == "TextPlus"), None)


def fit(c: Ctx, tl: Any, comp: Any, at: int, empty: Any, box: list[float]) -> dict[str, Any]:
    """Change Size and Center until the letters fill the box (left, bottom, right, top from 0 to 1). Measured in the picture, because this
    Resolve has no measurements of fonts for scripts."""
    need(
        len(box) == 4 and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1,
        "BAD_ARGUMENTS",
        "fit_box is [left, bottom, right, top], each from 0 to 1.",
    )
    t = need(text_tool(comp), "NOT_FOUND", "There is no Text+ to fit.")
    c.changing("fit the text into a box")
    got = None
    for _ in range(3):
        got = frames.box_of_change(empty, frames.shot(c, tl, at, 960))
        if got is None:
            return {"verify": "unverifiable", "why": "the text was not found in the picture"}
        w, h = got[2] - got[0], got[3] - got[1]
        scale = min((box[2] - box[0]) / w, (box[3] - box[1]) / h)
        shift = ((box[0] + box[2]) / 2 - (got[0] + got[2]) / 2, (box[1] + box[3]) / 2 - (got[1] + got[3]) / 2)
        if 0.97 <= scale <= 1.01 and max(map(abs, shift)) < 0.004:
            break
        center = t.GetInput("Center") or {1: 0.5, 2: 0.5}
        xy = [center[1] + shift[0], center[2] + shift[1]] if isinstance(center, dict) else [center[0] + shift[0], center[1] + shift[1]]
        set_inputs(c, t, {"Size": round(float(t.GetInput("Size")) * scale * 0.995, 5), "Center": xy})
    got = frames.box_of_change(empty, frames.shot(c, tl, at, 960))
    inside = bool(got) and got[0] >= box[0] - 0.005 and got[1] >= box[1] - 0.005 and got[2] <= box[2] + 0.005 and got[3] <= box[3] + 0.005
    return {"box": got, "size": t.GetInput("Size"), "verify": "verified" if inside else "mismatch"}


def remove_new(c: Ctx, tl: Any, it: Any, track: int | None) -> None:
    """Take back what this call itself made. Nothing of the user is touched."""
    c.api(tl, "Timeline.DeleteClips", [it], False, approved=True)
    if track and not c.api(tl, "Timeline.GetItemListInTrack", "video", track):
        c.api(tl, "Timeline.DeleteTrack", "video", track, approved=True)


@tool("edit", write=True, timeout=120, session=True)
def place_title(
    c: Ctx,
    kind: Literal["fusion_title", "title", "fusion_composition", "generator", "fusion_generator"] = "fusion_title",
    name: Annotated[str, Field(description="Name in the Effects Library. Text+ is the title to animate")] = "Text+",
    track: Annotated[
        str, Field(description="Video track number such as '2'; 'free' = first free track above the clips; 'new' = a new track on top")
    ] = "free",
    start: Annotated[str, Field(description="Where it begins: frame from the start of the timeline ('48') or timecode ('00:00:02:00')")] = "0",
    duration_frames: Annotated[int, Field(ge=1, le=20000)] = 72,
    text: Annotated[str, Field(description="The words (Fusion titles)")] = "",
    style: Annotated[
        dict[str, Any] | None, Field(description="Text+ inputs, e.g. {Size: 0.12, Font: 'Open Sans', Style: 'Bold', Center: [0.5, 0.2], Red1: 1}")
    ] = None,
    fit_box: Annotated[list[float] | None, Field(description="[left, bottom, right, top] from 0 to 1: make the text fill this box")] = None,
    proof: Annotated[bool, Field(description="Compare pictures before and after")] = True,
) -> dict[str, Any]:
    """Put a title on the timeline: a text, Text+, title, generator or empty Fusion composition, on an exact track, at an exact start, with an exact
    length. Never cuts or moves another clip. Gives the handles of the new clip and of its Fusion composition, and the names of the tools in it,
    ready to animate. Checked: place, length, all other clips unchanged, picture changed only there."""
    tl = c.timeline()
    at = moment(c, tl, start)
    first = int(c.api(tl, "Timeline.GetStartFrame"))
    need(track in ("free", "new") or re.fullmatch(r"[1-9]\d?", track), "BAD_ARGUMENTS", f"track is a number, 'free' or 'new', not '{track}'.")
    if kind != "fusion_composition":
        missing(name=name)
    need(not (text or style or fit_box) or kind == "fusion_title", "BAD_ARGUMENTS", "text, style and fit_box only work with kind fusion_title.")
    if style and str(style.get("Font") or "").strip():  # a missing font draws a banner into the picture: check before any change
        watchdogs.check_font(str(style["Font"]), str(style.get("Style") or ""))
    if track.isdigit():
        check_track(c, tl, "video", int(track))
        clash = [
            i.GetName()
            for i in c.api(tl, "Timeline.GetItemListInTrack", "video", int(track)) or []
            if i.GetStart() < first + at + duration_frames and first + at < i.GetEnd()
        ]
        need(
            not clash,
            "BAD_ARGUMENTS",
            f"On V{track} there is already {clash[0] if clash else ''} at this place.",
            "Use track='free' or 'new', or another start.",
        )
    c.changing(f"put {kind} '{name}' on the timeline", track=track, start_frame=at, frames=duration_frames, text=text)
    before, count = others(tl), int(c.api(tl, "Timeline.GetTrackCount", "video") or 0)
    look = sorted({max(0, at - 2), at + duration_frames // 2, at + duration_frames + 2}) if proof else []
    pictures = frames.shots(c, tl, look)
    empty = frames.shot(c, tl, at + duration_frames // 2, 960) if fit_box else None
    it = insert_with_length(c, tl, kind, name, duration_frames)
    try:
        if track == "new":
            c.api(tl, "Timeline.AddTrack", "video")
            number = count + 1
            c.api(tl, "Timeline.SetTrackName", "video", number, "RSMCP_titles")
        else:
            number = int(track) if track.isdigit() else free_track(c, tl, first + at, duration_frames, it)
        want = {"startFrame": first + at, "trackIndex": number}
        position = c.put(it, "TimelineItem.SetPosition", want, getter_args=())
        need(position["status"] == "verified", "CALL_FAILED", f"Resolve did not move the title to V{number}: {position}.")
    except ResolveError:
        remove_new(c, tl, it, None)
        raise
    added = number if int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) > count else None
    c.undo.append(("remove the new title", lambda: remove_new(c, tl, it, added)))
    length = int(c.api(it, "TimelineItem.GetDuration"))
    out: dict[str, Any] = {
        "item": item_row(c, it),
        "track": f"V{number}",
        "new_track": added,
        "start_frame": int(it.GetStart()) - first,
        "frames": length,
        "position": position,
        "length": {"status": "verified" if length == duration_frames else "mismatch"},
        **comp_facts(c, it),
        "undo": {"delete_item": f"ti:{uid(it)}", "delete_track": added},
    }
    if text or style:
        comp = c.api(it, "TimelineItem.GetFusionCompByIndex", 1)
        t = need(text_tool(comp), "NOT_FOUND", "This title has no Text+ tool.", "Look inside it with get_fusion and change it with edit_fusion.")
        out["text"] = set_inputs(c, t, {**({"StyledText": text} if text else {}), **(style or {})})
    if fit_box:
        out["fit"] = fit(c, tl, c.api(it, "TimelineItem.GetFusionCompByIndex", 1), at + duration_frames // 2, empty, fit_box)
    out["other_clips"] = {"status": "verified" if others(tl, uid(it)) == before else "mismatch", "unchanged": others(tl, uid(it)) == before}
    if proof:
        after = frames.shots(c, tl, look)
        inside = frames.difference(pictures[look[1 if at >= 2 else len(look) // 2]], after[look[1 if at >= 2 else len(look) // 2]])
        outside = {f: frames.difference(pictures[f], after[f]) for f in look if not at <= f < at + duration_frames}
        known = [d for d in outside.values() if d is not None]
        out["picture"] = {
            "difference_inside": inside,
            "difference_outside": outside,
            "status": "unverifiable"
            if inside is None
            else "verified"
            if inside > frames.VISIBLE and all(d <= frames.SAME for d in known)
            else "mismatch"
            if kind == "fusion_title"
            else "unverifiable",
        }
    return out
