"""Crash and hang watchdogs for Resolve 21.1.2-21.2.1 (pro upgrade M1). Every Resolve call passes Ctx.api, which runs check() first.

1. Timeline names: SetName, DuplicateTimeline and the timeline makers are checked against every timeline name first (case-sensitive),
   so Resolve is never asked for a name that is taken (reported to open a modal dialog that blocks scripts). free_name() gives
   'name_v2', 'name_v3' ... for tools that may pick a name themselves.
2. DuplicateTimeline by script does not carry everything the Media page command does: copy_timeline_metadata() copies settings,
   start timecode, marks, markers and track names that differ, and reads them back.
3. Bins: AddSubFolder with a name that the parent bin already has reuses that bin (Resolve would make a second one). Timeline.Export
   never replaces a file unless the tool passed overwrite=true (Ctx.allow_overwrite).
4. Hard block: live title boxes (Output.GetValue renders inside Fusion; it killed Resolve 21.2.0.6, quirk fusion-getvalue-crash).
   Subtitles are the same for every language: no language is blocked or treated specially; whatever Resolve writes goes through one
   caption gate (loops, repeats, reading speed, script) in analyze_timeline, and a track that fails it is not usable.
5. SetStart/SetEnd: the new edge must stay clear of the neighbours on the same track.
6. Fusion: fusion_edit() = Lock, StartUndo ... EndUndo(True), Unlock in try/finally, for adding and wiring nodes (Lock stops Loader
   file windows, measured on 21.2.0.6). Values are written OUTSIDE Lock: set inside it they may not reach the picture (measured on
   21.2.0.6). wire() connects on the input side and reads it back; point() is a 2D value as a Lua table {1: x, 2: y}.
   Fonts are checked against the Windows font folders before a title uses them.
7. Colour: clip-level DRX with read-back lives in toolsets/color.py (apply_drx_safe).
"""

from __future__ import annotations

import contextlib
import difflib
import functools
import os
import platform
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .apiflags import version_key
from .errors import ResolveError
from .handles import timelines, track_items, uid

NOTHING = object()  # check() found nothing to say: make the call
TIMELINE_MAKERS = {
    ("Timeline", "SetName"): 0,
    ("Timeline", "DuplicateTimeline"): 0,
    ("MediaPool", "CreateEmptyTimeline"): 0,
    ("MediaPool", "CreateTimelineFromClips"): 0,
}


# ---------------------------------------------------------------------- 1. timeline names
def timeline_names(project: Any, skip: str | None = None) -> list[str]:
    """Every timeline name of the project, except the timeline with unique id `skip`."""
    return [str(t.GetName()) for t in timelines(project) if skip is None or uid(t) != skip]


def free_name(taken: list[str] | set[str], base: str) -> str:
    """base if no timeline has it (exactly), else base_v2, base_v3 ..."""
    have = set(taken)
    if base not in have:
        return base
    stem = re.sub(r"_v\d+$", "", base)
    n = 2
    while f"{stem}_v{n}" in have:
        n += 1
    return f"{stem}_v{n}"


def check_timeline_name(project: Any, name: str, skip: str | None = None) -> list[str]:
    """Raise NAME_TAKEN when another timeline has exactly this name; warn when one differs only in case."""
    names = timeline_names(project, skip)
    if name in names:
        raise ResolveError(
            "NAME_TAKEN",
            f"A timeline named '{name}' already exists; Resolve was not asked (a taken name can open a dialog that blocks scripts).",
            f"Use a free name such as '{free_name(names, name)}'.",
            free_name=free_name(names, name),
        )
    near = [n for n in names if n.lower() == name.lower()]
    return [f"The timeline '{near[0]}' differs from '{name}' only in upper and lower case."] if near else []


# ---------------------------------------------------------------------- 3. bins
def existing_bin(parent: Any, name: str) -> Any:
    """The subfolder of `parent` called `name`, or None."""
    try:
        return next((f for f in parent.GetSubFolderList() or [] if f.GetName() == name), None)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------- 4. hard blocks
def live_title_box_blocked(version: str | None) -> bool:
    """Live title boxes render a frame inside Fusion (Output.GetValue): that crashed Resolve 21.2. Blocked on every 21.2.x."""
    return version_key(version)[:2] == (21, 2)


# ---------------------------------------------------------------------- 5. trims
def neighbours(timeline: Any, item: Any) -> tuple[Any, Any, str, int] | None:
    """(clip before, clip after, track type, track index) of a clip on its track; None if it is not on this timeline."""
    want = uid(item)
    for tt, idx, it in track_items(timeline):
        if uid(it) != want:
            continue
        row = sorted(timeline.GetItemListInTrack(tt, idx) or [], key=lambda x: x.GetStart())
        at = next(i for i, x in enumerate(row) if uid(x) == want)
        return (row[at - 1] if at > 0 else None, row[at + 1] if at + 1 < len(row) else None, tt, idx)
    return None


def check_trim(timeline: Any, item: Any, method: str, frame: float) -> None:
    """SetStart/SetEnd: the new edge stays inside the gap between the neighbours and keeps the clip at least one frame long."""
    found = neighbours(timeline, item)
    if found is None:
        return
    before, after, tt, idx = found
    start, end = float(item.GetStart()), float(item.GetEnd())
    if method == "SetStart":
        low = float(before.GetEnd()) if before is not None else float("-inf")
        if frame < low or frame >= end:
            raise ResolveError(
                "WOULD_OVERLAP",
                f"A start at frame {frame:g} would {'run into the clip before' if frame < low else 'leave no clip'} on {tt} track {idx} "
                f"(allowed: {low:g} to {end - 1:g}). Nothing was changed.",
                allowed=[None if low == float("-inf") else low, end - 1],
            )
    else:
        high = float(after.GetStart()) if after is not None else float("inf")
        if frame > high or frame <= start:
            raise ResolveError(
                "WOULD_OVERLAP",
                f"An end at frame {frame:g} would {'run into the clip after' if frame > high else 'leave no clip'} on {tt} track {idx} "
                f"(allowed: {start + 1:g} to {high:g}). Nothing was changed.",
                allowed=[start + 1, None if high == float("inf") else high],
            )


# ---------------------------------------------------------------------- the check before every call
def check(c: Any, target: Any, cls: str, method: str, args: list[Any]) -> Any:
    """NOTHING, or the answer to give instead of calling Resolve (a reused bin). Raises when a call must not happen."""
    key = (cls, method)
    if key in TIMELINE_MAKERS and args and isinstance(args[0], str):
        skip = uid(target) if key == ("Timeline", "SetName") else None
        if not (key == ("Timeline", "SetName") and str(target.GetName()) == args[0]):
            c.warnings += [w for w in check_timeline_name(c.project, args[0], skip) if w not in c.warnings]
    elif key == ("MediaPool", "ImportTimelineFromFile") and len(args) > 1 and isinstance(args[1], dict) and args[1].get("timelineName"):
        c.warnings += [w for w in check_timeline_name(c.project, str(args[1]["timelineName"])) if w not in c.warnings]
    elif key == ("MediaPool", "AddSubFolder") and len(args) >= 2:
        found = existing_bin(args[0], str(args[1]))
        if found is not None:
            c.warnings.append(f"The bin '{args[1]}' already exists there: it was reused, not made twice.")
            return found
    elif key == ("Timeline", "Export") and args:
        path = Path(str(args[0])).expanduser()
        if (path.exists() or Path(str(path) + "d").exists()) and not getattr(c, "allow_overwrite", False):
            raise ResolveError("FILE_EXISTS", f"{path} exists already; Resolve would replace it without asking. Nothing was written.", path=str(path))
    elif cls == "TimelineItem" and method in ("SetStart", "SetEnd") and args:
        tl = c.pinned if c.pinned is not None else c.project.GetCurrentTimeline()
        if tl is not None:
            check_trim(tl, target, method, float(args[0]))
    return NOTHING


# ---------------------------------------------------------------------- 2. duplicate metadata
def _markers(tl: Any) -> dict[float, dict[str, Any]]:
    return {float(k): dict(v) for k, v in (tl.GetMarkers() or {}).items()}


def timeline_metadata(c: Any, tl: Any) -> dict[str, Any]:
    """What a copy should carry over: settings, start timecode, marks, markers, track names."""
    out: dict[str, Any] = {
        "settings": dict(c.api(tl, "Timeline.GetSettings") or {}),
        "start_timecode": c.api(tl, "Timeline.GetStartTimecode"),
        "marks": c.api(tl, "Timeline.GetMarkInOut") or {},
        "markers": _markers(tl),
        "track_names": {},
    }
    for tt in ("video", "audio", "subtitle"):
        for i in range(1, int(c.api(tl, "Timeline.GetTrackCount", tt) or 0) + 1):
            out["track_names"][f"{tt}{i}"] = c.api(tl, "Timeline.GetTrackName", tt, i)
    return out


def copy_timeline_metadata(c: Any, src: Any, dst: Any) -> dict[str, Any]:
    """Copy what DuplicateTimeline left out and read it back. Answer: copied, still_different, and status verified/mismatch."""
    want, have = timeline_metadata(c, src), timeline_metadata(c, dst)
    copied: list[str] = []
    settings = {k: v for k, v in want["settings"].items() if have["settings"].get(k) != v}
    if settings:
        ordered = {"useCustomSettings": "1", **settings} if "useCustomSettings" not in settings else settings
        c.api(dst, "Timeline.SetSettings", ordered, allow_false=True)
        copied.append(f"settings ({len(settings)})")
    if want["start_timecode"] and want["start_timecode"] != have["start_timecode"]:
        c.api(dst, "Timeline.SetStartTimecode", want["start_timecode"], allow_false=True)
        copied.append("start timecode")
    marks = want["marks"] if isinstance(want["marks"], dict) else {}
    for kind in ("video", "audio"):
        m = marks.get(kind) if isinstance(marks.get(kind), dict) else None
        if m and m != (have["marks"] or {}).get(kind) and "in" in m and "out" in m:
            c.api(dst, "Timeline.SetMarkInOut", m["in"], m["out"], kind, allow_false=True)
            copied.append(f"{kind} marks")
    for frame, mk in want["markers"].items():
        if frame not in have["markers"]:
            c.api(dst, "Timeline.AddMarker", int(frame) if float(frame).is_integer() else frame, mk.get("color", "Blue"), mk.get("name", ""), mk.get("note", ""),
                  mk.get("duration", 1), mk.get("customData", ""), allow_false=True)  # fmt: skip
            copied.append(f"marker {frame:g}")
    for key, name in want["track_names"].items():
        if name and have["track_names"].get(key) not in (None, name):
            tt, i = re.match(r"([a-z]+)(\d+)", key).groups()  # type: ignore[union-attr]
            c.api(dst, "Timeline.SetTrackName", tt, int(i), name, allow_false=True)
            copied.append(f"track name {key}")
    now = timeline_metadata(c, dst)
    still = [
        k for k in ("start_timecode", "markers", "track_names") if want[k] != now[k] and not (k == "track_names" and not set(want[k]) <= set(now[k]))
    ]
    still += [f"setting {k}" for k, v in want["settings"].items() if now["settings"].get(k) != v]
    return {"copied": copied, "still_different": still, "status": "verified" if not still else "mismatch"}


# ---------------------------------------------------------------------- 6. Fusion
@contextlib.contextmanager
def fusion_edit(comp: Any, name: str = "mcp_op", lock: bool = True, undo: bool = True) -> Iterator[Any]:
    """Lock -> StartUndo -> edits -> EndUndo(True) -> Unlock, always closed (try/finally). lock=False for writing values;
    undo=False inside a batch that already holds one undo group."""
    if lock:
        comp.Lock()
    try:
        if undo:
            comp.StartUndo(name)
        try:
            yield comp
        finally:
            if undo:
                comp.EndUndo(True)
    finally:
        if lock:
            comp.Unlock()


def point(x: float, y: float) -> dict[int, float]:
    """A 2D value as Fusion wants it from Python: a Lua table {1: x, 2: y}."""
    return {1: float(x), 2: float(y)}


def wire(target: Any, input_id: str, source: Any) -> bool:
    """Connect on the input side (TargetTool.ConnectInput = TargetInput.ConnectTo(SourceOutput)) and read it back.
    The output side (PlainOutput.ConnectTo) answers None and does nothing on Fusion 21.x."""
    target.ConnectInput(input_id, source)
    try:
        out = target[input_id].GetConnectedOutput()
        return out is not None and str(out.GetTool().Name) == str(source.Name)
    except Exception:  # noqa: BLE001
        return False


def font_dirs() -> list[Path]:
    """Where Windows keeps fonts: for all users and for this user."""
    out = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        out.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return out


@functools.lru_cache(maxsize=4)
def _font_table(dirs: tuple[str, ...]) -> dict[str, list[tuple[str, str]]]:
    """family (lower case) -> [(style, file)] for every .ttf/.otf/.ttc in the folders."""
    from PIL import ImageFont

    table: dict[str, list[tuple[str, str]]] = {}
    for d in dirs:
        folder = Path(d)
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            try:
                family, style = ImageFont.truetype(str(f), 12).getname()
            except Exception:  # noqa: BLE001 - a broken or odd font file is skipped
                continue
            table.setdefault(str(family).lower(), []).append((str(style or "Regular"), str(f)))
    return table


def fonts(dirs: list[Path] | None = None) -> dict[str, list[tuple[str, str]]]:
    return _font_table(tuple(str(d) for d in (dirs or font_dirs())))


def find_font(family: str, style: str = "", dirs: list[Path] | None = None) -> Path | None:
    """The font file for a family (and style) in the Windows font folders, or None."""
    rows = fonts(dirs).get(family.strip().lower(), [])
    if not rows:
        return None
    want = (style or "Regular").lower()
    best = next((f for s, f in rows if s.lower() == want), None) or next((f for s, f in rows if s.lower() in ("regular", "normal", "book")), None)
    return Path(best or rows[0][1])


def check_font(family: str, style: str = "", dirs: list[Path] | None = None) -> Path | None:
    """Raise FONT_MISSING (with close matches) when a title asks for a font that Windows does not have. Off Windows: no check."""
    if platform.system() != "Windows" and dirs is None:
        return None
    found = find_font(family, style, dirs)
    if found is None:
        close = difflib.get_close_matches(family.lower(), list(fonts(dirs)), n=5, cutoff=0.5)
        raise ResolveError(
            "FONT_MISSING",
            f"The font '{family}' is not installed in Windows; Resolve would show a missing-font banner in the picture.",
            f"Use an installed font{': ' + ', '.join(close) if close else ''}.",
            close_matches=close,
        )
    return found
