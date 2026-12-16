"""Live eyes (v0.5.0 Phase 4): pictures of Resolve's OWN window in the background, and what changed between them.

Capture: PrintWindow with PW_RENDERFULLCONTENT into memory. It works while Resolve is behind other windows (not while minimised:
WINDOW_MINIMISED). Nothing is brought to the front, no key is pressed, the cursor never moves (R17/R18), and only windows of
Resolve's process are read. Windows.Graphics.Capture is the better engine for GPU content; it needs an extra package (a dependency
card), so this module reports when a capture came back black and says so instead of guessing.

The ring buffer keeps small pictures of the last 30 s while live mode is on; screen_events turns them into text lines, so the AI
spends almost no tokens while it waits. Panel crops come from Resolve's standard layout of each page: they are approximate, and
'full_resolve' is the exact window.
"""

from __future__ import annotations

import ctypes
import io
import platform
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageStat

from .errors import ResolveError, need

PW_CLIENTONLY, PW_RENDERFULLCONTENT = 1, 2
# Where each panel is in Resolve's standard layout (left, top, right, bottom as parts of the window), per page.
PANELS: dict[str, dict[str, tuple[float, float, float, float]]] = {
    "edit": {"viewer": (0.22, 0.06, 0.78, 0.56), "timeline": (0.0, 0.56, 1.0, 0.97), "inspector": (0.78, 0.06, 1.0, 0.56)},
    "cut": {"viewer": (0.18, 0.06, 0.82, 0.55), "timeline": (0.0, 0.55, 1.0, 0.97)},
    "color": {"viewer": (0.18, 0.06, 0.66, 0.52), "nodes": (0.66, 0.06, 1.0, 0.52), "scopes": (0.70, 0.52, 1.0, 0.97)},
    "fusion": {"viewer": (0.0, 0.06, 1.0, 0.52), "nodes": (0.0, 0.52, 0.76, 0.97), "inspector": (0.76, 0.06, 1.0, 0.97)},
    "fairlight": {"timeline": (0.0, 0.06, 0.66, 0.97), "mixer": (0.66, 0.06, 1.0, 0.97)},
    "deliver": {"viewer": (0.25, 0.06, 0.75, 0.55), "timeline": (0.0, 0.55, 1.0, 0.97)},
    "media": {"viewer": (0.25, 0.06, 0.75, 0.50)},
}
PANEL_NAMES = ("viewer", "timeline", "inspector", "nodes", "scopes", "mixer", "full_resolve")


def windows_only() -> None:
    need(platform.system() == "Windows", "NOT_SUPPORTED_IN_THIS_VERSION", "Screen pictures work only on Windows.", "Use export_frame.")


def capture(handle: int) -> Image.Image:
    """One picture of the inside of this window, in the background."""
    windows_only()
    from ctypes import wintypes

    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    user.IsIconic.argtypes = [wintypes.HWND]
    if user.IsIconic(handle):
        raise ResolveError(
            "WINDOW_MINIMISED", "Resolve's window is minimised, so it cannot be seen.",
            "Call resolve_app action=restore (the person approves; it is not brought to the front), or ask the person to restore it.",
        )  # fmt: skip
    r = wintypes.RECT()
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetClientRect(handle, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    need(w > 50 and h > 50, "UI_NOT_FOREGROUND", "Resolve's window is too small to see.")
    user.GetDC.restype = wintypes.HDC
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi.SelectObject.restype = wintypes.HGDIOBJ
    user.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    screen = user.GetDC(None)
    mem = gdi.CreateCompatibleDC(screen)
    bmp = gdi.CreateCompatibleBitmap(screen, w, h)
    old = gdi.SelectObject(mem, bmp)
    try:
        ok = user.PrintWindow(handle, mem, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        need(ok, "CALL_FAILED", "Windows could not make a picture of Resolve's window.", "Try again; if it repeats, use export_frame.")

        class BIH(ctypes.Structure):  # noqa: N801 - Windows struct
            _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                        ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                        ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                        ("biClrImportant", ctypes.c_uint32)]  # fmt: skip

        info = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)  # top-down rows
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        got = gdi.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(info), 0)
        need(got == h, "CALL_FAILED", "The picture of Resolve's window could not be read.")
        return Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1).copy()
    finally:
        gdi.SelectObject(mem, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        user.ReleaseDC(None, screen)


def restore_quietly(handle: int) -> bool:
    """Bring a minimised Resolve back to its size WITHOUT activating it (SW_SHOWNOACTIVATE): no focus taken. False = was not minimised."""
    windows_only()
    from ctypes import wintypes

    user = ctypes.windll.user32
    user.IsIconic.argtypes = [wintypes.HWND]
    if not user.IsIconic(handle):
        return False
    user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    user.ShowWindowAsync(handle, 4)
    return True


def minimised(handle: int) -> bool:
    windows_only()
    from ctypes import wintypes

    user = ctypes.windll.user32
    user.IsIconic.argtypes = [wintypes.HWND]
    return bool(user.IsIconic(handle))


def behind(handle: int) -> Image.Image:
    """Resolve's own window while other windows are in front of it (PrintWindow): measured live on 21.2.1.7 (2026-12-16) with
    Edge in front, the viewer, timeline and media pool all came through. Black means the GPU picture cannot be read this way here."""
    img = capture(handle)
    if is_black(img):
        raise ResolveError(
            "UI_NOT_FOREGROUND", "Resolve is behind other windows and its picture came back black on this graphics card.",
            "Ask the person to click on Resolve once (then the front-window capture is used), or use export_frame for the viewer.",
        )  # fmt: skip
    return img


def is_black(img: Image.Image) -> bool:
    return max(ImageStat.Stat(img.convert("L").resize((64, 36))).extrema[0]) < 8


def crop(img: Image.Image, page: str, panel: str) -> tuple[Image.Image, str]:
    """The panel's part of the window, and how exact it is."""
    if panel == "full_resolve":
        return img, "exact"
    box = PANELS.get(page, {}).get(panel)
    need(box is not None, "BAD_ARGUMENTS", f"The {page} page has no {panel} panel in the standard layout.",
         f"Panels on this page: {', '.join(PANELS.get(page, {})) or 'none'}; or panel=full_resolve.")  # fmt: skip
    w, h = img.size
    left, top, right, bottom = box  # type: ignore[misc]
    return img.crop((int(left * w), int(top * h), int(right * w), int(bottom * h))), "approximate (standard layout)"


def change(a: Image.Image, b: Image.Image, grid: tuple[int, int] = (16, 9), threshold: int = 24) -> tuple[float, list[tuple[int, int, int, int]]]:
    """How much changed (0..1) and the boxes around it, in b's pixels."""
    size = (grid[0] * 8, grid[1] * 8)
    da = ImageChops.difference(a.convert("L").resize(size), b.convert("L").resize(size)).point(lambda v: 255 if v > threshold else 0)
    cells = []
    for gy in range(grid[1]):
        for gx in range(grid[0]):
            part = da.crop((gx * 8, gy * 8, gx * 8 + 8, gy * 8 + 8))
            if ImageStat.Stat(part).mean[0] > 255 * 0.08:
                cells.append((gx, gy))
    ratio = len(cells) / (grid[0] * grid[1])
    sx, sy = b.size[0] / grid[0], b.size[1] / grid[1]
    boxes: list[list[int]] = []
    for gx, gy in cells:  # merge touching cells into boxes
        for bx in boxes:
            if bx[0] - 1 <= gx <= bx[2] + 1 and bx[1] - 1 <= gy <= bx[3] + 1:
                bx[0], bx[1], bx[2], bx[3] = min(bx[0], gx), min(bx[1], gy), max(bx[2], gx), max(bx[3], gy)
                break
        else:
            boxes.append([gx, gy, gx, gy])
    return ratio, [(int(x0 * sx), int(y0 * sy), int((x1 + 1) * sx), int((y1 + 1) * sy)) for x0, y0, x1, y1 in boxes[:12]]


def mark(img: Image.Image, boxes: list[tuple[int, int, int, int]]) -> Image.Image:
    out = img.copy()
    d = ImageDraw.Draw(out)
    for box in boxes:
        d.rectangle(box, outline=(255, 64, 32), width=max(2, img.size[0] // 400))
    return out


def jpeg(img: Image.Image, max_size: int = 1600) -> bytes:
    pic = img.copy()
    pic.thumbnail((min(max_size, 2576), min(max_size, 2576)))
    buf = io.BytesIO()
    pic.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def grid_sheet(frames: list[tuple[str, Image.Image]], columns: int = 4, cell_w: int = 400) -> Image.Image:
    """Timestamped cells, left to right, top to bottom."""
    if not frames:
        return Image.new("RGB", (cell_w, cell_w * 9 // 16), (16, 16, 16))
    cell_h = int(cell_w * frames[0][1].size[1] / max(1, frames[0][1].size[0]))
    rows = (len(frames) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell_w, rows * (cell_h + 18)), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    for n, (label, img) in enumerate(frames):
        x, y = (n % columns) * cell_w, (n // columns) * (cell_h + 18)
        sheet.paste(img.resize((cell_w, cell_h)), (x, y + 18))
        d.text((x + 4, y + 3), label, fill=(240, 240, 240))
    return sheet


# ------------------------------------------------------------------------------------ live mode: the ring buffer
@dataclass
class Sample:
    t: float
    img: Image.Image  # small (480 px wide): enough for change signals and a strip


@dataclass
class Ring:
    """The last `seconds` of pictures, taken every `every` seconds by a background thread while live mode is on."""

    grab: Any  # () -> Image (full window)
    seconds: float = 30.0
    every: float = 1.0
    samples: deque[Sample] = field(default_factory=deque)
    errors: int = 0
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="rsmcp-live-eyes")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def add(self, img: Image.Image, t: float | None = None) -> None:
        small = img.copy()
        small.thumbnail((480, 480))
        self.samples.append(Sample(t if t is not None else time.time(), small))
        cut = (t if t is not None else time.time()) - self.seconds
        while self.samples and self.samples[0].t < cut:
            self.samples.popleft()

    def _run(self) -> None:
        while not self._stop.wait(self.every):
            try:
                self.add(self.grab())
                self.errors = 0
            except Exception:  # noqa: BLE001 - Resolve closed or minimised: keep trying quietly, stop after 30 failures
                self.errors += 1
                if self.errors > 30:
                    self._stop.set()

    def since(self, seconds: float) -> list[Sample]:
        cut = time.time() - seconds
        return [s for s in tuple(self.samples) if s.t >= cut]  # a copy: the thread may add meanwhile


def events(samples: list[Sample], page: str, threshold: float = 0.02) -> list[str]:
    """Text lines: when which panel changed, and how much. Playback shows as the viewer changing in a row of samples."""
    out: list[str] = []
    running = 0
    for prev, cur in zip(samples, samples[1:]):
        parts = []
        for panel in PANELS.get(page, {}) or {"full_resolve": (0, 0, 1, 1)}:
            a, _ = crop(prev.img, page, panel) if panel != "full_resolve" else (prev.img, "")
            b, _ = crop(cur.img, page, panel) if panel != "full_resolve" else (cur.img, "")
            ratio, _ = change(a, b)
            if ratio >= threshold:
                parts.append(f"{panel} changed {ratio:.0%}")
        viewer_moving = any(p.startswith("viewer") for p in parts)
        running = running + 1 if viewer_moving else 0
        if parts:
            stamp = time.strftime("%H:%M:%S", time.localtime(cur.t))
            out.append(f"{stamp} " + "; ".join(parts) + ("; playback running?" if running >= 3 else ""))
    return out
