"""edit: operations with several ways to do them. If one way is not possible, the next one is tried; a half-done one is never built upon."""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import dispatch, external, indexer, versions
from ..connection import Absent
from ..engine import Ctx
from ..errors import NeedsConfirmation, ResolveError, need
from ..handles import track_items, uid
from ..plans import PlanStop
from ..registry import tool
from . import edit, editing, fusion, ui
from .common import Confirm, ItemRefs, TimelineRef, rate, timecode_of

NEXT = {"NOT_SUPPORTED_IN_THIS_VERSION", "FEATURE_DISABLED", "CALL_FAILED", "UI_NOT_FOREGROUND", "DEPENDENCY_MISSING", "NOT_FOUND", "RESOLVE_BUSY"}


@dataclass
class Way:
    via: str  # api, keyboard, menu
    run: Callable[[Ctx, dict[str, Any]], Any]
    needs: str = ""  # "ui" = keys and menus must be allowed


def to_frame(c: Ctx, p: dict[str, Any]) -> None:
    tl = p["tl"]
    fps, drop = rate(c, tl)
    c.api(tl, "Timeline.SetCurrentTimecode", timecode_of(int(c.api(tl, "Timeline.GetStartFrame")) + p["frame"], fps, drop))


def key(command: str, at_frame: bool = False) -> Callable[[Ctx, dict[str, Any]], Any]:
    def go(c: Ctx, p: dict[str, Any]) -> Any:
        if at_frame:
            to_frame(c, p)
        return ui.keyboard_command(c, "press", command=command, page="edit", confirm=True)

    return go


def menu(*path: str, at_frame: bool = False) -> Callable[[Ctx, dict[str, Any]], Any]:
    def go(c: Ctx, p: dict[str, Any]) -> Any:
        if at_frame:
            to_frame(c, p)
        return ui.menu(c, "choose", path=list(path), page="edit", confirm=True)

    return go


def state(p: dict[str, Any]) -> dict[str, Any] | None:
    """What is on the timeline, or None if the timeline is gone (undo went back before it was made)."""
    try:
        return versions.structure(p["tl"])
    except (TypeError, AttributeError, ResolveError):
        return None


def step(w: Any, p: dict[str, Any], combo: str, seconds: float = 1.5) -> dict[str, Any] | None:
    """One key press, and wait until Resolve shows it: a slow computer is behind, and more presses would go too far."""
    before = state(p)
    for n in range(3):
        try:
            w.press(combo)
            break
        except ResolveError as exc:  # another window came in front: no key was pressed. Bring Resolve back and go on
            if exc.code != "UI_NOT_FOREGROUND" or n == 2:
                raise
            time.sleep(0.5)
            w.to_front()
    end = time.monotonic() + seconds
    while True:
        time.sleep(0.15)
        now = state(p)
        if now is None or before is None or versions.diff(before, now) or time.monotonic() >= end:
            return now


def undo(c: Ctx, p: dict[str, Any]) -> Any:
    """Ctrl+Z so many times, or until the timeline is as in a snapshot. One edit of this server can be several of Resolve's steps."""
    goal, w = p.get("goal"), ui.session(c, "edit")
    if goal is None:
        for _ in range(p["times"]):
            step(w, p, "Ctrl+Z")
        return {"steps": p["times"], "verify": "unverifiable"}
    steps, now = 0, state(p)
    while steps < p.get("limit", 60) and now is not None and versions.diff(goal, now):
        now = step(w, p, "Ctrl+Z")
        steps += 1
    if now is None or versions.diff(goal, now):
        for _ in range(steps):  # not found: give every step back, so that no earlier work of the user is lost
            step(w, p, "Ctrl+Shift+Z")
        raise ResolveError(
            "CALL_FAILED",
            f"After {steps} undo steps the timeline was not as in the snapshot; they were done again.",
            "Use timeline_versions action=rollback.",
        )
    return {"steps": steps, "verify": "verified"}


def rolled_back(c: Ctx, p: dict[str, Any], before: dict[str, Any]) -> bool:
    """Undo a half-done try with Ctrl+Z. False if keys are off or it did not get back."""
    if not c.rt.config.enable_ui or not versions.diff(before, versions.structure(p["tl"])):
        return False
    try:
        undo(c, {**p, "goal": before, "limit": 20})
    except ResolveError:
        return False
    return True


def cut_there(c: Ctx, p: dict[str, Any]) -> bool:
    """True if no picture clip goes through the frame any more."""
    spot = int(c.api(p["tl"], "Timeline.GetStartFrame")) + p["frame"]
    return not editing.at(c, p["tl"], spot)


def no_gaps(c: Ctx, p: dict[str, Any]) -> bool:
    lane = sorted((i.GetStart(), i.GetEnd()) for tt, n, i in track_items(p["tl"]) if tt == "video" and n == 1)
    return all(a[1] >= b[0] for a, b in zip(lane, lane[1:]))


OPERATIONS: dict[str, tuple[list[Way], Callable[[Ctx, dict[str, Any]], bool] | None, bool]] = {
    # name: (ways, how to see that it worked, deletes something)
    "split": (
        [
            Way("api", lambda c, p: editing.timeline_edit(c, "split", frame=p["frame"])),
            Way("keyboard", key("editBladeRazor", True), "ui"),
            Way("menu", menu("Timeline", "Razor", at_frame=True), "ui"),
        ],
        cut_there,
        False,
    ),
    "close_gaps": (
        [Way("api", lambda c, p: edit.arrange_items(c, "delete_gaps", items=[], confirm=True)), Way("menu", menu("Edit", "Delete Gaps"), "ui")],
        no_gaps,
        True,
    ),
    "ripple_delete": ([Way("api", lambda c, p: edit.arrange_items(c, "ripple_delete", items=p["items"], confirm=True))], None, True),
    "marks_to_marker": (
        [Way("keyboard", key("markConvertInOutToDurationMarker"), "ui"), Way("menu", menu("Mark", "Convert In and Out to Duration Marker"), "ui")],
        None,
        False,
    ),
    "undo": ([Way("keyboard", undo, "ui")], None, True),
}


def possible(c: Ctx, way: Way) -> bool:
    return way.needs != "ui" or c.rt.config.enable_ui


@tool("edit", offline=True)
def routes(c: Ctx) -> dict[str, Any]:
    """Which ways to work are open: scripts, keys and menus, jobs inside Resolve, and outside programs; and the operations of the tool
    perform with their ways in order. Also answers while Resolve is closed: every route is listed, with needs_resolve. Changes nothing."""
    cfg = c.rt.config
    running = bool(c.app)
    presets = list(c.api(c.app, "Resolve.GetKeyboardPresetList") or []) if running else []
    folder = fusion.template_folder()
    window = ui.window_found() if cfg.enable_ui and running else None
    out: dict[str, Any] = {
        "resolve_running": running,
        "resolve": c.api(c.app, "Resolve.GetVersionString") if running else None,
        "page": c.api(c.app, "Resolve.GetCurrentPage") if running else None,
        "api": {"allowed": True, "needs_resolve": True, "open_now": running},
        "api_file": indexer.stub_sha()[:12] or None,
        "temporary_keyboard_preset_left_over": ui.TEMPORARY in presets or ui.note_file(c).is_file(),
        "own_templates": len(list(folder.rglob("*.setting"))) if folder.is_dir() else 0,
        "keys_and_menus": {"allowed": cfg.enable_ui, "needs_resolve": True, "window_found": window},
        "screen_tools": {"allowed": cfg.enable_ui, "look_only": cfg.enable_ui_look, "needs_resolve": True},
        "jobs_inside_resolve": {"allowed": cfg.enable_script, "needs_resolve": True, "installed": dispatch.installed(cfg)},
        "programs": {
            "needs_resolve": False,
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "hyperframes": bool(shutil.which("hyperframes")),
            "blender": bool(external.blender()),
            "manim": bool(external.manim()),
        },
        "operations": {
            n: [{"via": w.via, "possible": possible(c, w) and running, "allowed": possible(c, w), "needs_resolve": True} for w in ways]
            for n, (ways, _, _) in OPERATIONS.items()
        },
    }
    if not running:
        out["note"] = "Resolve is closed: every route above that needs Resolve opens when DaVinci Resolve Studio runs with a project."
        out["why"] = c.app.error.to_dict() if isinstance(c.app, Absent) else None
    return out


@tool("edit", destructive=True, timeout=180)
def perform(
    c: Ctx,
    operation: Literal["split", "close_gaps", "ripple_delete", "marks_to_marker", "undo"],
    frame: Annotated[int, Field(ge=0, description="split: frame from the start of the timeline")] = 0,
    items: Annotated[ItemRefs, Field(description="ripple_delete: the clips")] = [],  # noqa: B006
    times: Annotated[int, Field(ge=1, le=20, description="undo: steps")] = 1,
    snapshot: Annotated[str, Field(description="undo: go back until the timeline is as in this snapshot (from timeline_versions)")] = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Do an operation in the best way that works now: scripts first, then keys, then menus. The answer names the way that was used and why
    others were not. A way that fails halfway is undone (if keys are on) before the next one; if that is not possible, it stops and names the snapshot."""
    ways, worked, deletes = OPERATIONS[operation]
    p = {"frame": frame, "items": items, "times": times, "tl": c.timeline(timeline)}
    open_ways = [w for w in ways if possible(c, w)]
    need(
        open_ways,
        "FEATURE_DISABLED",
        f"'{operation}' needs keys or menus, which are turned off.",
        "Set RESOLVE_STUDIO_MCP_ENABLE_UI=1 and restart the server.",
    )
    if operation == "undo" and snapshot:
        tl = p["tl"]
        p["goal"] = need(
            c.rt.versions.load(uid(tl) or tl.GetName(), snapshot), "NOT_FOUND", f"There is no snapshot '{snapshot}'.", "Use timeline_versions."
        )[0]
    if operation == "ripple_delete":
        need(items, "BAD_ARGUMENTS", "ripple_delete needs items.")
    if deletes or any(w.needs == "ui" for w in open_ways):
        c.ask(f"do '{operation}', if needed with Resolve's keys or menus", ways=[w.via for w in open_ways], frame=frame, items=items)
    if c.planning:
        c.changing(operation, ways=[w.via for w in open_ways])
    tried: list[dict[str, str]] = [{"via": w.via, "result": "turned off"} for w in ways if not possible(c, w)]
    for way in open_ways:
        before = versions.structure(p["tl"])
        try:
            result = way.run(c, p)
        except (PlanStop, NeedsConfirmation):
            raise
        except ResolveError as exc:
            tried.append({"via": way.via, "result": f"{exc.code}: {exc.message}"[:200]})
            if rolled_back(c, p, before):
                tried[-1]["rolled_back"] = "yes"
            elif versions.diff(before, versions.structure(p["tl"])):
                raise ResolveError(
                    "CALL_FAILED",
                    f"'{way.via}' failed halfway: {exc.message}",
                    f"Go back with timeline_versions (snapshot {c.snapshot}).",
                    tried=tried,
                ) from exc
            if exc.code not in NEXT:
                raise
            continue
        if worked is not None and not worked(c, p):
            changed = bool(versions.diff(before, versions.structure(p["tl"])))
            tried.append({"via": way.via, "result": "something else changed" if changed else "nothing changed"})
            if changed and rolled_back(c, p, before):
                tried[-1]["rolled_back"] = "yes"
            elif changed:
                raise ResolveError(
                    "CALL_FAILED",
                    f"'{way.via}' did something else than asked.",
                    f"Go back with timeline_versions (snapshot {c.snapshot}).",
                    tried=tried,
                )
            continue
        facts = result if isinstance(result, dict) else {}
        verify = "verified" if worked is not None else str(facts.get("verify", "unverifiable"))
        return {
            "operation": operation,
            "via": way.via,
            "tried_before": tried,
            "verify": verify,
            "result": {k: v for k, v in facts.items() if k != "verify"},
        }
    raise ResolveError("CALL_FAILED", f"No way to do '{operation}' worked.", "See what was tried, and ask the user to do it by hand.", tried=tried)
