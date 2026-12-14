"""Background hands (v0.5.0 Phase 10): read Resolve's UI Automation tree and act without taking the focus or moving the cursor.

Order of action (10.2): a UIA pattern, then PostMessage to Resolve's own window. There is no SetForegroundWindow, no SendInput and no
real cursor movement in this module. Every action re-checks the Resolve PID and the target rectangle first; only visible, enabled
elements inside Resolve's main window are touched. DANGEROUS labels are refused before any pattern runs.

This is the unproven part of the route until the live Phase 10 session. The tool flag is off by default; the module itself is safe
to import and its tests use fake windows.
"""

from __future__ import annotations

import ctypes
import hashlib
import platform
import re
import time
from dataclasses import dataclass
from typing import Any

from .errors import ResolveError, need

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x0200, 0x0201, 0x0202, 0x0203
MK_LBUTTON = 0x0001
SAFE_KEYS = {
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "HOME": 0x24,
    "END": 0x23,
    "SPACE": 0x20,
    "TAB": 0x09,
    "ESC": 0x1B,
}
DANGER = re.compile(
    r"\b(quit|exit|close|delete|overwrite|replace|discard|don't save|do not save|erase|reset|remove all|format|uninstall|deactivate|minimize)\b",
    re.I,
)


def available() -> bool:
    try:
        import pywinauto  # noqa: F401
    except ImportError:
        return False
    return True


def need_deps() -> None:
    need(platform.system() == "Windows", "NOT_SUPPORTED_IN_THIS_VERSION", "Background hands work only on Windows.", "Use the API route.")
    need(
        available(),
        "DEPENDENCY_MISSING",
        "The approved UI Automation packages are not installed.",
        "Install pywinauto, comtypes and pywin32 (docs/plans/DEPENDENCY_CARDS_10.md).",
    )


@dataclass
class MainWindow:
    handle: int
    pid: int


def desktop_state() -> dict[str, Any]:
    """The foreground window, the cursor place and Windows' last-input tick. Measurement only."""
    # All measurements must use the same DPI space as screen.Window. Setting it again is harmless ("access denied").
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except OSError:
        pass
    user = ctypes.windll.user32

    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    point = Point()
    user.GetCursorPos(ctypes.byref(point))
    info = LastInput(ctypes.sizeof(LastInput), 0)
    user.GetLastInputInfo(ctypes.byref(info))
    return {"foreground": int(user.GetForegroundWindow()), "cursor": [int(point.x), int(point.y)], "last_input": int(info.dwTime)}


def main_window() -> MainWindow:
    """Resolve's main window, from its PID, without activating it."""
    need_deps()
    from .screen import Window

    found = Window()
    return MainWindow(found.handle, found.pid)


def _connect(window: MainWindow) -> Any:
    from pywinauto.application import Application

    try:
        app = Application(backend="uia").connect(process=window.pid, timeout=8)
    except Exception as exc:  # pywinauto has no small exception type for a vanished process
        raise ResolveError("NOT_FOUND", f"Resolve's UI Automation tree could not be opened: {str(exc)[:200]}", "Open a project in Resolve.") from exc
    return app.window(handle=window.handle)


def _rect(element: Any) -> Any:
    try:
        return element.rectangle()
    except Exception:  # pywinauto wrapper errors (element disappeared)
        return None


def _name(element: Any) -> str:
    try:
        return str(element.window_text() or "").strip()
    except Exception:  # noqa: BLE001 - pywinauto wrapper errors (element disappeared)
        return ""


def _info(element: Any) -> dict[str, Any]:
    raw = element.element_info
    rect = _rect(element)
    control_type = str(getattr(raw, "control_type", "") or "")
    state = None
    if control_type.lower() in ("checkbox", "radiobutton"):
        pattern = _pattern(element, "iface_toggle")
        if pattern is not None:
            state = _toggle_state(pattern)
    return {
        "name": _name(element),
        "control_type": control_type,
        "automation_id": str(getattr(raw, "automation_id", "") or ""),
        "class_name": str(getattr(raw, "class_name", "") or ""),
        "enabled": bool(getattr(element, "is_enabled", lambda: False)()),
        "visible": bool(getattr(element, "is_visible", lambda: False)()),
        "rect": [int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)] if rect else None,
        "toggle_state": state,
    }


def tree(window: MainWindow, limit: int = 300) -> list[dict[str, Any]]:
    """Named UIA elements, in tree order, capped; never calls a pattern or activates anything."""
    main = _connect(window)
    out: list[dict[str, Any]] = []
    for element in main.descendants():
        row = _info(element)
        if (row["name"] or row["automation_id"]) and row["rect"] != [0, 0, 0, 0]:
            out.append(row)
        if len(out) >= max(1, min(limit, 1000)):
            break
    return out


def find(window: MainWindow, query: str = "", control_type: str = "", automation_id: str = "", limit: int = 40) -> list[dict[str, Any]]:
    """Find named parts below Resolve's main window. A blank query means every named part (capped)."""
    q, ct, aid = query.strip().lower(), control_type.strip().lower(), automation_id.strip().lower()
    rows = []
    for row in tree(window, limit=2000):
        if ct and row["control_type"].lower() != ct:
            continue
        if aid and aid not in row["automation_id"].lower():
            continue
        if q and q not in row["name"].lower() and q not in row["automation_id"].lower():
            continue
        rows.append(row)
        if len(rows) >= max(1, min(limit, 200)):
            break
    return rows


def _inside(rect: list[int] | None, main_rect: Any) -> bool:
    if not rect or not main_rect:
        return False
    l, t, r, b = rect
    return r > l and b > t and l >= main_rect.left - 2 and t >= main_rect.top - 2 and r <= main_rect.right + 2 and b <= main_rect.bottom + 2


def _pick(window: MainWindow, query: str, control_type: str = "", automation_id: str = "") -> tuple[Any, dict[str, Any]]:
    """One match, or a clear ambiguity error. Re-checks the window and the rectangle immediately before acting."""
    main = _connect(window)
    q, ct, aid = query.strip().lower(), control_type.strip().lower(), automation_id.strip().lower()
    need(q or aid, "BAD_ARGUMENTS", "Give the name of the part to use.", "ui_read action=find first.")
    main_rect = _rect(main)
    exact, partial = [], []
    for element in main.descendants():
        row = _info(element)
        if not (row["name"] or row["automation_id"]) or not _inside(row["rect"], main_rect):
            continue
        if ct and row["control_type"].lower() != ct:
            continue
        if aid and aid != row["automation_id"].lower():
            continue
        name = row["name"].lower()
        if aid or (q and (name == q or row["automation_id"].lower() == q)):
            exact.append((element, row))
        elif q and (q in name or q in row["automation_id"].lower()):
            partial.append((element, row))
    found = exact or partial
    need(found, "NOT_FOUND", f"No visible part of Resolve is called '{query}'.", "ui_read action=find with a shorter word.")
    need(len(found) == 1, "AMBIGUOUS", f"'{query}' fits {len(found)} parts of Resolve.", "Add control_type or automation_id from ui_read.")
    element, row = found[0]
    need(row["enabled"], "FEATURE_DISABLED", f"'{row['name'] or row['automation_id']}' is disabled.", "Look at Resolve and try another part.")
    label = row["name"].strip() or row["automation_id"].strip()
    need(not DANGER.search(label), "FEATURE_DISABLED", f"'{label}' is never used by the background route.", "Ask the person to do that step.")
    need(
        row["control_type"].lower() not in ("menuitem", "menubar"),
        "FEATURE_DISABLED",
        f"'{label}' is a menu: opening menus can take the focus.",
        "Use menu action=choose with the normal foreground route, or the person.",
    )
    # The window must still be the same process and the part must still be inside it.
    from .screen import Window

    now = Window()
    need(
        now.handle == window.handle and now.pid == window.pid,
        "UI_NOT_FOREGROUND",
        "Resolve's window changed during the action.",
        "Read the tree again.",
    )
    need(_inside(_info(element)["rect"], _rect(main)), "CALL_FAILED", f"'{label}' moved outside Resolve's window.", "Read the tree again.")
    return element, row


def _pattern(element: Any, *names: str) -> Any:
    for name in names:
        try:
            return getattr(element, name)
        except (AttributeError, TypeError):
            continue
    return None


def invoke(window: MainWindow, query: str, control_type: str = "", automation_id: str = "") -> dict[str, Any]:
    """Invoke/Select a UIA part without a mouse. Returns what changed (the caller re-reads the tree)."""
    element, row = _pick(window, query, control_type, automation_id)
    pattern = _pattern(element, "iface_invoke", "iface_selection_item", "iface_legacy_iaccessible")
    need(
        pattern,
        "NOT_SUPPORTED_IN_THIS_VERSION",
        f"'{row['name']}' has no Invoke/Select pattern.",
        "Use click with a picture and a normal click only if the person allowed it.",
    )
    for method in ("Invoke", "Select", "DoDefaultAction"):
        call = getattr(pattern, method, None)
        if call is not None:
            call()
            break
    return {"action": "invoke", **row, "via": "uia"}


def toggle(window: MainWindow, query: str, value: bool | None = None, control_type: str = "", automation_id: str = "") -> dict[str, Any]:
    """Toggle a check box/button with TIA, or set its ToggleState where the control supports it."""
    element, row = _pick(window, query, control_type, automation_id)
    pattern = _pattern(element, "iface_toggle")
    need(pattern, "NOT_SUPPORTED_IN_THIS_VERSION", f"'{row['name']}' has no Toggle pattern.", "Use value or invoke if the control offers it.")
    before = _toggle_state(pattern)
    pattern.Toggle()
    after = _toggle_state(pattern)
    return {
        "action": "toggle",
        **row,
        "via": "uia",
        "value": value if value is not None else None,
        "toggle_before": before,
        "toggle_after": after,
        "verify": "verified" if before is not None and after is not None and before != after else "unverifiable",
    }


def _toggle_state(pattern: Any) -> int | None:
    try:
        return int(pattern.CurrentToggleState)
    except (AttributeError, TypeError, ValueError):
        return None


def set_value(window: MainWindow, query: str, value: str, control_type: str = "", automation_id: str = "") -> dict[str, Any]:
    """Set a value through UIA's Value pattern. No key is typed and no focus is taken."""
    element, row = _pick(window, query, control_type, automation_id)
    pattern = _pattern(element, "iface_value")
    need(pattern, "NOT_SUPPORTED_IN_THIS_VERSION", f"'{row['name']}' has no Value pattern.", "Use a normal field in Resolve, or the person.")
    pattern.SetValue(value)
    try:
        read = str(pattern.CurrentValue)
    except Exception:  # noqa: BLE001
        read = ""
    return {"action": "set_value", **row, "via": "uia", "read_back": read, "verify": "verified" if read == value else "unverifiable"}


# ------------------------------------------------------------------------------------ PostMessage fallback
def _client_point(window: MainWindow, rect: list[int]) -> tuple[int, int]:
    from ctypes import wintypes

    user = ctypes.windll.user32
    point = wintypes.POINT((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
    user.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    need(user.ScreenToClient(window.handle, ctypes.byref(point)), "CALL_FAILED", "The part's place could not be translated to Resolve's window.")
    return int(point.x), int(point.y)


def _post(window: MainWindow, message: int, wparam: int, lparam: int) -> None:
    from ctypes import wintypes

    user = ctypes.windll.user32
    user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.PostMessageW.restype = wintypes.BOOL
    need(user.PostMessageW(window.handle, message, wparam, lparam), "CALL_FAILED", "Windows did not accept the background message.")
    time.sleep(0.05)


def click_bg(window: MainWindow, query: str = "", x: float = 0, y: float = 0, control_type: str = "", automation_id: str = "") -> dict[str, Any]:
    """Click at a part's centre (or a 0..1 place in the window) with PostMessage; the real cursor never moves."""
    if query or automation_id:
        _, row = _pick(window, query, control_type, automation_id)
        need(row["rect"], "NOT_FOUND", "The part has no place.")
        point = _client_point(window, row["rect"])
    else:
        need(0 <= x <= 1 and 0 <= y <= 1, "BAD_ARGUMENTS", "x and y must be from 0 to 1.")
        from ctypes import wintypes

        r = wintypes.RECT()
        ctypes.windll.user32.GetClientRect(window.handle, ctypes.byref(r))
        point = (int(x * (r.right - r.left)), int(y * (r.bottom - r.top)))
    lparam = (point[1] << 16) | (point[0] & 0xFFFF)
    _post(window, WM_MOUSEMOVE, 0, lparam)
    _post(window, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
    _post(window, WM_LBUTTONUP, 0, lparam)
    return {"action": "click", "via": "postmessage", "client_point": list(point), "real_cursor_moved": False}


def key_bg(window: MainWindow, key: str) -> dict[str, Any]:
    """One unmodified safe key to Resolve's window (arrows, page keys, Home/End, Space, Tab, Esc)."""
    code = SAFE_KEYS.get(key.strip().upper())
    need(code is not None, "BAD_ARGUMENTS", f"'{key}' is not a safe unmodified key.", f"Use: {', '.join(SAFE_KEYS)}.")
    _post(window, WM_KEYDOWN, int(code), 0)
    _post(window, WM_KEYUP, int(code), 0xC0000001)
    return {"action": "key", "key": key.upper(), "via": "postmessage", "real_cursor_moved": False}


def type_bg(window: MainWindow, text: str) -> dict[str, Any]:
    """Type plain text with WM_CHAR messages. No focus, no keyboard state, no SendInput."""
    need(text and len(text) <= 500, "BAD_ARGUMENTS", "Give 1 to 500 characters.")
    need(not any(ord(ch) < 9 for ch in text), "BAD_ARGUMENTS", "Control characters cannot be typed in the background.")
    for ch in text:
        _post(window, WM_CHAR, ord(ch), 1)
    return {"action": "type", "via": "postmessage", "characters": len(text), "real_cursor_moved": False}


def fingerprint(window: MainWindow) -> str:
    rows = tree(window, limit=1000)
    body = "\n".join(f"{r['name']}|{r['control_type']}|{r.get('toggle_state')}|{r['rect']}" for r in rows)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
