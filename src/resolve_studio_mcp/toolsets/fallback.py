"""edit: operations with several ways to do them. If one way is not possible, the next one is tried; a half-done one is never built upon."""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import cards, dispatch, external, indexer, versions
from ..connection import Absent
from ..engine import Ctx
from ..errors import NeedsConfirmation, ResolveError, need
from ..handles import track_items, uid
from ..plans import PlanStop
from ..registry import tool
from . import edit, editing, fusion, ui
from .common import Confirm, ItemRefs, TimelineRef, move_edge, rate, timecode_of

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


def marks_to_marker_api(c: Ctx, p: dict[str, Any]) -> dict[str, Any]:
    """Make a duration marker from the timeline's in/out marks through the scripting API (no keyboard)."""
    tl = p["tl"]
    marks = c.api(tl, "Timeline.GetMarkInOut") or {}
    part = marks.get("video") or marks
    start, end = part.get("in"), part.get("out")
    need(start is not None and end is not None and int(end) > int(start), "BAD_ARGUMENTS", "There are no in/out marks on the timeline.",
         "Set them with timeline marks first.")  # fmt: skip
    first, duration = int(start), int(end) - int(start)
    c.api(tl, "Timeline.AddMarker", first, "Blue", "In to Out", "", duration)
    found = [f for f, m in (c.api(tl, "Timeline.GetMarkers") or {}).items() if int(f) == first and int(m.get("duration", 0)) == duration]
    return {"marker": first, "duration": duration, "verify": "verified" if found else "silent_failure"}


def speed_api(c: Ctx, p: dict[str, Any]) -> dict[str, Any]:
    """One constant speed for the named clips, read back through GetSpeed."""
    its = c.items(p["items"])
    edit.set_item(c, items=p["items"], speed_percent=float(p["speed"]))
    got = {}
    for it in its:
        speed = c.api(it, "TimelineItem.GetSpeed") or {}
        got[c.api(it, "TimelineItem.GetName")] = speed.get("Percentage") if isinstance(speed, dict) else speed
    ok = bool(got) and all(abs(float(v) - float(p["speed"])) < 0.1 for v in got.values())
    return {"speed": p["speed"], "read_back": got, "verify": "verified" if ok else "silent_failure"}


def roll_api(c: Ctx, p: dict[str, Any]) -> dict[str, Any]:
    """Move the cut between two adjacent clips on video track 1 by a number of frames (no keys or mouse)."""
    tl = p["tl"]
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    spot, by = start + int(p["frame"]), int(p["by"])
    need(by != 0, "BAD_ARGUMENTS", "roll needs a non-zero by.")
    lane = sorted(
        [(c.api(i, "TimelineItem.GetStart"), c.api(i, "TimelineItem.GetEnd"), i)
         for tt, n, i in track_items(tl) if tt == "video" and n == 1],
        key=lambda row: row[0],
    )  # fmt: skip
    pair = next(((a, b) for a, b in zip(lane, lane[1:]) if int(a[1]) == spot and int(b[0]) == spot), None)
    need(pair is not None, "NOT_FOUND", f"Two clips meet at frame {p['frame']}.", "Use a frame where two clips touch.")
    left, right = pair[0][2], pair[1][2]
    left_span = (int(pair[0][0]), int(pair[0][1]))
    right_span = (int(pair[1][0]), int(pair[1][1]))
    # the clip that gets shorter goes first, so the other never runs into it (titles and generators trim by SetStart/SetEnd in 21.2.1)
    if by > 0:
        move_edge(c, right, "start", by)
        move_edge(c, left, "end", by)
    else:
        move_edge(c, left, "end", by)
        move_edge(c, right, "start", by)
    after_left = (int(c.api(left, "TimelineItem.GetStart")), int(c.api(left, "TimelineItem.GetEnd")))
    after_right = (int(c.api(right, "TimelineItem.GetStart")), int(c.api(right, "TimelineItem.GetEnd")))
    ok = after_left == (left_span[0], left_span[1] + by) and after_right == (right_span[0] + by, right_span[1])
    return {"frame": p["frame"], "by": by, "left": after_left, "right": after_right,
            "verify": "verified" if ok else "silent_failure"}  # fmt: skip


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
        [
            Way("api", marks_to_marker_api),
            Way("keyboard", key("markConvertInOutToDurationMarker"), "ui"),
            Way("menu", menu("Mark", "Convert In and Out to Duration Marker"), "ui"),
        ],
        None,
        False,
    ),
    "set_speed": ([Way("api", speed_api)], None, False),
    "roll": ([Way("api", roll_api)], None, False),
    "undo": ([Way("keyboard", undo, "ui")], None, True),
}


def possible(c: Ctx, way: Way) -> bool:
    return way.needs != "ui" or c.rt.config.enable_ui


@tool("edit", offline=True)
def routes(c: Ctx, feature: str = "") -> dict[str, Any]:
    """Which ways to work are open: scripts, keys and menus, jobs inside Resolve, and outside programs; and the cards' ladder. Also
    answers while Resolve is closed: every route is listed, with needs_resolve. Changes nothing."""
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
        "feature_cards": {**cards.summary(), "acceptance_gaps": len(cards.acceptance_gaps())},
    }
    if feature.strip():
        out["feature_card"] = cards.climb(cards.find(feature), background_only=False)
    if not running:
        out["note"] = "Resolve is closed: every route above that needs Resolve opens when DaVinci Resolve Studio runs with a project."
        out["why"] = c.app.error.to_dict() if isinstance(c.app, Absent) else None
    return out


LegacyOperation = Literal["split", "close_gaps", "ripple_delete", "marks_to_marker", "undo"]
Rung = Literal[
    "api", "fusion_script", "fusion_button", "fusion_action", "file", "outside_tool", "inside_bridge",
    "midi", "uia_bg", "post_bg", "vision_bg", "burst_key", "burst_pointer", "hand_off",
]  # fmt: skip
CARD_OPERATIONS = {
    "edit.blade": "split",
    "edit.gaps": "close_gaps",
    "edit.ripple": "ripple_delete",
    "edit.markers": "marks_to_marker",
    "edit.speed": "set_speed",
    "edit.roll": "roll",
}
VIA_RUNG = {"api": "api", "burst_key": "keyboard", "burst_pointer": "menu"}


def _run_operation(c: Ctx, operation: str, p: dict[str, Any], allowed: set[str] | None = None) -> dict[str, Any]:
    """The climb of one operation; allowed limits the ways the feature card says may be tried."""
    ways, worked, deletes = OPERATIONS[operation]  # type: ignore[index]
    open_ways = [w for w in ways if possible(c, w) and (allowed is None or w.via in allowed)]
    skipped = [w for w in ways if not possible(c, w) or (allowed is not None and w.via not in allowed)]
    need(
        open_ways,
        "FEATURE_DISABLED",
        f"'{operation}' needs a way that is turned off or above the asked rung.",
        "Use a higher max_rung, allow the window in front, or give the step to the person.",
    )
    if operation == "undo" and p.get("snapshot"):
        tl = p["tl"]
        p["goal"] = need(
            c.rt.versions.load(uid(tl) or tl.GetName(), p["snapshot"]),
            "NOT_FOUND",
            f"There is no snapshot '{p['snapshot']}'.",
            "Use timeline_versions.",
        )[0]
    if operation in ("ripple_delete", "set_speed"):
        need(p.get("items"), "BAD_ARGUMENTS", f"{operation} needs items.")
    if operation == "roll":
        need(p.get("by"), "BAD_ARGUMENTS", "roll needs a non-zero by (frames).")
    if deletes or any(w.needs == "ui" for w in open_ways):
        c.ask(
            f"do '{operation}', if needed with Resolve's keys or menus",
            ways=[w.via for w in open_ways],
            frame=p.get("frame", 0),
            items=p.get("items", []),
        )
    if c.planning:
        c.changing(operation, ways=[w.via for w in open_ways])
    tried: list[dict[str, str]] = [{"via": w.via, "result": "turned off" if not possible(c, w) else "above the asked rung"} for w in skipped]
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
    raise ResolveError(
        "CALL_FAILED",
        f"No way to do '{operation}' worked.",
        "See what was tried, and ask the user to do it by hand.",
        tried=tried,
    )


@tool("advanced", destructive=True, timeout=180)
def perform(
    c: Ctx,
    operation: LegacyOperation,
    frame: Annotated[int, Field(ge=0, description="split: frame from the start of the timeline")] = 0,
    items: Annotated[ItemRefs, Field(description="ripple_delete: the clips")] = [],  # noqa: B006
    times: Annotated[int, Field(ge=1, le=20, description="undo: steps")] = 1,
    snapshot: Annotated[str, Field(description="undo: go back until the timeline is as in this snapshot (from timeline_versions)")] = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Do one of the old 0.4 operations in the best way that works now: scripts first, then keys, then menus. New work uses
    perform_write with a feature card; this name stays for existing clients."""
    p = {"frame": frame, "items": items, "times": times, "snapshot": snapshot, "tl": c.timeline(timeline)}
    return _run_operation(c, operation, p)


def _card_arguments(args: dict[str, Any], timeline: str) -> dict[str, Any]:
    unknown = sorted(set(args) - {"frame", "items", "times", "snapshot", "speed", "by"})
    need(not unknown, "BAD_ARGUMENTS", f"Unknown perform arguments: {', '.join(unknown)}.", "Use frame, items, times, snapshot, speed or by.")
    frame, times = args.get("frame", 0), args.get("times", 1)
    items = args.get("items", [])
    speed, by = args.get("speed", 100.0), args.get("by", 0)
    need(isinstance(frame, int) and not isinstance(frame, bool) and frame >= 0, "BAD_ARGUMENTS", "frame must be a whole number from 0.")
    need(isinstance(times, int) and not isinstance(times, bool) and 1 <= times <= 20, "BAD_ARGUMENTS", "times must be 1 to 20.")
    need(isinstance(items, list) and all(isinstance(x, str) for x in items), "BAD_ARGUMENTS", "items must be a list of clip handles.")
    need(isinstance(speed, int | float) and not isinstance(speed, bool) and 0 <= float(speed) <= 1000,
         "BAD_ARGUMENTS", "speed must be 0 to 1000 percent.")  # fmt: skip
    need(isinstance(by, int) and not isinstance(by, bool) and -10000 <= by <= 10000, "BAD_ARGUMENTS", "by must be whole frames.")
    snapshot = args.get("snapshot", "")
    need(isinstance(snapshot, str), "BAD_ARGUMENTS", "snapshot must be a name from timeline_versions.")
    return {"frame": frame, "items": items, "times": times, "snapshot": snapshot, "speed": speed, "by": by, "tl": timeline}


@tool("edit", offline=True)
def perform_read(
    c: Ctx,
    feature: Annotated[str, Field(description="A feature id, title or an editor's word, e.g. edit.blade or 'delete gaps'")],
    max_rung: Rung = "burst_pointer",
    background_only: Annotated[bool, Field(description="Do not include routes that need the window in front")] = True,
) -> dict[str, Any]:
    """Plan how a feature can be reached, without changing anything: routes in ladder order, skipped routes and why. Works with Resolve
    closed. Nothing about the card's plan changes until perform_write is called."""
    card = cards.find(feature)
    plan = cards.climb(card, max_rung=max_rung, background_only=background_only)
    plan["operation"] = CARD_OPERATIONS.get(card["id"], "")
    plan["next"] = f"perform_write(feature='{card['id']}', ...)" if plan["operation"] and plan["tries"] else plan["hand_off"]
    return plan


@tool("edit", destructive=True, timeout=180)
def perform_write(
    c: Ctx,
    feature: Annotated[str, Field(description="A feature id, title or an editor's word")],
    args: Annotated[dict[str, Any], Field(description="The operation's values: frame, items, times or snapshot")] = {},  # noqa: B006
    max_rung: Rung = "burst_pointer",
    background_only: Annotated[bool, Field(description="Try background routes only; if none, give the step to the person")] = True,
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Do a feature along its card's routes, with a read-back. A failed step is undone or named with a snapshot. A card with no open
    executable route comes back as a question for the person at the PC."""
    card = cards.find(feature)
    plan = cards.climb(card, max_rung=max_rung, background_only=background_only)
    operation = CARD_OPERATIONS.get(card["id"], "")
    if not operation or not plan["tries"]:
        return {
            "feature": card["id"],
            "done": False,
            "needs_person": True,
            "chat_ok": card["chat_ok"],
            "why": "No executable route is open within the asked rung."
            if operation
            else "This feature has no executable operation in the server yet.",
            "hand_off": card["hand_off_text"],
            "plan": plan,
        }
    allowed = {VIA_RUNG[r["rung"]] for r in plan["tries"] if r["rung"] in VIA_RUNG}
    if not allowed:
        return {
            "feature": card["id"],
            "done": False,
            "needs_person": True,
            "chat_ok": card["chat_ok"],
            "why": "The open routes are not implemented by perform_write; do the card's hand-off step.",
            "hand_off": card["hand_off_text"],
            "plan": plan,
        }
    p = _card_arguments(args, timeline)
    p["tl"] = c.timeline(timeline)
    result = _run_operation(c, operation, p, allowed=allowed)
    return {"feature": card["id"], "done": True, "chat_ok": card["chat_ok"], "hand_off": card["hand_off_text"], **result}
