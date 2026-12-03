"""ui: menus and keys of Resolve. Off unless the user turned it on."""

from __future__ import annotations

import tempfile
import time
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import screen
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import track_items
from ..registry import tool
from ..serialize import page as paginate
from .common import Confirm, TimelineRef, missing

Page8 = Literal["", "media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo"]


def allowed(c: Ctx) -> None:
    if not c.rt.config.enable_ui:
        raise ResolveError("FEATURE_DISABLED", "Menus and keys are turned off.", "Set RESOLVE_STUDIO_MCP_ENABLE_UI=1 and restart the server.")


def session(c: Ctx, page: str) -> screen.Window:
    """Resolve in front, on the wanted page, with nothing in the way."""
    need(not c.api(c.project, "Project.IsRenderingInProgress"), "RESOLVE_BUSY", "Resolve is rendering.", "Wait until it is finished.")
    if page and c.api(c.app, "Resolve.GetCurrentPage") != page:
        c.api(c.app, "Resolve.OpenPage", page)
        time.sleep(1.0)
        now = c.api(c.app, "Resolve.GetCurrentPage")
        need(now == page, "CALL_FAILED", f"Resolve did not open the page {page}; it is on {now}.")
    w = screen.Window()
    w.to_front()
    w.no_dialog()
    return w


def clips_now(c: Ctx) -> list[tuple[Any, ...]]:
    """Every clip of the open timeline with its place, to see whether a command changed anything."""
    tl = c.project.GetCurrentTimeline()
    return [(tt, n, i.GetName(), i.GetStart(), i.GetEnd()) for tt, n, i in track_items(tl)] if tl else []


@tool("ui", destructive=True, gate="enable_ui", timeout=90)
def menu(
    c: Ctx,
    action: Literal["list", "choose", "undo"],
    path: Annotated[list[str], Field(description="Menu path in English, e.g. ['Trim', 'Razor']; list with [] shows the menus")] = [],  # noqa: B006
    page: Page8 = "",
    times: Annotated[int, Field(ge=1, le=20, description="undo: how many steps")] = 1,
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Use Resolve's menus for things without a script command: list what is in a menu, choose one command, or undo. Windows, English
    interface, Resolve in front. Choosing needs the user's agreement. Off unless RESOLVE_STUDIO_MCP_ENABLE_UI=1."""
    allowed(c)
    if action == "list":
        return {"path": path, "items": session(c, page).list_menu(path)}
    if action == "choose":
        missing(path=path)
        need(not screen.refused(path), "FEATURE_DISABLED", f"'{path[-1]}' is never chosen by this server.", "Ask the user to do it.")
        c.ask("choose a menu command in Resolve", path=" > ".join(path), page=page)
    else:
        c.ask("undo in Resolve", steps=times)
    c.changing(f"menu {action}", path=path, times=times)
    w = session(c, page)
    before = clips_now(c)
    if action == "choose":
        w.choose(path)
    else:
        for _ in range(times):
            w.press("Ctrl+Z")
            time.sleep(0.4)
    time.sleep(0.8)
    after, open_now = clips_now(c), [t or "without a title" for _, t in w.dialogs()]
    c.rt.safety.audit(event="menu", action=action, path=path, project=c.project_name())
    out: dict[str, Any] = {"done": path if action == "choose" else f"undo x{times}", "clips_changed": before != after}
    out["verify"] = "verified" if before != after else "unverifiable"
    if open_now:
        out["dialog_open"] = open_now
        out["next"] = "A window of Resolve is open and waits for the user. Nothing else works until it is closed."
    elif before == after:
        out["next"] = "No clip moved. Look at the result with export_frame or get_timeline."
    return out


def shortcuts(c: Ctx) -> list[dict[str, Any]]:
    """The keyboard commands of the preset in use, from Resolve's own export. The preset stays as it is."""
    target = Path(tempfile.gettempdir()) / f"rsmcp_keys_{uuid.uuid4().hex[:8]}.txt"
    c.api(c.app, "Resolve.ExportKeyboardPreset", c.api(c.app, "Resolve.GetCurrentKeyboardPreset"), str(target), temporary=True)
    made = need(next((f for f in target.parent.glob(target.stem + "*") if f.is_file()), None), "CALL_FAILED", "Resolve wrote no keyboard file.")
    try:
        return screen.parse_keys(made.read_text(encoding="utf-8", errors="replace"))
    finally:
        made.unlink(missing_ok=True)


@tool("ui", destructive=True, gate="enable_ui", timeout=60)
def keyboard_command(
    c: Ctx,
    action: Literal["list", "press"],
    query: str = "",
    command: Annotated[str, Field(description="press: a command name from action=list, e.g. editBladeRazor")] = "",
    shortcut: Annotated[str, Field(description="press: or keys, e.g. Ctrl+B")] = "",
    page: Page8 = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Keyboard commands of Resolve, for things without script access such as the razor: list them, or press one by its name or keys.
    Windows, Resolve in front. Pressing needs the user's agreement. Off unless RESOLVE_STUDIO_MCP_ENABLE_UI=1."""
    allowed(c)
    if action == "list":
        return paginate([r for r in shortcuts(c) if query.lower() in r["command"].lower()], 100)
    if command:
        row = next((r for r in shortcuts(c) if r["command"].lower() == command.lower()), None)
        row = need(row, "NOT_FOUND", f"There is no keyboard command '{command}'.", "Find it with action=list.")
        need(row["shortcuts"], "NOT_FOUND", f"'{command}' has no key in this preset.", "Use menu action=choose, or ask the user to give it a key.")
        need(not screen.NEVER.search(command) and "quit" not in command.lower(), "FEATURE_DISABLED", f"'{command}' is never pressed by this server.")
        shortcut = row["shortcuts"][0]
    missing(shortcut=shortcut)
    screen.parse(shortcut)
    need(shortcut.replace(" ", "").lower() not in ("ctrl+q", "alt+f4"), "FEATURE_DISABLED", "These keys close Resolve.", "Ask the user to close it.")
    c.ask("press a keyboard shortcut in Resolve", shortcut=shortcut, command=command, page=page or c.api(c.app, "Resolve.GetCurrentPage"))
    c.changing("press a keyboard shortcut", shortcut=shortcut)
    w = session(c, page)
    wait = 1.0 / max(c.rt.config.ui_rate_per_sec, 0.1) - (time.monotonic() - _last_press[0])
    if wait > 0:
        time.sleep(wait)
    before = clips_now(c)
    w.press(shortcut)
    _last_press[0] = time.monotonic()
    time.sleep(0.6)
    after, open_now = clips_now(c), [t or "without a title" for _, t in w.dialogs()]
    c.rt.safety.audit(event="keyboard", shortcut=shortcut, command=command, project=c.project_name())
    out: dict[str, Any] = {"pressed": shortcut, "clips_changed": before != after, "verify": "verified" if before != after else "unverifiable"}
    if open_now:
        out["dialog_open"] = open_now
    if before == after:
        out["next"] = "No clip moved. Look at the result with get_timeline or export_current_frame."
    return out


_last_press = [0.0]
