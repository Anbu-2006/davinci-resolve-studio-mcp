"""The AI app on the other side: eye test, facts about the app, approval window, start of the desktop extension."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from resolve_studio_mcp import approval, bootstrap, selftest, server

ROOT = Path(__file__).resolve().parents[1]


def test_the_eye_test_gives_one_picture_and_its_text(box: Any) -> None:
    b = box()
    for size, edge in selftest.SIZES.items():
        out = b.raw("vision_selftest", size=size)
        pictures = [c for c in out.content if c.type == "image"]
        assert len(pictures) == 1 and out.structuredContent is None and not [c for c in out.content if c.type == "resource_link"]
        img = Image.open(io.BytesIO(base64.b64decode(pictures[0].data)))
        assert img.width == edge <= 2576 and pictures[0].mimeType == "image/png"
        res = json.loads(next(c.text for c in out.content if c.type == "text"))["result"]
        assert Path(res["file"]).is_file() and "confirm_selftest" in res["next"]
        assert not [k for k in b.rt.selftest.open if k in json.dumps(res)]  # the code is only in the picture


def test_the_result_is_kept_per_app(box: Any) -> None:
    b = box()
    b.raw("vision_selftest", size="s")
    code = next(iter(b.rt.selftest.open))
    good = b.call("confirm_selftest", code=code.lower())
    assert good["correct"] and good["largest"] == "s" and good["largest_pixels"] == 800 and "size='m'" in good["next"]
    assert b.code("confirm_selftest", code=code) == "NOT_FOUND"  # a code counts once
    assert b.code("confirm_selftest", code="AAAAAA") == "NOT_FOUND"  # a guess is no result
    b.raw("vision_selftest", size="l")
    assert b.call("confirm_selftest", code="", size="l")["largest"] == "s"
    assert b.rt.selftest.edge("unknown") == 800 and b.rt.selftest.edge("another app") == selftest.UNSURE
    assert b.call("client_diag")["eye_test"]["tried"] == {"s": True, "l": False}


def test_facts_about_the_app(box: Any) -> None:
    from mcp import types
    from mcp.shared.memory import create_connected_server_and_client_session as connect

    b = box()

    async def ask(ctx: Any, params: Any) -> Any:
        return types.ElicitResult(action="decline")

    async def go(**kw: Any) -> dict[str, Any]:
        async with connect(b.server._mcp_server, client_info=types.Implementation(name="some app", version="9"), **kw) as s:
            return dict(json.loads((await s.call_tool("client_diag", {})).content[0].text)["result"])

    able = asyncio.run(go(elicitation_callback=ask))
    assert able["key"] == "some app 9" and able["protocol"] and able["elicitation"] is True and able["approval"] == "in the app"
    plain = asyncio.run(go())
    assert plain["elicitation"] is False and "window" in plain["approval"]


def test_the_waiting_test_is_off(box: Any) -> None:
    assert "slow_echo" not in box(enable_diag=False).server.specs
    b = box()
    assert b.call("slow_echo", seconds=1)["waited"] >= 1 and b.code("slow_echo", seconds=500) == "BAD_ARGUMENTS"


def test_background_wait_uses_the_job_queue(box: Any) -> None:
    b = box()
    b.rt.jobq.start_worker = False
    started = b.call("slow_echo", seconds=60, background=True)
    assert started["asked_for"] == 60 and started["job"]["state"] == "queued", started
    job = started["job"]["id"]
    polled = b.call("jobs", action="wait", job=job, seconds=0)
    assert polled["job"]["id"] == job and polled["job"]["recipe"] == "slow_echo"


def test_status_begins_with_the_five_rules(box: Any) -> None:
    out = b = box().raw("status").content[0].text
    first = json.loads(out)["result"]
    assert next(iter(first)) == "rules" and len(first["rules"]) == 5 and b
    for word in ("capabilities", "Fusion", "handles", "Look", "One writer"):
        assert any(word in r for r in first["rules"]), word
    assert len(server.INSTRUCTIONS) < 4096


# ------------------------------------------------------------------------------------ the window
def test_a_window_that_cannot_open_is_no_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "executable", "no-such-program")
    assert approval.ask("t", "x", 1)[0] == "cannot"


@pytest.mark.parametrize(
    ("printed", "answer"),
    [('{"answer": "yes", "why": "w"}', "yes"), ('{"answer": "no"}', "no"), ('{"answer": "maybe"}', "cannot"), ("nonsense", "cannot"), ("", "cannot")],
)
def test_only_a_clear_answer_counts(monkeypatch: pytest.MonkeyPatch, printed: str, answer: str) -> None:
    class Done:
        stdout = printed

    monkeypatch.setattr(approval.subprocess, "run", lambda *a, **k: Done())
    assert approval.ask("t", "x")[0] == answer


def test_two_questions_at_once_are_refused(box: Any) -> None:
    b = box()
    b.rt.asking = True
    assert asyncio.run(b.server.ask_in_window("x"))[0] == "no"


# ------------------------------------------------------------------------------------ the desktop extension
def test_the_extension_starts_with_the_launcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "plugins" / "resolve-studio"))
    import build_mcpb
    import launch

    files = build_mcpb.contents()
    m = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert m["server"]["entry_point"] in files and m["server"]["mcp_config"]["args"][-1].endswith("launch.py")
    names = {"allowed_projects", "output_folder", "load_all_toolsets", "enable_ui_look", "enable_ui_actions", "own_youtube_channel_ids"}
    cfg = m["user_config"]
    assert names <= set(cfg) and cfg["allowed_projects"]["default"] == "MCP_TEST" and cfg["load_all_toolsets"]["default"] is True
    assert not any(cfg[k]["default"] for k in ("enable_ui_look", "enable_ui_actions", "enable_network", "enable_script", "enable_diag_tools"))
    assert all(cfg[k].get("sensitive") for k in cfg if k.endswith("_key"))
    # a new build of the same version is installed again
    for name in ("src/a.py", "launch.py"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("1", encoding="utf-8")
    first = launch.wanted(str(tmp_path))
    (tmp_path / "src" / "a.py").write_text("2", encoding="utf-8")
    assert launch.wanted(str(tmp_path)) != first and launch.wanted("git+https://x") == server.__version__


def test_every_tool_at_the_start(monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.config import TOOLSETS, Config

    monkeypatch.setenv("RESOLVE_STUDIO_MCP_LOAD_ALL", "true")
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_YOUTUBE_CHANNELS", "UC1, UC2")
    c = Config.from_env()
    assert c.toolsets == TOOLSETS and c.youtube_channels == ["UC1", "UC2"] and not c.enable_ui_look
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK", "true")
    assert Config.from_env().enable_ui_look and not Config.from_env().enable_ui


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
def test_a_second_python_is_found(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import winreg

    (tmp_path / "python.exe").write_text("x")

    class Key:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

    monkeypatch.setattr(winreg, "OpenKey", lambda hive, path: Key())
    monkeypatch.setattr(winreg, "QueryValue", lambda key, name: str(tmp_path))
    assert bootstrap.other_python("C:/elsewhere") == str(tmp_path.resolve()) and bootstrap.other_python(str(tmp_path)) is None


def test_never_installed_twice_in_the_claude_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from resolve_studio_mcp import setup_cli

    config = tmp_path / "claude_desktop_config.json"
    config.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(setup_cli, "claude_desktop_candidates", lambda: [config])
    assert (
        setup_cli.install_claude_desktop(["x"], {}, ask=lambda q: "y")
        and "resolve-studio" in json.loads(config.read_text(encoding="utf-8"))["mcpServers"]
    )
    (tmp_path / "Claude Extensions" / "local.mcpb.someone.resolve-studio-mcp").mkdir(parents=True)
    before = config.read_text(encoding="utf-8")
    assert not setup_cli.install_claude_desktop(["y"], {}, ask=lambda q: "y") and "only one way" in capsys.readouterr().out
    assert config.read_text(encoding="utf-8") == before


def test_looking_is_allowed_without_clicking(box: Any) -> None:
    specs = box(enable_ui=False).server.specs
    assert "ui_look" in specs and not {"menu", "keyboard_command", "ui_locate", "ui_screen"} & set(specs)


def test_the_setup_passes_the_folder_and_the_waiting_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from resolve_studio_mcp import setup_cli

    config, out = tmp_path / "claude_desktop_config.json", tmp_path / "pictures"
    config.write_text('{"mcpServers": {"other": {"command": "x"}}}', encoding="utf-8")
    monkeypatch.setattr(setup_cli, "claude_desktop_candidates", lambda: [config])
    args = ["--no-probe", "--no-index", "--projects", "MCP_TEST", "--toolsets", "all", "--output-dir", str(out), "--diag", "--install-claude-desktop"]
    assert setup_cli.main(args, ask=lambda q: "y") == 0
    data = json.loads(config.read_text(encoding="utf-8"))["mcpServers"]
    env = data["resolve-studio"]["env"]
    assert (
        env["RESOLVE_STUDIO_MCP_OUTPUT_DIR"] == str(out)
        and env["RESOLVE_STUDIO_MCP_ENABLE_DIAG"] == "1"
        and env["RESOLVE_STUDIO_MCP_TOOLSETS"] == "all"
    )
    assert out.is_dir() and data["other"] == {"command": "x"} and list(tmp_path.glob("*.backup-*"))


def test_payload_probe_answers_in_every_shape(box: Any) -> None:
    """0.3 chat probes: long text, several pictures in one answer, a resource link, an embedded resource. Off without the setting."""
    b = box()
    text = b.envelope("diag_payload", kind="text", size=80_000)
    assert len(text["result"]["text"]) + 40 == 80_000 and text["result"]["end_marker"].startswith("END-")
    raw = b.raw("diag_payload", kind="images", size=4)
    assert [c.type for c in raw.content].count("image") == 4
    assert any(c.type == "resource_link" for c in b.raw("diag_payload", kind="resource_link").content)
    embedded = [c for c in b.raw("diag_payload", kind="embedded_resource").content if c.type == "resource"]
    assert len(embedded) == 1 and "Embedded test resource" in embedded[0].resource.text
    off = box(enable_diag=False)
    assert "diag_payload" not in off.server.specs or off.code("diag_payload", kind="text") in ("FEATURE_DISABLED", "UNKNOWN_TOOL")


def test_one_picture_per_result_and_no_structured_content_beside_it(box: Any, monkeypatch: Any) -> None:
    """R35: a tool that made several pictures sends only the first, and never structuredContent next to a picture."""
    from resolve_studio_mcp.toolsets import client

    b = box()
    raw = b.raw("vision_selftest", size="s")
    assert [c.type for c in raw.content].count("image") == 1 and raw.structuredContent is None
    real = client.selftest.draw
    monkeypatch.setattr(client.selftest, "draw", lambda secret, edge: real(secret, 200))
    assert [c.type for c in b.raw("diag_payload", kind="images", size=2).content].count("image") == 2  # the probe is the exception


def test_no_call_can_wait_longer_than_45_seconds() -> None:
    """R35: anything longer than 45 s is a job the AI polls; no tool's wait parameter allows more."""
    from resolve_studio_mcp import toolcheck

    for t in toolcheck.tools():
        w = (t.inputSchema.get("properties") or {}).get("wait_seconds")
        if w is not None:
            assert w.get("maximum", 0) <= 45, t.name
