"""Phase 4.4: the agent view for the person. Offline: what it draws, its state file, the tool, and the blue 'waiting' frame.
No test opens a real window (Popen is replaced); the live check is scripts/agentview_check.py and the user's 10-minute test."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from resolve_studio_mcp import agentview


def test_it_draws_resolve_the_cursor_a_ripple_and_the_frame() -> None:
    shot = Image.new("RGB", (1600, 900), (40, 40, 40))
    now = time.time()
    img = agentview.compose(shot, {"cursor": {"x": 0.5, "y": 0.5, "t": now - 0.1, "click": True}}, now)
    assert img.size == (agentview.VIEW_W, agentview.VIEW_H)
    assert img.getpixel((0, 0)) == agentview.AMBER  # the AI works
    assert img.getpixel((agentview.VIEW_W // 2 + 2, agentview.VIEW_H // 2 + 6))[:3] == (255, 255, 255)  # the AI cursor
    waiting = agentview.compose(shot, {"waiting_until": now + 60}, now)
    assert waiting.getpixel((0, 0)) == agentview.BLUE  # waits for the person
    assert agentview.compose(None, {}, now).getpixel((0, 0)) == agentview.AMBER  # Resolve not visible: says so, still framed


def test_the_outline_is_clear_inside_and_the_corners_are_on_screen() -> None:
    ring = agentview.outline((200, 100), agentview.AMBER)
    assert ring.getpixel((0, 0)) == agentview.AMBER and ring.getpixel((100, 50)) == (0, 0, 0, 0)
    work = (0, 0, 1920, 1040)
    for corner in agentview.CORNERS:
        x, y = agentview.place(corner, work)
        assert 0 <= x <= 1920 - agentview.VIEW_W and 0 <= y <= 1040 - agentview.VIEW_H


def test_state_is_merged_and_the_cursor_only_drawn_while_it_runs(tmp_path: Path) -> None:
    agentview.point(tmp_path, 0.2, 0.3, click=True)
    assert "cursor" not in agentview.read_state(tmp_path)  # not running: nothing written
    agentview.write_state(tmp_path, run=True, corner="bottom_left")
    agentview.point(tmp_path, 0.2, 0.3, click=True)
    st = agentview.read_state(tmp_path)
    assert st["corner"] == "bottom_left" and st["cursor"]["click"] is True and st["pinned"] is True


def test_the_view_never_uses_input_or_focus_calls() -> None:
    text = Path(agentview.__file__).read_text(encoding="utf-8")
    code = text.split('"""', 2)[2]  # the code, not the module's description
    for banned in ("SetForegroundWindow", "SetFocus", "SendInput", "SetCursorPos", "mouse_event", "keybd_event", "SetActiveWindow"):
        assert f"{banned}(" not in code and f".{banned}" not in code, banned
    assert "SW_SHOWNOACTIVATE" in code and "WS_EX_NOACTIVATE" in code and "MA_NOACTIVATE" in code


@pytest.mark.skipif(sys.platform != "win32", reason="agent_view is Windows-only: elsewhere it refuses by design")
def test_the_tool_shows_moves_pins_and_hides(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import vision

    started: list[list[str]] = []

    class Proc:
        pid = 4242

    def popen(args: list[str], **kw: Any) -> Proc:
        started.append(args)
        assert kw["creationflags"] & subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
        return Proc()

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(vision, "_view_window", lambda: True)
    monkeypatch.setattr(agentview, "alive", lambda pid: pid == 4242)
    b = box(enable_ui_look=True)
    assert b.call("agent_view", action="status")["shown"] is False
    assert b.code("agent_view", action="move") == "NOT_FOUND"  # nothing to move yet
    shown = b.call("agent_view", action="show", corner="bottom_right")
    assert shown["shown"] and shown["verify"] == "verified" and started[0][1:3] == ["-m", "resolve_studio_mcp.agentview"]
    b.call("agent_view", action="show")  # already running: no second window
    assert len(started) == 1
    assert b.call("agent_view", action="move", corner="top_left")["corner"] == "top_left"
    assert b.call("agent_view", action="unpin")["pinned"] is False
    assert b.call("agent_view", action="pin")["pinned"] is True
    assert b.call("agent_view", action="hide")["shown"] is False
    assert agentview.read_state(b.rt.config.data_dir)["run"] is False  # the view ends by itself


def test_the_frame_turns_blue_while_an_approval_waits(box: Any) -> None:
    b = box()
    agentview.write_state(b.rt.config.data_dir, run=True)
    b.rt.window = None
    b.rt.broker.open("resolve_app", "d1", "Restart DaVinci Resolve", 4)
    assert agentview.read_state(b.rt.config.data_dir)["waiting_until"] > time.time()
