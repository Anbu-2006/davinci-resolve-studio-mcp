"""Pictures of Resolve's GPU-drawn window (pro upgrade M2): DXGI Desktop Duplication through dxcam, with Windows Graphics Capture (dxcam's
winrt backend) as the second engine for hybrid-GPU laptops. Never GDI BitBlt here (wincap.behind reads the window with PrintWindow when Resolve is behind other windows): they give black frames for Resolve's
OpenGL/DirectX viewer.

Desktop duplication reads the screen, so it is only allowed on Resolve's own window (R18): the window must already be the foreground
window (it is never brought to the front, R17), it must sit on the main monitor, and no other window may cover any of a grid of points
inside it. Otherwise the answer says why and nothing is captured. dxcam is an optional extra: pip install "resolve-studio-mcp[capture]".
"""

from __future__ import annotations

import ctypes
import platform
import time
from typing import Any

from PIL import Image

from .errors import ResolveError

GA_ROOT = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9


def _user() -> Any:
    if platform.system() != "Windows":
        raise ResolveError("NOT_SUPPORTED_IN_THIS_VERSION", "Viewport capture works on Windows only.", "Use export_frame for the picture.")
    return ctypes.windll.user32  # type: ignore[attr-defined]


def foreground() -> int:
    return int(_user().GetForegroundWindow() or 0)


def root(hwnd: int) -> int:
    return int(_user().GetAncestor(hwnd, GA_ROOT) or 0)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """The window's visible bounds (left, top, right, bottom) on the screen."""
    from ctypes import wintypes

    r = wintypes.RECT()
    try:
        ok = ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r)) == 0  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        ok = False
    if not ok:
        _user().GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return int(r.left), int(r.top), int(r.right), int(r.bottom)


def window_at(x: int, y: int) -> int:
    from ctypes import wintypes

    return root(int(_user().WindowFromPoint(wintypes.POINT(x, y)) or 0))


def screen_size() -> tuple[int, int]:
    u = _user()
    return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))


def covered(hwnd: int, rect: tuple[int, int, int, int], grid: int = 6) -> list[tuple[int, int]]:
    """Points inside the window where another window is on top."""
    left, top, right, bottom = rect
    out = []
    for i in range(grid):
        for j in range(grid):
            x = left + (right - left) * (2 * i + 1) // (2 * grid)
            y = top + (bottom - top) * (2 * j + 1) // (2 * grid)
            if window_at(x, y) != hwnd:
                out.append((x, y))
    return out


def check_window(hwnd: int) -> tuple[int, int, int, int]:
    """The rect to capture, or an error that says why this is not Resolve's own, visible, front window."""
    if not hwnd:
        raise ResolveError("RESOLVE_NOT_RUNNING", "Resolve's window was not found.")
    if root(foreground()) != hwnd:
        raise ResolveError(
            "UI_NOT_FOREGROUND",
            "Resolve is not the front window, so a screen picture would show other windows. Nothing was captured.",
            "Ask the person to click Resolve's window (it is never brought to the front by this server), or use export_frame.",
        )
    rect = window_rect(hwnd)
    w, h = screen_size()
    if rect[0] < 0 or rect[1] < 0 or rect[2] > w or rect[3] > h:
        raise ResolveError(
            "BAD_ARGUMENTS", "Resolve's window is not fully on the main monitor.", "Move it onto the main monitor, or use export_frame."
        )
    hidden = covered(hwnd, rect)
    if hidden:
        raise ResolveError(
            "UI_NOT_FOREGROUND", f"Another window covers part of Resolve ({len(hidden)} test points). Nothing was captured.",
            "Close or move the window in front of Resolve, or use export_frame.", points=hidden[:5],
        )  # fmt: skip
    return rect


def grab(rect: tuple[int, int, int, int], backend: str) -> Image.Image:
    """One frame of a screen region through dxcam (backend 'dxgi' or 'winrt')."""
    try:
        import dxcam  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ResolveError(
            "DEPENDENCY_MISSING", "The capture engine (dxcam) is not installed.", 'Install it with: pip install "resolve-studio-mcp[capture]".'
        ) from exc
    cam = dxcam.create(output_idx=0, backend=backend, processor_backend="numpy", output_color="RGB")
    try:
        frame = None
        for _ in range(20):  # dxcam answers None until the screen has a new frame
            frame = cam.grab(region=rect)
            if frame is not None:
                break
            time.sleep(0.05)
    finally:
        cam.release()
    if frame is None:
        raise ResolveError("CALL_FAILED", f"The {backend} capture gave no picture.", "Try again, or use export_frame.")
    return Image.fromarray(frame)


def capture(hwnd: int) -> tuple[Image.Image, str]:
    """Resolve's window through DXGI, else Windows Graphics Capture. Answers the picture and the engine that made it."""
    rect = check_window(hwnd)
    errors = []
    for backend in ("dxgi", "winrt"):
        try:
            img = grab(rect, backend)
        except ResolveError as exc:
            if exc.code == "DEPENDENCY_MISSING":
                raise
            errors.append(f"{backend}: {exc.message}")
            continue
        except Exception as exc:  # noqa: BLE001 - a backend that does not work on this PC: try the other
            errors.append(f"{backend}: {type(exc).__name__}: {exc}")
            continue
        if img.convert("L").getextrema()[1] > 8:  # not black
            return img, backend
        errors.append(f"{backend}: black picture")
    raise ResolveError("CALL_FAILED", f"Neither capture engine gave a picture ({'; '.join(errors)}).", "Use export_frame for the viewer.")
