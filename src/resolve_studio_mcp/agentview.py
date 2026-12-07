"""Agent view (v0.5.0 Phase 4.4): a small window for the person that shows what the AI sees of Resolve.

It is a program of its own (`python -m resolve_studio_mcp.agentview <data_dir> <server pid>`), so it never disturbs the server.
The window is made with WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW from the start and shown with
SW_SHOWNOACTIVATE: clicks go through it to the window below, it is not in the taskbar or Alt+Tab, and it never takes the focus.
It shows Resolve's own window (background capture, wincap), the AI's cursor and click ripples (only here: the person's cursor never
moves, Phase 10.3), and a thin frame around Resolve: amber while the AI works, blue while it waits for the person.

The server talks to it only through `<data_dir>/agentview/state.json`. The view ends by itself when the server ends, when the state
says so, or when the state file is gone.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

AMBER, BLUE = (255, 176, 0, 255), (60, 140, 255, 255)
VIEW_W, VIEW_H, EDGE = 384, 216, 3
CORNERS = ("top_right", "top_left", "bottom_right", "bottom_left")
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x8, 0x08000000
EX_STYLE = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
WS_POPUP, SW_HIDE, SW_SHOWNOACTIVATE = 0x80000000, 0, 4
RIPPLE_S = 0.6


# ------------------------------------------------------------------------------------------------ the server side
def state_file(data_dir: Path) -> Path:
    folder = data_dir / "agentview"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "state.json"


def read_state(data_dir: Path) -> dict[str, Any]:
    try:
        return json.loads(state_file(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(data_dir: Path, **change: Any) -> dict[str, Any]:
    """Merge `change` into the state (written whole, then renamed, so the view never reads half a file)."""
    state = {"run": False, "hidden": False, "pinned": True, "corner": "top_right", "waiting_until": 0.0, **read_state(data_dir), **change}
    path = state_file(data_dir)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, path)
    return state


def point(data_dir: Path, x: float, y: float, click: bool = False) -> None:
    """Where the AI's cursor is (0..1 of Resolve's window). Only the agent view draws it; nothing moves the real cursor."""
    if read_state(data_dir).get("run"):
        write_state(data_dir, cursor={"x": float(x), "y": float(y), "t": time.time(), "click": bool(click)})


def alive(pid: int) -> bool:
    if not pid:
        return False
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
        return code.value == 259  # STILL_ACTIVE
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


# ------------------------------------------------------------------------------------------------ what it draws
def frame_colour(state: dict[str, Any], now: float | None = None) -> tuple[int, int, int, int]:
    return BLUE if float(state.get("waiting_until") or 0) > (now or time.time()) else AMBER


def compose(shot: Image.Image | None, state: dict[str, Any], now: float | None = None) -> Image.Image:
    """The picture in the view: Resolve scaled down, the AI cursor, a ripple after a click, and the frame colour."""
    now = now or time.time()
    img = Image.new("RGBA", (VIEW_W, VIEW_H), (24, 24, 28, 255))
    d = ImageDraw.Draw(img)
    if shot is None:
        d.text((16, VIEW_H // 2 - 8), "Resolve is not visible", fill=(220, 220, 220, 255))
    else:
        small = shot.convert("RGB")
        small.thumbnail((VIEW_W - 2 * EDGE, VIEW_H - 2 * EDGE))
        left, top = (VIEW_W - small.width) // 2, (VIEW_H - small.height) // 2
        img.paste(small, (left, top))
        cur = state.get("cursor") or {}
        if cur and now - float(cur.get("t", 0)) < 30:
            x, y = left + float(cur["x"]) * small.width, top + float(cur["y"]) * small.height
            d.polygon([(x, y), (x, y + 14), (x + 4, y + 10), (x + 10, y + 10)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
            age = now - float(cur.get("t", 0))
            if cur.get("click") and age < RIPPLE_S:
                r = 4 + 18 * age / RIPPLE_S
                d.ellipse((x - r, y - r, x + r, y + r), outline=frame_colour(state, now), width=2)
    colour = frame_colour(state, now)
    for n in range(EDGE):
        d.rectangle((n, n, VIEW_W - 1 - n, VIEW_H - 1 - n), outline=colour)
    return img


def outline(size: tuple[int, int], colour: tuple[int, int, int, int], width: int = 2) -> Image.Image:
    """A frame of `width` pixels, clear inside: laid around Resolve's window."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for n in range(width):
        d.rectangle((n, n, size[0] - 1 - n, size[1] - 1 - n), outline=colour)
    return img


def place(corner: str, work: tuple[int, int, int, int], margin: int = 16) -> tuple[int, int]:
    left, top, right, bottom = work
    x = right - VIEW_W - margin if corner.endswith("right") else left + margin
    y = bottom - VIEW_H - margin if corner.startswith("bottom") else top + margin
    return x, y


# ------------------------------------------------------------------------------------------------ the window (Windows only)
class _Layered:
    """A layered, click-through, never-activated popup window painted with UpdateLayeredWindow."""

    def __init__(self, user: Any, gdi: Any, cls: str, title: str) -> None:
        self.user, self.gdi = user, gdi
        self.hwnd = user.CreateWindowExW(EX_STYLE | WS_EX_TOPMOST, cls, title, WS_POPUP, 0, 0, 1, 1, None, None, None, None)
        self.shown = False

    def paint(self, img: Image.Image, x: int, y: int) -> None:
        from ctypes import wintypes

        w, h = img.size
        data = img.convert("RGBA").tobytes("raw", "BGRA")  # alpha is 0 or 255 here, so it is already premultiplied

        class BMI(ctypes.Structure):
            _fields_ = [  # noqa: RUF012
                ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]  # fmt: skip

        class BLEND(ctypes.Structure):
            _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]  # noqa: RUF012

        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        screen = self.user.GetDC(None)
        mem = self.gdi.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        bmp = self.gdi.CreateDIBSection(mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        try:
            ctypes.memmove(bits, data, len(data))
            old = self.gdi.SelectObject(mem, bmp)
            pos, size, src = wintypes.POINT(x, y), wintypes.SIZE(w, h), wintypes.POINT(0, 0)
            blend = BLEND(0, 0, 255, 1)  # AC_SRC_OVER, per-pixel alpha
            self.user.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(pos), ctypes.byref(size), mem, ctypes.byref(src), 0, ctypes.byref(blend), 2)
            self.gdi.SelectObject(mem, old)
        finally:
            self.gdi.DeleteObject(bmp)
            self.gdi.DeleteDC(mem)
            self.user.ReleaseDC(None, screen)
        if not self.shown:
            self.user.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            self.shown = True

    def hide(self) -> None:
        if self.shown:
            self.user.ShowWindow(self.hwnd, SW_HIDE)
            self.shown = False

    def topmost(self, on: bool) -> None:
        # HWND_TOPMOST / HWND_NOTOPMOST; SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        self.user.SetWindowPos(self.hwnd, ctypes.c_void_p(-1 if on else -2), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)


def _api() -> tuple[Any, Any]:
    from ctypes import wintypes

    user, gdi = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
    H = wintypes.HANDLE
    user.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, H, H, H, ctypes.c_void_p]  # fmt: skip
    user.CreateWindowExW.restype = wintypes.HWND
    user.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.DefWindowProcW.restype = ctypes.c_ssize_t
    user.GetDC.argtypes, user.GetDC.restype = [wintypes.HWND], H
    user.ReleaseDC.argtypes = [wintypes.HWND, H]
    user.UpdateLayeredWindow.argtypes = [wintypes.HWND, H, ctypes.c_void_p, ctypes.c_void_p, H, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD]  # fmt: skip
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetWindowPos.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.IsIconic.argtypes = [wintypes.HWND]
    user.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user.PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user.TranslateMessage.argtypes = [ctypes.c_void_p]
    user.DispatchMessageW.argtypes = [ctypes.c_void_p]
    user.DestroyWindow.argtypes = [wintypes.HWND]
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [H], H
    gdi.CreateDIBSection.argtypes = [H, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD]
    gdi.CreateDIBSection.restype = H
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [H, H], H
    gdi.DeleteObject.argtypes = [H]
    gdi.DeleteDC.argtypes = [H]
    return user, gdi


def run(data_dir: Path, parent: int, tick: float = 0.25, grab_every: float = 1.0) -> None:
    """The view's loop. Never calls SetForegroundWindow, SetFocus, SendInput or SetCursorPos."""
    from ctypes import wintypes

    from . import screen, wincap

    user, gdi = _api()
    proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    def wndproc(hwnd: int, msg: int, wp: int, lp: int) -> int:
        if msg == 0x21:  # WM_MOUSEACTIVATE: never activate
            return 3  # MA_NOACTIVATE
        return user.DefWindowProcW(hwnd, msg, wp, lp)

    keep = proc(wndproc)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [  # noqa: RUF012
            ("style", wintypes.UINT), ("proc", proc), ("cls_extra", ctypes.c_int), ("wnd_extra", ctypes.c_int),
            ("inst", wintypes.HANDLE), ("icon", wintypes.HANDLE), ("cursor", wintypes.HANDLE), ("brush", wintypes.HANDLE),
            ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR),
        ]  # fmt: skip

    cls = "RSMCPAgentView"
    user.RegisterClassW(ctypes.byref(WNDCLASS(0, keep, 0, 0, None, None, None, None, None, cls)))
    view, frame = _Layered(user, gdi, cls, "resolve-studio agent view"), _Layered(user, gdi, cls, "resolve-studio frame")
    handle, found_at, shot, shot_at = 0, 0.0, None, 0.0
    last_frame: tuple[Any, ...] = ()
    msg = wintypes.MSG()
    while True:
        while user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            user.TranslateMessage(ctypes.byref(msg))
            user.DispatchMessageW(ctypes.byref(msg))
        state = read_state(data_dir)
        if not state.get("run") or not alive(parent):
            break
        now = time.time()
        if not handle and now - found_at > 5:
            found_at = now
            with contextlib.suppress(Exception):
                handle = screen.Window().handle
        visible = bool(handle) and not user.IsIconic(handle)
        if visible and now - shot_at >= grab_every:
            shot_at = now
            try:
                shot = wincap.capture(handle)
            except Exception:  # noqa: BLE001 - Resolve closed: look for it again
                handle, shot, visible = 0, None, False
        if state.get("hidden"):
            view.hide()
            frame.hide()
        else:
            work = wintypes.RECT()
            user.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
            x, y = place(str(state.get("corner") or "top_right"), (work.left, work.top, work.right, work.bottom))
            view.paint(compose(shot if visible else None, state, now), x, y)
            view.topmost(bool(state.get("pinned", True)))
            if visible:
                r = wintypes.RECT()
                user.GetWindowRect(handle, ctypes.byref(r))
                key = (r.left, r.top, r.right, r.bottom, frame_colour(state, now))
                if key != last_frame and r.right - r.left > 8 and r.bottom - r.top > 8:
                    frame.paint(outline((r.right - r.left, r.bottom - r.top), key[4]), r.left, r.top)
                    last_frame = key
            else:
                frame.hide()
                last_frame = ()
        time.sleep(tick)
    view.hide()
    frame.hide()
    user.DestroyWindow(view.hwnd)
    user.DestroyWindow(frame.hwnd)


if __name__ == "__main__":
    if sys.platform != "win32" or len(sys.argv) < 3:
        sys.exit(2)
    run(Path(sys.argv[1]), int(sys.argv[2]))
