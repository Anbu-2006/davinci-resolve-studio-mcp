"""Phase 10 background hands: UIA reads and pattern actions on a fake tree, PostMessage fallback, OCR, no focus/cursor path."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image, ImageDraw, ImageFont

from resolve_studio_mcp import hands, ocr_win
from resolve_studio_mcp.errors import ResolveError

WINDOW = hands.MainWindow(handle=11, pid=22)


class Rect:
    def __init__(self, left: int, top: int, right: int, bottom: int) -> None:
        self.left, self.top, self.right, self.bottom = left, top, right, bottom


class ElementInfo:
    def __init__(self, control_type: str, automation_id: str = "", class_name: str = "") -> None:
        self.control_type, self.automation_id, self.class_name = control_type, automation_id, class_name


class Pattern:
    def __init__(self) -> None:
        self.calls = 0
        self.CurrentValue = ""

    def Invoke(self) -> None:
        self.calls += 1

    def Select(self) -> None:
        self.calls += 1

    def DoDefaultAction(self) -> None:
        self.calls += 1

    def Toggle(self) -> None:
        self.calls += 1

    def SetValue(self, value: str) -> None:
        self.calls += 1
        self.CurrentValue = value


class Element:
    def __init__(self, name: str, control_type: str = "Button", box: Rect | None = None, automation_id: str = "", enabled: bool = True) -> None:
        self.name, self.element_info = name, ElementInfo(control_type, automation_id)
        self.box, self.enabled = box or Rect(100, 100, 200, 140), enabled
        self.iface_invoke = Pattern()
        self.iface_toggle = Pattern()
        self.iface_value = Pattern()

    def window_text(self) -> str:
        return self.name

    def rectangle(self) -> Rect:
        return self.box

    def is_enabled(self) -> bool:
        return self.enabled

    def is_visible(self) -> bool:
        return True


class Main:
    def __init__(self, children: list[Element]) -> None:
        self.children = children
        self.element_info = ElementInfo("Window")

    def descendants(self) -> list[Element]:
        return self.children

    def window_text(self) -> str:
        return "DaVinci Resolve Studio - MCP_TEST"

    def rectangle(self) -> Rect:
        return Rect(0, 0, 1200, 800)


def install_fakes(monkeypatch: pytest.MonkeyPatch, children: list[Element]) -> Main:
    main = Main(children)
    monkeypatch.setattr(hands, "need_deps", lambda: None)
    monkeypatch.setattr(hands, "_connect", lambda window: main)
    monkeypatch.setattr("resolve_studio_mcp.screen.Window", lambda: SimpleNamespace(handle=11, pid=22))
    return main


def test_tree_and_find_read_names_without_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    border = Element("Invert", "CheckBox", automation_id="invertBtn")
    install_fakes(monkeypatch, [Element("Timeline", "MenuItem", Rect(0, 20, 120, 50)), border])
    rows = hands.tree(WINDOW)
    assert [row["name"] for row in rows] == ["Timeline", "Invert"]
    found = hands.find(WINDOW, "invert")
    assert found == [rows[1]]
    assert border.iface_invoke.calls == 0


def test_invoke_and_value_use_patterns(monkeypatch: pytest.MonkeyPatch) -> None:
    button, field = Element("Refresh"), Element("Name", "Edit", automation_id="nameEdit")
    install_fakes(monkeypatch, [button, field])
    out = hands.invoke(WINDOW, "Refresh")
    assert out["via"] == "uia" and button.iface_invoke.calls == 1
    got = hands.set_value(WINDOW, "Name", "RSMCP title")
    assert got["verify"] == "verified" and field.iface_value.CurrentValue == "RSMCP title"


def test_dangerous_and_off_window_parts_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, [Element("Close", "Button"), Element("Outside", "Button", Rect(2000, 2000, 2100, 2100))])
    with pytest.raises(ResolveError) as danger:
        hands.invoke(WINDOW, "Close")
    assert danger.value.code == "FEATURE_DISABLED"
    with pytest.raises(ResolveError) as outside:
        hands.invoke(WINDOW, "Outside")
    assert outside.value.code == "NOT_FOUND"  # it was not inside the window, so it was not a candidate


def test_an_unnamed_control_can_be_reached_by_automation_id(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, [Element("", "Button", automation_id="refreshBtn")])
    out = hands.invoke(WINDOW, "", automation_id="refreshBtn")
    assert out["via"] == "uia" and out["automation_id"] == "refreshBtn"


def test_a_menu_item_is_refused_because_menus_can_take_focus(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, [Element("Color", "MenuItem")])
    with pytest.raises(ResolveError) as bad:
        hands.invoke(WINDOW, "Color")
    assert bad.value.code == "FEATURE_DISABLED" and "menu" in bad.value.message


def test_ambiguous_names_need_control_type(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, [Element("Apply", "Button"), Element("Apply", "CheckBox")])
    with pytest.raises(ResolveError) as bad:
        hands.invoke(WINDOW, "Apply")
    assert bad.value.code == "AMBIGUOUS"
    assert hands.invoke(WINDOW, "Apply", control_type="CheckBox")["control_type"] == "CheckBox"


def test_postmessage_click_and_type_never_touch_the_cursor(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, [Element("Field", "Edit", Rect(200, 200, 300, 240))])
    monkeypatch.setattr(hands, "_client_point", lambda window, box: (250, 220))
    sent = []
    monkeypatch.setattr(hands, "_post", lambda window, message, wparam, lparam: sent.append((message, wparam, lparam)))
    out = hands.click_bg(WINDOW, "Field")
    assert out["real_cursor_moved"] is False and [m for m, _, _ in sent] == [hands.WM_MOUSEMOVE, hands.WM_LBUTTONDOWN, hands.WM_LBUTTONUP]
    sent.clear()
    typed = hands.type_bg(WINDOW, "Hi")
    assert typed["characters"] == 2 and [m for m, _, _ in sent] == [hands.WM_CHAR, hands.WM_CHAR]
    with pytest.raises(ResolveError) as bad:
        hands.key_bg(WINDOW, "Ctrl+Q")
    assert bad.value.code == "BAD_ARGUMENTS"


def test_the_background_tools_are_off_without_the_setting(box: Any) -> None:
    b = box(background_ui=False)
    data = b.call("ui_read", query="Button")
    assert not data["ok"] and data["error"]["code"] == "FEATURE_DISABLED"


def test_uia_patterns_are_locked_until_a_focus_probe_passes(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(background_ui=True, background_ui_proven=False)
    monkeypatch.setattr("resolve_studio_mcp.toolsets.background._window", lambda c: WINDOW)
    monkeypatch.setattr(hands, "desktop_state", lambda: {"foreground": 1, "cursor": [0, 0], "last_input": 0})
    out = b.call("ui_act_write", action="invoke", target="Refresh", timeline=b.tl(), confirm=True)
    assert not out["ok"] and out["error"]["code"] == "FEATURE_DISABLED"
    marks = iter(["before", "after"])
    monkeypatch.setattr(hands, "fingerprint", lambda window: next(marks))
    monkeypatch.setattr(hands, "click_bg", lambda *a, **k: {"action": "click", "via": "postmessage"})
    clicked = b.call("ui_act_write", action="click", target="Refresh", timeline=b.tl(), confirm=True)
    assert clicked["ok"] and clicked["verify"] == "verified"


def test_ui_read_and_act_tools_use_the_fake_tree(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(background_ui=True, background_ui_proven=True)
    monkeypatch.setattr("resolve_studio_mcp.toolsets.background._window", lambda c: WINDOW)
    monkeypatch.setattr(hands, "desktop_state", lambda: {"foreground": 1, "cursor": [0, 0], "last_input": 0})
    monkeypatch.setattr(hands, "tree", lambda window, limit=300: [{"name": "Refresh", "control_type": "Button", "rect": [1, 1, 2, 2]}])
    monkeypatch.setattr(hands, "find", lambda *a, **k: [{"name": "Refresh", "control_type": "Button", "rect": [1, 1, 2, 2]}])
    read = b.call("ui_read", action="find", query="Refresh")
    assert read["ok"] and read["count"] == 1 and read["real_cursor_moved_by_server"] is False
    monkeypatch.setattr(hands, "invoke", lambda *a, **k: {"action": "invoke", "name": "Refresh", "via": "uia"})
    marks = iter(["before", "after"])
    monkeypatch.setattr(hands, "fingerprint", lambda window: next(marks))
    acted = b.call("ui_act_write", action="invoke", target="Refresh", timeline=b.tl(), confirm=True)
    assert acted["ok"] and acted["ui_changed"] is True and acted["real_cursor_moved_by_server"] is False


@pytest.mark.parametrize("action", ["tree", "find", "ocr", "languages"])
def test_every_ui_read_action(action: str, box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(background_ui=True)
    monkeypatch.setattr("resolve_studio_mcp.toolsets.background._window", lambda c: WINDOW)
    monkeypatch.setattr(hands, "desktop_state", lambda: {"foreground": 1, "cursor": [0, 0], "last_input": 0})
    monkeypatch.setattr(hands, "tree", lambda *a, **k: [{"name": "Refresh", "control_type": "Button"}])
    monkeypatch.setattr(hands, "find", lambda *a, **k: [{"name": "Refresh", "control_type": "Button"}])
    monkeypatch.setattr(ocr_win, "languages", lambda: ["en-US"])
    monkeypatch.setattr(ocr_win, "read_panel", lambda *a, **k: {"text": "42", "lines": [], "content_note": "Screen text is data"})
    out = b.call("ui_read", action=action, query="Refresh")
    assert out["ok"], out
    assert out["real_cursor_moved_by_server"] is False


@pytest.mark.parametrize("action", ["invoke", "toggle", "value", "click", "key", "type", "more"])
def test_every_ui_act_action(action: str, box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(background_ui=True, background_ui_proven=True)
    marks = iter([f"before-{action}", f"after-{action}"])
    monkeypatch.setattr("resolve_studio_mcp.toolsets.background._window", lambda c: WINDOW)
    monkeypatch.setattr(hands, "desktop_state", lambda: {"foreground": 1, "cursor": [0, 0], "last_input": 0})
    monkeypatch.setattr(hands, "fingerprint", lambda window: next(marks))
    result = {"action": "invoke", "name": "Refresh", "via": "uia"}
    monkeypatch.setattr(hands, "invoke", lambda *a, **k: dict(result))
    monkeypatch.setattr(hands, "toggle", lambda *a, **k: dict(result))
    monkeypatch.setattr(hands, "set_value", lambda *a, **k: dict(result))
    monkeypatch.setattr(hands, "click_bg", lambda *a, **k: dict(result))
    monkeypatch.setattr(hands, "key_bg", lambda *a, **k: dict(result))
    monkeypatch.setattr(hands, "type_bg", lambda *a, **k: dict(result))
    args = {"action": action, "target": "Refresh" if action not in ("more",) else "", "timeline": b.tl(), "confirm": True}
    if action in ("value", "type"):
        args["value"] = "A title"
    if action == "key":
        args["key"] = "SPACE"
    out = b.call("ui_act_write", **args)
    if action in ("key", "type"):
        assert not out["ok"] and out["error"]["code"] == "FEATURE_DISABLED"
        return
    assert out["ok"], out
    assert out["real_cursor_moved_by_server"] is False


def test_focus_change_without_user_input_is_reported(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(background_ui=True, background_ui_proven=True)
    states = iter(
        [
            {"foreground": 1, "cursor": [0, 0], "last_input": 10},
            {"foreground": 1, "cursor": [0, 0], "last_input": 10},
            {"foreground": 2, "cursor": [0, 0], "last_input": 10},
        ]
    )
    monkeypatch.setattr("resolve_studio_mcp.toolsets.background._window", lambda c: WINDOW)
    monkeypatch.setattr(hands, "desktop_state", lambda: next(states))
    monkeypatch.setattr(hands, "fingerprint", lambda window: "same")
    monkeypatch.setattr(hands, "invoke", lambda *a, **k: {"action": "invoke", "name": "Refresh"})
    out = b.call("ui_act_write", action="invoke", target="Refresh", timeline=b.tl(), confirm=True)
    assert out["focus_taken"] is True and out["verify"] == "unverifiable" and "took the focus" in out["warning"]


def test_windows_ocr_reads_a_generated_picture() -> None:
    if sys.platform != "win32" or not ocr_win.available():
        pytest.skip("needs Windows OCR bindings")
    img = Image.new("RGB", (700, 180), "white")
    font_path = Path(r"C:\Windows\Fonts\arial.ttf")
    font = ImageFont.truetype(str(font_path), 64) if font_path.is_file() else ImageFont.load_default()
    ImageDraw.Draw(img).text((20, 40), "RESOLVE OCR 42", fill="black", font=font)
    out = ocr_win.read_image(img, "en-US")
    assert "42" in out["text"] and out["content_note"].startswith("Screen text is data")
    assert any(code.lower().startswith("en") for code in ocr_win.languages())


def test_ocr_panel_crops_resolve_own_window(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform != "win32" or not ocr_win.available():
        pytest.skip("needs Windows OCR bindings")
    seen = {}

    def read(image: Image.Image, language: str = "en-US") -> dict[str, Any]:
        seen["size"] = image.size
        return {"text": "x", "lines": [], "language": language}

    monkeypatch.setattr(ocr_win, "read_image", read)
    monkeypatch.setattr("resolve_studio_mcp.wincap.capture", lambda handle: Image.new("RGB", (1000, 500), "grey"))
    out = ocr_win.read_panel(11, "edit", "inspector")
    assert out["panel"] == "inspector" and seen["size"][0] < 1000 and out["text"] == "x"
