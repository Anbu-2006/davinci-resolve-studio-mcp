"""Phase 4: live eyes, offline with recorded (made-up) captures; the live 10-minute test is a user step (docs/USER_TODO.md)."""

from __future__ import annotations

import time
from typing import Any

import pytest
from PIL import Image, ImageDraw

from resolve_studio_mcp import wincap
from resolve_studio_mcp.errors import ResolveError


def frame(n: int, page_tint: int = 40) -> Image.Image:
    """A made-up Resolve window, 1600x900: a moving square in the viewer, a still timeline."""
    img = Image.new("RGB", (1600, 900), (page_tint, page_tint, page_tint))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 504, 1600, 873), fill=(60, 60, 80))  # timeline
    x = 400 + n * 40
    d.rectangle((x, 150, x + 120, 270), fill=(230, 180, 40))  # in the viewer
    return img


def test_change_finds_the_moving_part_only() -> None:
    ratio, boxes = wincap.change(frame(0), frame(3))
    assert 0 < ratio < 0.2 and boxes
    x0, y0, x1, y1 = boxes[0]
    assert y1 <= 504 and 350 <= x0 <= 700  # around the square, not the timeline
    assert wincap.change(frame(2), frame(2))[0] == 0


def test_panel_crops_follow_the_page_layout() -> None:
    img = frame(0)
    viewer, how = wincap.crop(img, "edit", "viewer")
    assert how.startswith("approximate") and viewer.size == (int(0.78 * 1600) - int(0.22 * 1600), int(0.56 * 900) - int(0.06 * 900))
    assert wincap.crop(img, "edit", "full_resolve") == (img, "exact")
    with pytest.raises(ResolveError):
        wincap.crop(img, "edit", "mixer")  # not on the edit page


def test_events_are_text_and_see_playback() -> None:
    ring = wincap.Ring(grab=lambda: frame(0))
    now = time.time()
    for n in range(6):
        ring.add(frame(n), t=now - 6 + n)
    lines = wincap.events(list(ring.samples), "edit")
    assert lines and all("viewer changed" in x for x in lines) and "playback running?" in lines[-1]
    assert not any("timeline changed" in x for x in lines)
    still = wincap.Ring(grab=lambda: frame(0))
    for n in range(4):
        still.add(frame(1), t=now - 4 + n)
    assert wincap.events(list(still.samples), "edit") == []


def test_the_ring_keeps_only_the_last_seconds() -> None:
    ring = wincap.Ring(grab=lambda: frame(0), seconds=5)
    now = time.time()
    for n in range(20):
        ring.add(frame(n % 3), t=now - 20 + n)
    assert len(ring.samples) <= 6 and ring.samples[0].img.size[0] <= 480


def test_one_grid_picture_with_labels() -> None:
    sheet = wincap.grid_sheet([(f"f{n}", frame(n)) for n in range(6)], columns=3)
    assert sheet.size[0] == 1200 and len(wincap.jpeg(sheet, 1600)) > 1000
    assert Image.open(__import__("io").BytesIO(wincap.jpeg(frame(0), 4000))).size[0] <= 2576  # never over 2,576 px


def test_black_capture_is_noticed() -> None:
    assert wincap.is_black(Image.new("RGB", (800, 450))) and not wincap.is_black(frame(0))


def test_the_tools_use_only_the_background_capture(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import screen

    shots = iter([frame(0), frame(4), *[frame(n) for n in range(20)]])

    class Win:
        handle = 1

    monkeypatch.setattr(screen, "Window", lambda: Win())
    monkeypatch.setattr(wincap, "windows_only", lambda: None)
    monkeypatch.setattr(wincap, "capture", lambda handle: next(shots))
    b = box(enable_ui_look=True)
    d = b.envelope("screen_now", panel="viewer")
    assert d["ok"] and len(d["_images"]) == 1 and d["result"]["crop"].startswith("approximate")
    assert d["result"]["file"].endswith(".jpg")  # the picture's path is in the text too
    w = b.envelope("what_changed", panel="full_resolve")
    assert w["ok"] and "changed" in w["result"]["summary"] and len(w["_images"]) == 1
    g = b.call("watch", timeline=b.tl(), start=0, frames=24, cells=4)  # moves the playhead: a plan first, then the run
    assert g["ok"] and len(g["_images"]) == 1 and "pictures over 24 frames" in g["summary"], g
    assert not any(name in str(b.app.log) for name in ("SetForegroundWindow", "SendInput"))  # never to the front, no keys


def test_live_eyes_events_and_strip(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import screen

    class Win:
        handle = 1

    monkeypatch.setattr(screen, "Window", lambda: Win())
    monkeypatch.setattr(wincap, "windows_only", lambda: None)
    monkeypatch.setattr(wincap, "capture", lambda handle: frame(0))
    b = box(enable_ui_look=True)
    empty = b.envelope("live_eyes", action="events")
    assert not empty["ok"] and empty["error"]["code"] == "NOT_FOUND"  # nothing kept yet: says to start
    on = b.envelope("live_eyes", action="start")
    assert on["ok"] and on["result"]["live"] is True
    ring = b.rt.__dict__["live_ring"]
    ring.stop()
    now = time.time()
    for n in range(6):
        ring.add(frame(n), t=now - 6 + n)
    ev = b.envelope("live_eyes", action="events", seconds=10)
    assert ev["ok"] and any("viewer changed" in x for x in ev["result"]["events"]) and not ev["_images"]
    strip = b.envelope("live_eyes", action="strip", seconds=10, cells=4)
    assert strip["ok"] and len(strip["_images"]) == 1 and strip["result"]["cells"] <= 4
    assert b.envelope("live_eyes", action="stop")["result"]["live"] is False


def test_restore_asks_first_and_never_activates(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"min": True, "calls": []}

    def restore(handle: int) -> bool:
        state["calls"].append(handle)
        was, state["min"] = state["min"], False
        return was

    monkeypatch.setattr(wincap, "restore_quietly", restore)
    monkeypatch.setattr(wincap, "minimised", lambda handle: state["min"])
    b = box()
    assert b.code("resolve_app", action="restore") == "WAITING_APPROVAL" and not state["calls"]  # nothing before the person says yes
    b.rt.window = lambda title, text: ("yes", "ok")  # the person's click in the PC window
    w = b.call("resolve_app", action="restore")
    assert w["error"]["code"] == "WAITING_APPROVAL" and not state["calls"]
    req = w["error"]["request"]["request"]
    for _ in range(50):
        if b.call("approvals", action="status", request=req)["request"]["state"] == "approved":
            break
        time.sleep(0.1)
    done = b.call("resolve_app", action="restore")  # the same call again
    assert done["ok"] and done["restored"] is True and done["focus_taken"] is False and state["calls"] == [1], done


def test_screen_tools_are_off_until_the_setting(box: Any) -> None:
    b = box(enable_ui_look=False)
    d = b.envelope("screen_now")
    assert d["error"]["code"] == "FEATURE_DISABLED" and "enable_ui_look" in d["error"]["fix"]
