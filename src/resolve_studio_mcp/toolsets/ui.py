"""ui: menus and keys of Resolve. Off unless the user turned it on."""

from __future__ import annotations

import contextlib
import json
import tempfile
import time
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import dispatch, screen
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import track_items
from ..registry import tool
from ..serialize import page as paginate
from .common import Confirm, TimelineRef, missing, pick

Page8 = Literal["", "media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo"]


def allowed(c: Ctx) -> None:
    if not c.rt.config.enable_ui:
        raise ResolveError("FEATURE_DISABLED", "Menus and keys are turned off.", "Set RESOLVE_STUDIO_MCP_ENABLE_UI=1 and restart the server.")


def session(c: Ctx, page: str) -> screen.Window:
    """Resolve in front, on the wanted page, with nothing in the way."""
    need(not c.api(c.project, "Project.IsRenderingInProgress"), "RESOLVE_BUSY", "Resolve is rendering.", "Wait until it is finished.")
    put_back(c)
    if page and c.api(c.app, "Resolve.GetCurrentPage") != page:
        need(not c.planning, "BAD_ARGUMENTS", f"The page {page} is not open.", "Open it first with open_page.")  # a dry run does not move the view
        c.api(c.app, "Resolve.OpenPage", page)
        end = time.monotonic() + 8  # the Color page can take several seconds
        while (now := c.api(c.app, "Resolve.GetCurrentPage")) != page and time.monotonic() < end:
            time.sleep(0.25)
        time.sleep(1.0)
        need(now == page, "CALL_FAILED", f"Resolve did not open the page {page}; it is on {now}.")
    w = screen.Window()
    w.to_front()
    w.no_dialog()
    return w


def clips_now(c: Ctx) -> list[tuple[Any, ...]]:
    """Every clip and marker of the open timeline with its place, to see whether a command changed anything."""
    tl = c.project.GetCurrentTimeline()
    if not tl:
        return []
    clips = [(tt, n, i.GetName(), i.GetStart(), i.GetEnd()) for tt, n, i in track_items(tl)]
    marks = [("marker", f, m.get("color"), m.get("duration"), m.get("name")) for f, m in sorted((tl.GetMarkers() or {}).items())]
    return [*clips, *marks]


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
    out: dict[str, Any] = {"done": path if action == "choose" else f"undo x{times}", "timeline_changed": before != after}
    out["verify"] = "verified" if before != after else "unverifiable"
    if open_now:
        out["dialog_open"] = open_now
        out["next"] = "A window of Resolve is open and waits for the user. Nothing else works until it is closed."
    elif before == after:
        out["next"] = "No clip or marker changed. Look at the result with export_frame or get_timeline."
    return out


BUDGET = 25  # screen actions until the user agrees to more


def spend(c: Ctx) -> int:
    """Use one screen action. Returns how many are left."""
    state = c.rt.jobs.setdefault("screen actions", {"left": BUDGET})
    need(state["left"] > 0, "FEATURE_DISABLED", f"{BUDGET} screen actions were used.", "Ask the user, then call ui_screen action=more.")
    state["left"] -= 1
    return int(state["left"])


def screen_file(c: Ctx) -> Path:
    return c.rt.config.data_subdir("frames") / f"screen_{uuid.uuid4().hex[:8]}.jpg"


def changed_share(a: Path, b: Path) -> float:
    """Which share of the picture is different."""
    from PIL import Image, ImageChops

    with Image.open(a) as one, Image.open(b) as two:
        if one.size != two.size:
            return 1.0
        diff = ImageChops.difference(one.convert("L"), two.convert("L")).point(lambda v: 255 if v > 24 else 0)
        return round(diff.histogram()[255] / max(1, diff.width * diff.height), 4)


@tool("ui", gate="enable_ui", timeout=60)
def ui_locate(
    c: Ctx,
    query: Annotated[str, Field(description="Part of a name, or a kind such as Button, CheckBox, Slider")],
    page: Page8 = "",
    limit: Annotated[int, Field(ge=1, le=200)] = 40,
) -> dict[str, Any]:
    """Find buttons, fields and other parts of Resolve's window by name, with their place (0 to 1). Changes nothing. Many of Resolve's own
    controls have no name: look at a picture with ui_look then. Off unless RESOLVE_STUDIO_MCP_ENABLE_UI=1."""
    allowed(c)
    found = session(c, page).find_named(query, limit)
    return {"found": len(found), "parts": found}


# Where the panels are in Resolve's default layout (left, top, right, bottom from 0 to 1), measured on 21.2.0.6 in a full-screen window.
PANELS: dict[str, dict[str, tuple[float, float, float, float]]] = {
    "edit": {"viewer": (0.285, 0.08, 0.728, 0.665), "timeline": (0.0, 0.665, 1.0, 0.962), "inspector": (0.727, 0.08, 1.0, 0.667)},
    "fusion": {
        "viewer": (0.0, 0.08, 0.727, 0.605),
        "fusion_nodes": (0.0, 0.665, 0.727, 0.935),
        "inspector": (0.726, 0.08, 1.0, 0.945),
        "keyframes": (0.0, 0.665, 0.727, 0.935),
        "spline": (0.0, 0.665, 0.727, 0.935),
    },
    "color": {
        "viewer": (0.32, 0.08, 0.682, 0.41),
        "fusion_nodes": (0.68, 0.08, 1.0, 0.41),
        "scopes": (0.5, 0.585, 1.0, 0.962),
        "timeline": (0.0, 0.41, 1.0, 0.545),
    },
}


@tool("ui", gate="enable_ui_look", timeout=60)
def ui_look(
    c: Ctx,
    region: Annotated[
        Literal["full", "viewer", "timeline", "fusion_nodes", "inspector", "keyframes", "spline", "scopes"],
        Field(description="Which panel; places are those of the default layout"),
    ] = "full",
    max_edge: Annotated[int, Field(ge=0, le=2576, description="Longest side in pixels; 0 = what the eye test found")] = 0,
) -> Any:
    """Look at the screen of Resolve: the node graph, the Inspector values, keyframes, spline editor, scopes, viewer or timeline, as a picture of
    Resolve's own window. Only looks: no click, no key, no page change. For what is SET; use preview_animation or export_frame for how it LOOKS. Works
    while the person has other windows in front (Resolve's own window is read in the background). Off unless RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK=1."""
    from PIL import Image

    from .eyes import edge_for, evidence

    need(c.rt.config.enable_ui_look or c.rt.config.enable_ui, "FEATURE_DISABLED", "Looking at Resolve's window is turned off.", LOOK_OFF)
    w = screen.Window()
    in_front = w.front() and not w.covered_by()
    page = str(c.api(c.app, "Resolve.GetCurrentPage"))
    place = (0.0, 0.0, 1.0, 1.0) if region == "full" else PANELS.get(page, {}).get(region)
    need(
        place,
        "NOT_FOUND",
        f"The page {page} has no panel '{region}'.",
        f"Panels here: {', '.join(['full', *PANELS.get(page, {})])}. Other pages: open_page.",
    )
    if in_front:
        path = w.shot(screen_file(c).with_suffix(".png"))
        with Image.open(path) as img:
            full = img.convert("RGB").copy()
        path.unlink(missing_ok=True)
    else:  # the person works in another window: read Resolve's own window in the background, never bring it to the front
        from .. import wincap

        full = wincap.behind(w.handle).convert("RGB")
    x0, y0, x1, y1 = place or (0.0, 0.0, 1.0, 1.0)
    part = full.crop((int(x0 * full.width), int(y0 * full.height), int(x1 * full.width), int(y1 * full.height)))
    facts: dict[str, Any] = {
        "region": region,
        "page": page,
        "place_in_window": [x0, y0, x1, y1],
        "dialogs": [t for _, t in w.dialogs()],
        "captured": "front window" if in_front else "in the background (other windows are in front of Resolve)",
    }
    if region == "full":
        facts["note"] = "For ui_screen: x = pixel / width, y = pixel / height."
    return evidence(c, None, "screen", f"{page}_{region}", part, edge_for(c, max_edge), False, **facts)


LOOK_OFF = "Set RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK=1 and restart the server. In Claude chat you can use computer_screenshot or computer_zoom on Resolve's window instead."


@tool("ui", destructive=True, gate="enable_ui", timeout=90)
def ui_screen(
    c: Ctx,
    action: Literal["click", "double_click", "drag", "scroll", "type", "key", "more"],
    x: Annotated[float, Field(ge=0, le=1, description="Place in Resolve's window: 0 = left, 1 = right")] = 0,
    y: Annotated[float, Field(ge=0, le=1, description="0 = top, 1 = bottom")] = 0,
    x2: Annotated[float, Field(ge=0, le=1, description="drag: where to")] = 0,
    y2: Annotated[float, Field(ge=0, le=1)] = 0,
    text: Annotated[str, Field(max_length=500, description="type: the text; key: a shortcut such as Ctrl+Z")] = "",
    amount: Annotated[int, Field(ge=-20, le=20, description="scroll: up is positive")] = 0,
    undo_if_unchanged: Annotated[bool, Field(description="Press Ctrl+Z if nothing is different afterwards")] = False,
    page: Page8 = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Last resort: use the mouse and keys in Resolve's window, for things that have no other way (Magic Mask strokes, wheels,
    curves, windows, faders). Only inside Resolve, 25 actions until the user agrees to more, never on delete, overwrite or quit. After each
    action you get a picture. Try every other tool first. Off unless RESOLVE_STUDIO_MCP_ENABLE_UI=1."""
    from .vision import Picture, shrink

    allowed(c)
    if action == "more":
        c.ask(f"allow {BUDGET} more screen actions", actions=BUDGET)
        c.rt.jobs["screen actions"] = {"left": BUDGET}
        return {"left": BUDGET}
    if action == "type":
        missing(text=text)
    if action == "key":
        missing(text=text)
        screen.parse(text)
        need(text.replace(" ", "").lower() not in ("ctrl+q", "alt+f4"), "FEATURE_DISABLED", "These keys close Resolve.", "Ask the user to close it.")
    if action == "scroll":
        need(amount, "BAD_ARGUMENTS", "scroll needs an amount.", "Use a number from -20 to 20.")
    c.ask("use the mouse or keys in Resolve's window", **pick(screen_action=action, x=x, y=y, x2=x2 or None, y2=y2 or None, text=text or None))
    c.changing(f"screen {action}", x=x, y=y, text=text)
    w = session(c, page)
    left = spend(c)
    before, shot1 = clips_now(c), w.shot(screen_file(c))
    if action in ("click", "double_click"):
        w.point_click(x, y, action == "double_click")
    elif action == "drag":
        w.drag(x, y, x2, y2)
    elif action == "scroll":
        w.scroll(x, y, amount)
    elif action == "type":
        w.type_text(text)
    else:
        w.press(text)
    time.sleep(0.7)
    open_now = [t or "without a title" for _, t in w.dialogs()]
    share = changed_share(shot1, w.shot(screen_file(c))) if w.front() else 1.0
    undone = False
    if undo_if_unchanged and not open_now and share < 0.002 and before == clips_now(c) and action not in ("scroll",):
        w.press("Ctrl+Z")
        undone = True
    after = clips_now(c)
    c.rt.safety.audit(event="screen", action=action, x=x, y=y, text=text, project=c.project_name())
    last = screen_file(c)
    data, mime, pw, ph = shrink(w.shot(last), 1600) if w.front() else (b"", "", 0, 0)
    facts: dict[str, Any] = {
        "done": action,
        "picture_changed": share,
        "timeline_changed": before != after,
        "undone": undone,
        "actions_left": left,
        "verify": "verified" if before != after else "unverifiable",
        "next": "Look at the picture. Then check the result with export_frame or get_timeline.",
    }
    if open_now:
        facts["dialog_open"] = open_now
    return Picture(data, mime, width=pw, height=ph, **facts)


def shortcuts(c: Ctx) -> list[dict[str, Any]]:
    """The keyboard commands of the preset in use, from Resolve's own export. The preset stays as it is."""
    target = Path(tempfile.gettempdir()) / f"rsmcp_keys_{uuid.uuid4().hex[:8]}.txt"
    c.api(c.app, "Resolve.ExportKeyboardPreset", c.api(c.app, "Resolve.GetCurrentKeyboardPreset"), str(target), temporary=True)
    made = need(next((f for f in target.parent.glob(target.stem + "*") if f.is_file()), None), "CALL_FAILED", "Resolve wrote no keyboard file.")
    try:
        return screen.parse_keys(made.read_text(encoding="utf-8", errors="replace"))
    finally:
        made.unlink(missing_ok=True)


TEMPORARY = "RSMCP_temporary"
SPARE = [f"Ctrl+Alt+Shift+F{n}" for n in range(12, 0, -1)]


def window_found() -> bool:
    try:
        screen.Window()
    except ResolveError:
        return False
    return True


def note_file(c: Ctx) -> Path:
    return c.rt.config.data_subdir("ui") / "keyboard_preset_to_restore.json"


def put_back(c: Ctx) -> str:
    """After a crash: go back to the user's preset and remove the temporary one. Returns what was done, or ''."""
    note = note_file(c)
    if not note.is_file():
        return ""
    name = str(json.loads(note.read_text(encoding="utf-8")).get("preset", ""))
    have = list(c.api(c.app, "Resolve.GetKeyboardPresetList") or [])
    if name in have and c.api(c.app, "Resolve.GetCurrentKeyboardPreset") == TEMPORARY:
        c.api(c.app, "Resolve.LoadKeyboardPreset", name, approved=True)
    now = c.api(c.app, "Resolve.GetCurrentKeyboardPreset")
    need(now != TEMPORARY, "CALL_FAILED", "Resolve is still on the temporary keyboard preset.", f"Choose '{name}' in Keyboard Customization.")
    if TEMPORARY in have:
        c.api(c.app, "Resolve.DeleteKeyboardPreset", TEMPORARY, approved=True)
    note.unlink(missing_ok=True)
    return f"Your keyboard preset '{now}' is back."


@contextlib.contextmanager
def borrowed_key(c: Ctx, command: str, taken: set[str]) -> Any:
    """Lend a command a free key in a temporary preset, and always put the user's preset back."""
    before = str(c.api(c.app, "Resolve.GetCurrentKeyboardPreset"))
    need(before and before != TEMPORARY, "CALL_FAILED", "The name of your keyboard preset could not be read.")
    need('"' not in before and "\n" not in before, "CALL_FAILED", "The name of your keyboard preset has characters that do not work here.")
    key = need(next((k for k in SPARE if k.lower() not in taken), None), "CALL_FAILED", "No free key was found.")
    file = Path(tempfile.gettempdir()) / f"rsmcp_preset_{uuid.uuid4().hex[:8]}.txt"
    file.write_text(f'import "{before}"\n{command} := {key}\n', encoding="utf-8", newline="\n")
    note_file(c).write_text(json.dumps({"preset": before}), encoding="utf-8")  # first the note, then the change
    try:
        c.api(c.app, "Resolve.ImportKeyboardPreset", str(file), TEMPORARY, approved=True)
        need(c.api(c.app, "Resolve.GetCurrentKeyboardPreset") == TEMPORARY, "CALL_FAILED", "Resolve did not take the temporary keyboard preset.")
        got = {r["command"]: r["shortcuts"] for r in shortcuts(c)}
        need(got.get(command) == [key], "CALL_FAILED", f"Resolve did not give '{command}' a key.", "Use menu action=choose instead.")
        yield key
    finally:
        file.unlink(missing_ok=True)
        put_back(c)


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
    A command without a key gets one for a moment; your own preset is put back right after.
    Windows, Resolve in front. Pressing needs the user's agreement. Off unless RESOLVE_STUDIO_MCP_ENABLE_UI=1."""
    allowed(c)
    if action == "list":
        return paginate([r for r in shortcuts(c) if query.lower() in r["command"].lower()], 100)
    lend = False
    taken: set[str] = set()
    if command:
        rows = shortcuts(c)
        row = next((r for r in rows if r["command"].lower() == command.lower()), None)
        row = need(row, "NOT_FOUND", f"There is no keyboard command '{command}'.", "Find it with action=list.")
        need(not screen.NEVER.search(command) and "quit" not in command.lower(), "FEATURE_DISABLED", f"'{command}' is never pressed by this server.")
        command, lend = row["command"], not row["shortcuts"]
        taken = {k.replace(" ", "").lower() for r in rows for k in r["shortcuts"]}
        shortcut = row["shortcuts"][0] if row["shortcuts"] else "a temporary key"
    missing(shortcut=shortcut)
    if not lend:
        screen.parse(shortcut)
    need(shortcut.replace(" ", "").lower() not in ("ctrl+q", "alt+f4"), "FEATURE_DISABLED", "These keys close Resolve.", "Ask the user to close it.")
    c.ask("press a keyboard shortcut in Resolve", shortcut=shortcut, command=command, page=page or c.api(c.app, "Resolve.GetCurrentPage"))
    c.changing("press a keyboard shortcut", shortcut=shortcut)
    w = session(c, page)
    wait = 1.0 / max(c.rt.config.ui_rate_per_sec, 0.1) - (time.monotonic() - _last_press[0])
    if wait > 0:
        time.sleep(wait)
    before = clips_now(c)
    if lend:
        with borrowed_key(c, command, taken) as shortcut:
            time.sleep(0.5)  # Resolve needs a moment to know the new key
            w.press(shortcut)
            time.sleep(0.8)
    else:
        w.press(shortcut)
    _last_press[0] = time.monotonic()
    time.sleep(0.6)
    after, open_now = clips_now(c), [t or "without a title" for _, t in w.dialogs()]
    c.rt.safety.audit(event="keyboard", shortcut=shortcut, command=command, project=c.project_name())
    out: dict[str, Any] = {
        "pressed": shortcut,
        "key_was_borrowed": lend,
        "timeline_changed": before != after,
        "verify": "verified" if before != after else "unverifiable",
    }
    if open_now:
        out["dialog_open"] = open_now
    if before == after:
        out["next"] = "No clip or marker changed. Look at the result with get_timeline or export_current_frame."
    return out


_last_press = [0.0]


@tool("ui", destructive=True, gate="enable_script", timeout=90)
def run_inside(
    c: Ctx,
    action: Literal["status", "install", "remove", "run"],
    job: Literal["ping", "page_tools", "fusion_action"] = "ping",
    args: Annotated[dict[str, Any] | None, Field(description="fusion_action: {action, values}")] = None,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Jobs that run inside Resolve, through a small script in its Scripts menu: signed, at most 60 seconds old, only the named jobs, never
    code. install puts the script there (restart Resolve once). Needs RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1, and ..._ENABLE_UI=1 to start it."""
    if not c.rt.config.enable_script:
        raise ResolveError("FEATURE_DISABLED", "Scripts are turned off.", "Set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server.")
    target = dispatch.scripts_folder() / f"{dispatch.NAME}.py"
    if action == "status":
        return {"installed": dispatch.installed(c.rt.config), "file": str(target)}
    if action == "install":
        c.ask("put a small script into Resolve's Scripts folder", to=str(target), replaces_existing_file=target.exists())
        dispatch.key(c.rt.config)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(dispatch.script_text(c.rt.config), encoding="utf-8", newline="\n")
        c.rt.safety.audit(event="install_script", path=str(target))
        return {
            "installed": str(target),
            "verify": "verified" if dispatch.installed(c.rt.config) else "mismatch",
            "next": "Restart Resolve once, then use action=run.",
        }
    if action == "remove":
        c.ask("remove the script from Resolve's Scripts folder", file=str(target))
        target.unlink(missing_ok=True)
        return {"removed": str(target), "verify": "verified" if not target.exists() else "mismatch"}
    allowed(c)
    need(dispatch.installed(c.rt.config), "NOT_FOUND", "The script is not installed, or it is an old one.", "Use action=install.")
    c.ask("run a job inside Resolve", job=job, args=args)
    c.changing("run a job inside Resolve", job=job)
    w = session(c, "")
    job_id = dispatch.put_job(c.rt.config, job, args or {}, str(c.project_name()))
    try:
        w.choose(["Workspace", "Scripts", dispatch.NAME])
    except ResolveError as exc:
        if exc.code != "NOT_FOUND":
            raise
        time.sleep(1.5)  # Resolve reads the folder when the menu is opened, so a new script is there the second time
        job_id = dispatch.put_job(c.rt.config, job, args or {}, str(c.project_name()))
        w.choose(["Workspace", "Scripts", dispatch.NAME])
    return {"job": job, "result": dispatch.answer(c.rt.config, job_id, 20), "verify": "verified"}
