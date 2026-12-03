"""Windows only: keys and menus of Resolve, as a person would use them. Used by the ui tools, which are off unless the user allows them.

Before every key or click it checks that Resolve is in front and that no dialog is open. English interface only.
"""

from __future__ import annotations

import ctypes
import platform
import re
import time
from typing import Any

from .errors import ResolveError, need

MODS = {"CTRL": 0x11, "CONTROL": 0x11, "SHIFT": 0x10, "ALT": 0x12}
VK: dict[str, int] = {
    **{chr(x): x for x in range(0x30, 0x3A)},
    **{chr(x): x for x in range(0x41, 0x5B)},
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    **{f"NUMPAD{i}": 0x60 + i for i in range(10)},
    "SPACE": 0x20,
    "TAB": 0x09,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "HOME": 0x24,
    "END": 0x23,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "INSERT": 0x2D,
    "BACKSPACE": 0x08,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDOWN": 0x22,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    ";": 0xBA,
    "'": 0xDE,
    "[": 0xDB,
    "]": 0xDD,
    "-": 0xBD,
    "=": 0xBB,
    "`": 0xC0,
    "\\": 0xDC,
}
EXTENDED = {0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x2E, 0x2D, 0x21, 0x22}  # arrows and their neighbours
NUMPAD = {"+": 0x6B, "-": 0x6D, "*": 0x6A, "/": 0x6F, ".": 0x6E, "ENTER": 0x0D}
# Never chosen, whatever the caller says. Compared without case, dots and spaces at the end.
NEVER = re.compile(r"^(quit|exit)\b|^delete (project|database|library)|^(reset|revert) .*(preferences|layout)|^uninstall", re.I)
KEY_LINE = re.compile(r"^(?P<id>[A-Za-z][\w.]*)\s*:=\s*(?P<keys>.*?)\s*$")


def parse(combo: str) -> tuple[list[int], int]:
    """'Ctrl+Shift+B' -> (modifier codes, key code). 'Ctrl++' and 'Numpad+Enter' work, too."""
    text = combo.strip()
    need(text, "BAD_ARGUMENTS", "The shortcut is empty.")
    key = "+" if text.endswith("+") else text.rsplit("+", 1)[-1]
    rest = [x.strip().upper() for x in text[: len(text) - len(key)].split("+") if x.strip()]
    numpad = "NUMPAD" in rest
    mods = [m for m in rest if m != "NUMPAD"]
    key = key.strip().upper()
    if key == "+":
        code = NUMPAD["+"] if numpad else VK["="]  # '+' is Shift and = on this keyboard layout
        mods = mods if numpad or "SHIFT" in mods else [*mods, "SHIFT"]
    elif numpad:
        code = NUMPAD.get(key) or VK.get(f"NUMPAD{key}")
    else:
        code = VK.get(key)
    need(code is not None and all(m in MODS for m in mods), "BAD_ARGUMENTS", f"'{combo}' is not a shortcut I can press.", "Use a form such as Ctrl+Shift+B.")
    return [MODS[m] for m in mods], int(code or 0)


def parse_keys(text: str) -> list[dict[str, Any]]:
    """Resolve's exported shortcut list: 'command := Keys | Other keys' lines."""
    rows = []
    for line in text.splitlines():
        m = KEY_LINE.match(line)
        if m:
            rows.append({"command": m["id"], "shortcuts": [k.strip() for k in m["keys"].split(" | ") if k.strip()]})
    return rows


def refused(path: list[str]) -> bool:
    return any(NEVER.search(p.strip(" .…")) for p in path)


class Window:
    """The main window of Resolve."""

    def __init__(self) -> None:
        need(platform.system() == "Windows", "NOT_SUPPORTED_IN_THIS_VERSION", "Keys and menus work only on Windows.", "Use the other tools.")
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass
        self.user = ctypes.windll.user32
        self.handle, self.pid = self._find()

    def _find(self) -> tuple[int, int]:
        from .connection import resolve_process_running

        need(resolve_process_running() is not False, "RESOLVE_NOT_RUNNING", "DaVinci Resolve is not running.")
        found = [(h, p) for h, p, _, title in self._all() if title.startswith("DaVinci Resolve") and self._program(p) == "resolve.exe"]
        need(len(found) == 1, "UI_NOT_FOREGROUND", "The main window of Resolve was not found.", "Open a project in Resolve.")
        return found[0]

    def _program(self, pid: int) -> str:
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ""
        try:
            buf, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
            return buf.value.replace("\\", "/").rsplit("/", 1)[-1].lower()
        finally:
            kernel.CloseHandle(handle)

    def _pid(self, handle: int) -> int:
        out = ctypes.c_ulong()
        self.user.GetWindowThreadProcessId(handle, ctypes.byref(out))
        return out.value

    def _all(self) -> list[tuple[int, int, str, str]]:
        """(handle, process, class, title) of every visible window."""
        from ctypes import wintypes

        out: list[tuple[int, int, str, str]] = []

        def each(handle: int, _: Any) -> bool:
            if self.user.IsWindowVisible(handle):
                cls, title = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(300)
                self.user.GetClassNameW(handle, cls, 200)
                self.user.GetWindowTextW(handle, title, 300)
                out.append((handle, self._pid(handle), cls.value, title.value))
            return True

        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        self.user.EnumWindows(kind(each), 0)
        return out

    # ------------------------------------------------------------ checks
    def front(self) -> bool:
        return self._pid(self.user.GetForegroundWindow()) == self.pid

    def popups(self) -> list[int]:
        return [h for h, p, cls, _ in self._all() if p == self.pid and "Popup" in cls]

    def dialogs(self) -> list[tuple[int, str]]:
        """Other windows of Resolve that are not menus: dialogs and floating windows."""
        return [(h, title) for h, p, cls, title in self._all() if p == self.pid and h != self.handle and "Popup" not in cls and "ToolTip" not in cls]

    def ready(self) -> None:
        need(self.front(), "UI_NOT_FOREGROUND", "Resolve is not the window in front.", "Click on Resolve once and try again.")

    def no_dialog(self) -> None:
        names = [t or "without a title" for _, t in self.dialogs()]
        need(not names, "RESOLVE_BUSY", f"A window of Resolve is open: {', '.join(names)}.", "Close it in Resolve, then try again.")

    def to_front(self, seconds: float = 3.0) -> None:
        """Windows lets a program come to the front only after a key press, so Alt is tapped once."""
        end = time.monotonic() + seconds
        while not self.front() and time.monotonic() < end:
            if self.user.IsIconic(self.handle):
                self.user.ShowWindow(self.handle, 9)
            self.user.keybd_event(0x12, 0, 0, 0)
            self.user.SetForegroundWindow(self.handle)
            self.user.keybd_event(0x12, 0, 2, 0)
            time.sleep(0.25)
        self.ready()

    # ------------------------------------------------------------ keys and mouse
    def press(self, combo: str, checked: bool = True) -> None:
        mods, key = parse(combo)
        if checked:
            self.ready()
        codes = [(m, False) for m in mods] + [(key, False), (key, True)] + [(m, True) for m in reversed(mods)]
        for vk, up in codes:
            scan = self.user.MapVirtualKeyW(vk, 0)
            flags = (2 if up else 0) | (1 if vk in EXTENDED else 0)
            self.user.keybd_event(vk, scan, flags, 0)
            time.sleep(0.015)

    def move(self, x: int, y: int) -> None:
        self.user.SetCursorPos(int(x), int(y))
        self.user.mouse_event(1, 1, 0, 0, 0)  # a tiny real movement, so that the menu notices it
        self.user.mouse_event(1, 0xFFFFFFFF, 0, 0, 0)

    def click(self, x: int, y: int) -> None:
        self.ready()
        self.move(x, y)
        time.sleep(0.05)
        self.user.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.03)
        self.user.mouse_event(4, 0, 0, 0, 0)

    # ------------------------------------------------------------ menus
    @staticmethod
    def _wrap(handle: int) -> Any:
        try:
            from pywinauto.controls.uiawrapper import UIAWrapper
            from pywinauto.uia_element_info import UIAElementInfo
        except ImportError as exc:
            raise ResolveError("FEATURE_DISABLED", "Menus need the package pywinauto.", "Install it: pip install pywinauto.") from exc
        return UIAWrapper(UIAElementInfo(handle))

    def lines(self, handle: int) -> list[Any]:
        return [i for i in self._wrap(handle).children() if i.element_info.control_type == "MenuItem" and i.window_text()]

    def bar(self) -> dict[str, Any]:
        bars = [b for b in self._wrap(self.handle).descendants(control_type="MenuBar") if b.element_info.class_name == "UiMainMenuBar"]
        need(bars, "NOT_FOUND", "The menu bar of Resolve was not found.")
        out = {i.window_text(): i for i in bars[0].children() if i.window_text()}
        need({"File", "Edit", "View"} <= set(out), "NOT_SUPPORTED_IN_THIS_VERSION", "The menus are not in English.", "Set Resolve's language to English.")
        return out

    def new_popup(self, before: set[int], seconds: float) -> int | None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            new = [h for h in self.popups() if h not in before]
            if new:
                return new[0]
            time.sleep(0.05)
        return None

    def close_menus(self) -> bool:
        for _ in range(6):
            if not self.popups():
                return True
            if not self.front():
                return False
            self.press("Esc")
            time.sleep(0.2)
        return not self.popups()

    def open_path(self, path: list[str]) -> int:
        """Open the menu that holds path[-1]: path[0] is a name in the menu bar, the rest are submenus. Returns the open menu."""
        self.close_menus()
        self.no_dialog()
        self.ready()
        top = self.bar().get(path[0])
        need(top is not None, "NOT_FOUND", f"There is no menu '{path[0]}'.", f"Menus: {', '.join(self.bar())}.")
        r, before = top.rectangle(), set(self.popups())
        self.click(r.mid_point().x, r.mid_point().y)
        handle = need(self.new_popup(before, 3.0), "CALL_FAILED", f"The menu '{path[0]}' did not open.")
        for part in path[1:-1]:
            handle = self._open_sub(handle, part)
        return handle

    def find(self, handle: int, name: str) -> Any:
        def plain(text: str) -> str:
            return text.strip(" .…").lower()

        rows = self.lines(handle)
        found = [i for i in rows if i.window_text() == name] or [i for i in rows if plain(i.window_text()) == plain(name)]
        names = ", ".join(i.window_text() for i in rows[:40])
        need(len(found) == 1, "NOT_FOUND", f"There is no menu item '{name}' here.", f"Here: {names}.")
        need(found[0].is_enabled(), "CALL_FAILED", f"'{name}' is greyed out now.", "Open the right page and select a clip first.")
        return found[0]

    def _open_sub(self, handle: int, name: str) -> int:
        r = self.find(handle, name).rectangle()
        before = set(self.popups())
        for step in (30, 60, 45, 80):
            self.ready()
            self.move(r.left + min(step, r.width() // 2), r.mid_point().y)
            sub = self.new_popup(before, 0.9)
            if sub is not None:
                return sub
        raise ResolveError("CALL_FAILED", f"The submenu '{name}' did not open.", "Try again.")

    def list_menu(self, path: list[str]) -> list[dict[str, Any]]:
        try:
            handle = self.open_path([*path, "x"]) if path else 0
            if not path:
                return [{"name": n, "enabled": bool(i.is_enabled())} for n, i in self.bar().items()]
            return [{"name": i.window_text(), "enabled": bool(i.is_enabled())} for i in self.lines(handle)]
        finally:
            self.close_menus()

    def choose(self, path: list[str]) -> None:
        """Click one menu command."""
        need(len(path) >= 2, "BAD_ARGUMENTS", "Give the whole path, such as ['Edit', 'Undo'].")
        need(not refused(path), "FEATURE_DISABLED", f"'{path[-1]}' is never chosen by this server.", "Ask the user to do it.")
        done = False
        try:
            handle = self.open_path(path)
            r = self.find(handle, path[-1]).rectangle()
            self.click(r.left + min(40, r.width() // 2), r.mid_point().y)
            done = True
        finally:
            if not done:
                self.close_menus()
