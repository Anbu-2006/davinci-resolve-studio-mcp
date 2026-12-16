"""The MCP side: tool list, schemas, resources, prompts, progress, cancelling, clean stdout, HTTP rules, setup, knowledge, coverage."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect
from PIL import Image

from resolve_studio_mcp import bootstrap, coverage, errors, knowledge, registry, server, setup_cli
from resolve_studio_mcp.config import DEFAULT_TOOLSETS, TOOLSETS, Config
from resolve_studio_mcp.toolsets.vision import LIMIT, shrink, timecode_frames

ROOT = Path(__file__).parents[1]


def tools_of(b: Any) -> list[Any]:
    return asyncio.run(b.server.list_tools())


# ------------------------------------------------------------------------------------ tool list and schemas
def test_default_list_is_short_and_toolsets_work(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    b = box(toolsets=DEFAULT_TOOLSETS, enable_script=False, enable_ui=False).yes()
    names = {t.name for t in tools_of(b)}
    assert len(names) < 50 and "export_current_frame" not in names and {"status", "guide", "project_manager", "render_timeline"} <= names
    assert b.code("export_current_frame") == "UNKNOWN_TOOL" and "vision" in b.call("export_current_frame")["error"]["fix"]
    assert {t.name for t in tools_of(box(toolsets=("core",)))} < names
    full = {t.name for t in tools_of(box(toolsets=TOOLSETS, allow_launch=True, enable_network=True, background_ui=True, background_ui_proven=True))}
    assert full == set(specs)


def test_readonly_hides_write_tools_except_mixed_jobs_tool(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    names = {t.name for t in tools_of(box(readonly=True))}
    assert "jobs" in names  # job inspection and wait remain available in read-only mode
    assert specs["jobs"].available_when_readonly
    assert {n for n in names if specs[n].write} == {"jobs"}


def test_tools_without_methods_in_this_resolve_are_hidden(specs: dict[str, registry.ToolSpec], tmp_path: Path) -> None:
    cfg = Config(toolsets=TOOLSETS)
    names = {s.name for s in registry.selected(cfg, lambda cls, m: not cls.startswith("Photo") and not (cls == "Project" and "Photo" in m))}
    assert "photo_sheet" not in names and "set_photo" not in names and "get_timeline" in names


def test_schemas_suit_every_ai_app(box: Any) -> None:
    for t in tools_of(box()):
        assert re.fullmatch(r"[a-z][a-z0-9_]{2,39}", t.name), t.name
        assert 60 < len(t.description) <= 1000, (t.name, len(t.description))
        schema = t.inputSchema
        text = json.dumps(schema)
        assert schema["type"] == "object" and schema["additionalProperties"] is False, t.name
        assert "anyOf" not in text and "oneOf" not in text and "$ref" not in text and '"null"' not in text, t.name
        assert len(text) < 5000, (t.name, len(text))
        for p, s in schema["properties"].items():
            assert "type" in s or "enum" in s or p in ("object",), (t.name, p, s)
            if s.get("type") == "array":
                assert "items" in s, (t.name, p)
        assert set(schema.get("required", [])) <= set(schema["properties"]), t.name


def test_annotations_are_honest(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    for t in tools_of(box()):
        a, s = t.annotations, specs[t.name]
        catch_all = t.name in server.CATCH_ALL  # 2.2: tools that run any call/script/file/screen action are destructive and open-world
        assert a.destructiveHint == (s.destructive or catch_all), t.name
        assert a.openWorldHint == (catch_all or s.gate == "enable_network"), t.name
        assert a.readOnlyHint == (not s.write and t.name not in server.VIEW_TOOLS), t.name
        assert not s.destructive or "confirm_token" in t.inputSchema["properties"], f"{t.name} needs a token"


def test_bad_arguments_are_explained(box: Any) -> None:
    b = box()
    assert b.code("open_page", page="kitchen") == "BAD_ARGUMENTS"
    assert b.code("open_page") == "BAD_ARGUMENTS"
    assert b.code("get_page", nonsense=1) == "BAD_ARGUMENTS"  # misspelled arguments are not ignored
    assert b.code("no_such_tool") == "UNKNOWN_TOOL"


def test_errors_inside_a_tool_do_not_stop_the_server(box: Any) -> None:
    b = box()
    b.rt.handles.get = lambda *a: 1 / 0
    assert b.code("get_item", item="ti:x") == "INTERNAL"
    assert b.call("get_page")["ok"]


def test_long_answers_are_cut(box: Any) -> None:
    b = box()
    b.app.project.settings = {f"k{i}": "x" * 1000 for i in range(200)}
    assert b.call("get_project_settings")["cut_off"]


# ------------------------------------------------------------------------------------ pictures
def test_current_frame_comes_back_as_a_small_picture(box: Any) -> None:
    data = box().call("export_current_frame", max_size=800)
    img = data["_images"][0]
    assert img.mimeType == "image/jpeg" and len(img.data) < LIMIT * 1.4 and data["width"] == 800 and data["timecode"]


def test_current_frame_second_way(box: Any) -> None:
    b = box()
    b.app.broken["Project.ExportCurrentFrameAsStill"] = "lie"
    b.server.rt.config.call_timeout = 20
    assert b.call("export_current_frame")["_images"]


def test_noisy_picture_is_still_small(tmp_path: Path) -> None:
    f = tmp_path / "n.png"
    Image.frombytes("RGB", (2048, 2048), os.urandom(2048 * 2048 * 3)).save(f)
    assert len(shrink(f, 1280)[0]) < 1_500_000


def test_timecodes() -> None:
    assert timecode_frames("01:00:00:00", 24) == 86400
    assert timecode_frames("00:01:00;02", 29.97) == 1800  # drop frame skips :00 and :01
    assert timecode_frames("00:10:00;00", 29.97) == 17982
    with pytest.raises(errors.ResolveError):
        timecode_frames("nope", 24)


# ------------------------------------------------------------------------------------ resources and prompts
def test_resources(box: Any) -> None:
    b = box()
    uris = {u for u in (str(r.uri) for r in asyncio.run(b.server.list_resources())) if u.startswith("resolve://")}
    assert uris == {
        "resolve://status",
        "resolve://project/current",
        "resolve://timeline/current",
        "resolve://mediapool/tree",
        "resolve://render/queue",
        "resolve://docs/api",
    }
    for uri in uris - {"resolve://docs/api"}:
        data = json.loads(list(asyncio.run(b.server.read_resource(uri)))[0].content)
        assert "error" not in data, (uri, data)
    b.app.project = None
    data = json.loads(list(asyncio.run(b.server.read_resource("resolve://timeline/current")))[0].content)
    assert data["error"]["code"] == "NO_PROJECT"


def test_prompts_only_name_real_tools(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    b = box()
    listed = asyncio.run(b.server.list_prompts())
    assert {p.name for p in listed} == {
        "rough_cut_from_folder",
        "add_subtitles",
        "color_match_shots",
        "export_for_instagram_reel",
        "render_youtube_1080p",
        "make_motion_title",
        "review_my_animation",
        "build_vertical_short",
    }
    for p in listed:
        args = {a.name: "x" for a in p.arguments or [] if a.required}
        text = asyncio.run(b.server.get_prompt(p.name, args)).messages[0].content.text
        for word in set(re.findall(r"\b([a-z]+_[a-z_]+)\b", text)):
            if word in specs:
                continue
            params = {n for s in specs.values() for n in registry.signature_without_ctx(s.fn)[0].parameters}
            assert word in params or word in ("create_bin", "still_to_do", "job_id", "smart_reframe"), (p.name, word)


# ------------------------------------------------------------------------------------ a real client session
def test_client_session_progress_and_picture(box: Any) -> None:
    b = box().yes()
    b.app.render_steps = 4

    async def go() -> list[float]:
        seen: list[float] = []

        async def on_progress(value: float, total: float | None, message: str | None) -> None:
            seen.append(value)

        async with connect(b.server._mcp_server) as client:
            info = await client.initialize()
            assert info.serverInfo.name == "resolve-studio" and info.serverInfo.version == server.__version__
            args = {"file_name": "p", "wait_seconds": 10, "timeline": b.tl()}
            token = json.loads((await client.call_tool("render_timeline", args)).content[0].text)["confirm_token"]
            res = await client.call_tool("render_timeline", {**args, "dry_run": False, "confirm_token": token}, progress_callback=on_progress)
            assert json.loads(res.content[0].text)["result"]["finished"]
            pic = await client.call_tool("export_current_frame", {})
            assert [c.type for c in pic.content] == ["image", "text", "resource_link"]
            bad = await client.call_tool("get_item", {"item": "nothing"})
            assert bad.isError and json.loads(bad.content[0].text)["error"]["fix"]
        return seen

    seen = asyncio.run(go())
    assert len(seen) >= 2 and seen == sorted(seen) and seen[-1] == 100


def env_for(tmp: Path) -> dict[str, str]:
    """A server process that cannot find a Resolve, with its own folders."""
    return {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "PYTHONUTF8": "1",
        "RESOLVE_STUDIO_MCP_DATA_DIR": str(tmp / "data"),
        "RESOLVE_STUDIO_MCP_OUTPUT_DIR": str(tmp / "out"),
        "RESOLVE_SCRIPT_LIB": str(tmp / "none.dll"),
        "RESOLVE_SCRIPT_API": str(tmp),
        "RESOLVE_STUDIO_MCP_TOOLSETS": "all",
    }


def test_stdout_carries_only_mcp_messages(tmp_path: Path) -> None:
    code = (
        "import os,sys,subprocess\nfrom resolve_studio_mcp import server\nfrom resolve_studio_mcp.toolsets import core\n"
        "old=server.ResolveServer.execute\n"
        "async def noisy(self,spec,kw):\n    print('noise'); os.write(1,b'raw noise\\n'); subprocess.run([sys.executable,'-c','print(1)'])\n    return await old(self,spec,kw)\n"
        "server.ResolveServer.execute=noisy\nserver.main([])\n"
    )
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_for(tmp_path))
    msgs = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "guide", "arguments": {"topic": "edit"}}},
    ]
    assert p.stdin and p.stdout
    for m in msgs:
        p.stdin.write(json.dumps(m).encode() + b"\n")
    p.stdin.flush()
    got: dict[int, Any] = {}
    end = time.monotonic() + 60
    while len(got) < 3 and time.monotonic() < end:
        line = p.stdout.readline()
        data = json.loads(line)  # fails on any noise
        if "id" in data:
            got[data["id"]] = data
    p.stdin.close()
    p.wait(timeout=15)
    assert set(got) == {1, 2, 3} and json.loads(got[3]["result"]["content"][0]["text"])["ok"]
    assert b"noise" in p.stderr.read()  # type: ignore[union-attr]
    assert list((tmp_path / "data" / "logs").glob("server-*.log"))


def test_cancelled_call_does_not_stop_the_server(box: Any) -> None:
    b = box(call_timeout=10)
    b.app.broken["Resolve.GetCurrentPage"] = lambda: time.sleep(0.8) or "edit"

    async def go() -> None:
        async with connect(b.server._mcp_server) as client:
            await client.initialize()
            task = asyncio.create_task(client.call_tool("get_page", {}))
            await asyncio.sleep(0.2)
            from mcp.types import CancelledNotification, CancelledNotificationParams, ClientNotification

            await client.send_notification(
                ClientNotification(
                    CancelledNotification(method="notifications/cancelled", params=CancelledNotificationParams(requestId=client._request_id - 1))
                )
            )
            with pytest.raises(Exception):  # noqa: B017
                await asyncio.wait_for(task, 5)
            await asyncio.sleep(1)
            res = await client.call_tool("guide", {})
            assert json.loads(res.content[0].text)["ok"]

    asyncio.run(go())


def test_http_is_only_for_this_computer() -> None:
    assert server.parse_http("127.0.0.1:8765") == ("127.0.0.1", 8765)
    for bad in ("0.0.0.0:8765", "192.168.1.5:80", "127.0.0.1", "127.0.0.1:99999"):
        with pytest.raises(argparse.ArgumentTypeError):
            server.parse_http(bad)


def test_http_answers_and_refuses_strangers(tmp_path: Path) -> None:
    import socket
    import urllib.error
    import urllib.request

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen(
        [sys.executable, "-m", "resolve_studio_mcp.server", "--http", f"127.0.0.1:{port}"],
        env=env_for(tmp_path),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
        }
    ).encode()

    def post(**headers: str) -> int:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp", body, {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **headers}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            return exc.code

    try:
        for _ in range(60):
            try:
                status = post()
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.5)
        assert status == 200
        assert post(Origin="https://evil.example") == 403
        assert post(Host="evil.example") == 421
    finally:
        p.kill()
        assert p.communicate()[0] == b""


# ------------------------------------------------------------------------------------ start-up
def test_python_check() -> None:
    assert bootstrap.python_problem((3, 12), 64) is None and bootstrap.python_problem((3, 10), 64) is None
    assert "3.13" in (bootstrap.python_problem((3, 13), 64) or "") and "32-bit" in (bootstrap.python_problem((3, 12), 32) or "")


def test_environment_is_filled_in_but_not_overwritten(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RESOLVE_SCRIPT_API", raising=False)
    monkeypatch.setenv("RESOLVE_SCRIPT_LIB", "X")
    monkeypatch.setattr(sys, "path", list(sys.path))
    got = bootstrap.setup_environment()
    assert got["RESOLVE_SCRIPT_API"].endswith("Scripting") and got["RESOLVE_SCRIPT_LIB"] == "X" and got["modules"] in sys.path
    monkeypatch.delenv("RESOLVE_SCRIPT_API")


def test_closed_resolve_is_not_loaded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from resolve_studio_mcp import connection

    monkeypatch.setattr(connection, "resolve_process_running", lambda: False)
    monkeypatch.setattr(connection, "load_fusionscript", lambda lib: pytest.fail("the library was loaded"))
    conn = connection.Connection(Config(data_dir=tmp_path))
    with pytest.raises(errors.ResolveError) as exc:
        conn.call(lambda app: None)
    assert exc.value.code == "RESOLVE_NOT_RUNNING"
    assert setup_cli.verdict([], {"ok": False, "error": exc.value.to_dict()})["code"] == "RESOLVE_NOT_RUNNING"
    conn.shutdown()


# ------------------------------------------------------------------------------------ setup
COMMAND, ENV = [r"C:\Tools\resolve-studio-mcp.exe"], {"RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST,My Film", "RESOLVE_STUDIO_MCP_TOOLSETS": "all"}


def test_desktop_install_keeps_other_servers_and_makes_a_backup(tmp_path: Path, capsys: Any) -> None:
    cfg = tmp_path / "claude_desktop_config.json"
    original = "\ufeff" + json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"})
    cfg.write_text(original, encoding="utf-8")
    assert not setup_cli.install_claude_desktop(COMMAND, ENV, cfg, ask=lambda q: "n")
    assert cfg.read_text(encoding="utf-8") == original and list(tmp_path.iterdir()) == [cfg]
    assert setup_cli.install_claude_desktop(COMMAND, ENV, cfg, ask=lambda q: "y")
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert (
        data["theme"] == "dark" and data["mcpServers"]["other"] == {"command": "x"} and data["mcpServers"]["resolve-studio"]["command"] == COMMAND[0]
    )
    assert [f.read_text(encoding="utf-8") for f in tmp_path.glob("*.backup-*")] == [original]
    assert setup_cli.install_claude_desktop(COMMAND, ENV, cfg, ask=lambda q: "y") and len(list(tmp_path.glob("*.backup-*"))) == 2


def test_desktop_install_refuses_broken_files(tmp_path: Path) -> None:
    cfg = tmp_path / "c.json"
    for text in ("{broken", "[1]", '{"mcpServers": []}'):
        cfg.write_text(text)
        with pytest.raises(SystemExit):
            setup_cli.install_claude_desktop(COMMAND, ENV, cfg, ask=lambda q: "y")
        assert cfg.read_text() == text


def test_desktop_install_makes_a_new_file(tmp_path: Path) -> None:
    cfg = tmp_path / "Claude" / "c.json"
    assert setup_cli.install_claude_desktop(COMMAND, ENV, cfg, ask=lambda q: "yes") and json.loads(cfg.read_text())["mcpServers"]


def test_claude_code_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake(program: str, args: list[str]) -> Any:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(setup_cli, "run_claude", fake)
    settings = tmp_path / ".claude.json"
    settings.write_text("{}")
    assert not setup_cli.install_claude_code(COMMAND, ENV, lambda q: "", "claude", settings)
    assert [c[1] for c in calls] == ["get"]
    assert setup_cli.install_claude_code(COMMAND, ENV, lambda q: "y", "claude", settings)
    assert [c[1] for c in calls[1:]] == ["get", "remove", "add"] and len(list(tmp_path.glob("*.backup-*"))) == 1
    add = calls[-1]
    assert add[2] == "resolve-studio" and add[add.index("--") + 1 :] == COMMAND and "RESOLVE_STUDIO_MCP_PROJECTS=MCP_TEST,My Film" in add


def test_no_answer_means_no(tmp_path: Path) -> None:
    def closed(q: str) -> str:
        raise EOFError

    assert not setup_cli.install_claude_desktop(COMMAND, ENV, tmp_path / "c.json", ask=closed) and not (tmp_path / "c.json").exists()


def test_settings_for_every_app_are_valid() -> None:
    c = setup_cli.client_settings(COMMAND, ENV)
    assert set(c) == {"Claude desktop app", "Claude Code", "Cursor (Grok Build)", "VS Code", "Codex", "Gemini CLI"}
    for name in ("Claude desktop app", "Cursor (Grok Build)", "VS Code", "Gemini CLI"):
        assert json.loads(c[name]["text"])["mcpServers"]["resolve-studio"]["command"] == COMMAND[0]
    if sys.version_info >= (3, 11):
        import tomllib

        assert tomllib.loads(c["Codex"]["text"])["mcp_servers"]["resolve-studio"]["env"] == ENV
    assert "'--'" in c["Claude Code"]["text"]


def test_setup_prints_a_clear_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_APP_DIR", str(tmp_path / "nope"))
    assert setup_cli.main(["--no-index", "--no-probe", "--projects", "MCP_TEST"]) == 3
    out = capsys.readouterr().out
    assert "RESULT: NOT READY" in out and "Fix:" in out and "MCP_TEST" in out
    with pytest.raises(SystemExit):
        setup_cli.main(["--toolsets", "core,kitchen", "--no-probe", "--no-index"])


# ------------------------------------------------------------------------------------ knowledge, coverage, documents
def test_guide_explains_everything(index: Any, specs: dict[str, registry.ToolSpec]) -> None:
    assert {"media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo", "ai", "interchange"} <= set(knowledge.pages())
    for name in (*knowledge.pages(), *knowledge.recipes()):
        assert "markdown" in knowledge.lookup(index, name)
    ids = [q["id"] for q in knowledge.quirks()]
    assert len(ids) == len(set(ids))
    if index.available:
        for f in index.map["features"]:
            assert knowledge.lookup(index, f["feature"]).get("feature"), f["feature"]
        for cls, info in index.classes.items():
            for m in info["methods"]:
                assert knowledge.lookup(index, f"{cls}.{m['name']}").get("method"), m["name"]
        assert index.search("add a marker")[0]


def test_guides_only_name_real_tools_and_parameters(specs: dict[str, registry.ToolSpec]) -> None:
    texts = {
        **knowledge.pages(),
        **knowledge.recipes(),
        **knowledge.skills(),
    }
    quirk_ids = {q["id"] for q in knowledge.quirks()}
    for where, md in texts.items():
        for used, rest in re.findall(r"`(\w+)((?: \w+=[^`]*)?)`", md):
            if not re.fullmatch(r"[a-z]+(_[a-z]+)+", used) and not rest:
                continue
            if rest:
                assert used in specs, f"{where}: {used}"
                params = registry.signature_without_ctx(specs[used].fn)[0].parameters
                for key in re.findall(r"\b(\w+)=", re.sub(r"\{[^}]*\}|\[[^\]]*\]|'[^']*'", "", rest)):
                    assert key in params or key in ("session", "timeline", "dry_run", "confirm_token"), f"{where}: {used} has no {key}"
        for group in re.findall(r"quirks: ([a-z0-9, \n-]+)\.", md):
            for q in re.split(r"[,\s]+", group.strip()):
                assert q in quirk_ids, f"{where}: {q}"


def test_coverage_document_is_current(index: Any) -> None:
    if not index.available:
        pytest.skip("needs Resolve's own documentation")
    s = coverage.summary(index)
    assert s["methods"] == s["covered"] + s["not covered"] and s["covered"] >= 520
    doc = (ROOT / "docs" / "API_COVERAGE.md").read_text(encoding="utf-8")
    assert doc == coverage.markdown(index), "run: python -m resolve_studio_mcp.coverage docs/API_COVERAGE.md"


def test_readme_lists_every_error_toolset_and_setting() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for code in errors.FIXES:
        assert f"`{code}`" in readme, code
    for t in TOOLSETS:
        assert f"`{t}`" in readme, t
    source = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py"))
    for env in set(re.findall(r'(?:_env|_flag|_float)\("(\w+)"', source)):
        assert f"RESOLVE_STUDIO_MCP_{env}" in readme, env


def test_versions_agree() -> None:
    v = server.__version__
    assert json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))["version"] == v
    assert json.loads((ROOT / "plugins/resolve-studio/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"] == v
    assert f"## {v}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_extension_manifest_passes_every_setting_it_asks_for() -> None:
    m = json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))
    env = m["server"]["mcp_config"]["env"]
    used = set(re.findall(r"\$\{user_config\.(\w+)\}", json.dumps(env)))
    assert used == set(m["user_config"]) and all("default" in c for c in m["user_config"].values())
    assert m["manifest_version"] == "0.4" and m["server"]["type"] == "uv"


def test_every_extension_setting_has_the_title_and_description_the_mcpb_schema_requires() -> None:
    # `mcpb validate` (MCPB 2.1.2) rejects a user_config entry without a description; Claude Desktop may refuse the install.
    m = json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))
    missing = [k for k, c in m["user_config"].items() if not (str(c.get("title", "")).strip() and str(c.get("description", "")).strip())]
    assert missing == []


def test_no_vendor_files_or_private_data_in_the_repo() -> None:
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    for f in filter(None, files):
        assert not f.endswith((".dll", ".drp", ".pyi")) or "fixtures" in f, f
        p = ROOT / f
        if p.is_file() and p.suffix in (".py", ".md", ".json", ".toml", ".txt", ".yml") and p.name != "test_server.py":
            text = p.read_text(encoding="utf-8")
            assert not re.search(r"C:\\+Users\\+(?!<|YOU|you|name)\w+|@gmail\.com|ghp_\w+|sk-ant-", text), f


def test_live_test_script_on_the_fake(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("resolve_studio_mcp.toolsets.render.ffprobe", lambda path: None)  # the fake renders no real video
    sys.path.insert(0, str(ROOT / "scripts"))
    import integration_test

    if not shutil.which("ffmpeg"):  # with ffmpeg the script makes a real clip itself
        (tmp_path / "rsmcp_test.mov").write_text("x")
    b = box().yes()  # the final render asks the person

    async def call(tool: str, **args: Any) -> dict[str, Any]:
        out = await b.server.call_tool(tool, args)
        data = json.loads(next(c.text for c in out.content if c.type == "text"))
        return {**data, "_images": [c for c in out.content if c.type == "image"]}

    tools = asyncio.run(b.server.list_tools())
    code = asyncio.run(integration_test.run_all(call, tmp_path, True, True, tools))
    report = (tmp_path / "LIVE_TEST_REPORT.md").read_text(encoding="utf-8")
    # The stand-in renders no real media, so a sound picture of a preview render cannot exist here (it passed live on 21.2.1.7)
    stand_in_cannot = ("| sound picture | audio_view |", "| watch the preview render | watch_render |")
    bad = [line for line in report.splitlines() if ("| FAIL |" in line or "| ERROR |" in line) and not line.startswith(stand_in_cannot)]
    assert not bad, bad
    assert code == 0 or all(r["result"] in ("PASS", "N/A", "NEEDS_PERSON") or r.get("known") or r["tool"] in ("audio_view", "watch_render") for r in json.loads(
        (tmp_path / "results.json").read_text(encoding="utf-8"))["results"])  # fmt: skip
    b.app.project.name = "Client film"
    b.app.log.clear()
    assert asyncio.run(integration_test.run_all(call, tmp_path, True, True, tools)) == 2 and b.changes() == []


def test_extension_file_holds_only_our_files(tmp_path: Path) -> None:
    import zipfile

    sys.path.insert(0, str(ROOT / "scripts"))
    import build_mcpb

    made = build_mcpb.build(tmp_path / "x.mcpb")
    assert build_mcpb.verify(made) == []
    names = zipfile.ZipFile(made).namelist()
    assert {"manifest.json", "icon.png", "pyproject.toml", "src/resolve_studio_mcp/server.py", "src/resolve_studio_mcp/data/quirks.json"} <= set(
        names
    )
    assert not [n for n in names if n.endswith((".pyc", ".pyi", ".dll"))]


def test_extension_builder_cli_writes_only_to_new_custom_path(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_mcpb

    output = tmp_path / "candidate" / "resolve-studio-mcp-0.5.0.mcpb"
    assert build_mcpb.main(["--out", str(output)]) == 0
    before = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        build_mcpb.main(["--out", str(output)])
    assert exc.value.code == 2
    assert output.read_bytes() == before


@pytest.mark.parametrize("system", ["Windows", "Linux"])
def test_resolve_stays_open_when_the_server_closes(system: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows ends all programs a server started when the AI app closes it; so Explorer has to start Resolve."""
    from resolve_studio_mcp import connection
    from resolve_studio_mcp.errors import ResolveError

    exe = tmp_path / ("Resolve.exe" if system == "Windows" else "bin/resolve")
    exe.parent.mkdir(exist_ok=True)
    exe.write_text("x")
    started: list[tuple[list[str], dict[str, Any]]] = []
    running = [False]
    monkeypatch.setattr(connection.platform, "system", lambda: system)
    monkeypatch.setattr(connection, "default_paths", lambda: {"app": tmp_path})
    monkeypatch.setattr(connection, "resolve_process_running", lambda: running[0])
    monkeypatch.setattr(connection.time, "sleep", lambda s: None)

    def popen(cmd: list[str], **kw: Any) -> None:
        started.append((cmd, kw))
        running[0] = True

    monkeypatch.setattr(connection.subprocess, "Popen", popen)
    link = connection.Connection(Config(data_dir=tmp_path, output_dir=tmp_path, allow_launch=True))
    assert link.launch()["launched"]
    assert started[0][0][0] == ("explorer.exe" if system == "Windows" else str(exe)) and started[0][1]["start_new_session"] is (system != "Windows")
    assert not link.launch()["launched"]  # already running
    running[0] = False
    monkeypatch.setattr(connection.subprocess, "Popen", lambda cmd, **kw: None)
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr(connection.time, "monotonic", lambda: float(next(clock)))
    with pytest.raises(ResolveError, match="did not start"):
        link.launch()


def test_claude_code_must_ask_the_person_only_when_switched_on(box: Any) -> None:
    """client_gate: the person's decisions, installs, scripts, UI and deletions carry anthropic/requiresUserInteraction (Claude Code)."""
    from resolve_studio_mcp import registry, server

    assert set(registry.load_all()) >= server.CLIENT_GATED  # every name is a real tool
    key = "anthropic/requiresUserInteraction"
    plain = {t.name: t for t in asyncio.run(box().server.list_tools())}
    assert not any((t.meta or {}).get(key) for t in plain.values())
    gated = {t.name: t for t in asyncio.run(box(client_gate=True).server.list_tools())}
    marked = {n for n, t in gated.items() if (t.meta or {}).get(key) is True}
    assert {"render_timeline", "begin_work_session", "install_font"} <= marked and marked <= server.CLIENT_GATED
    assert "status" not in marked and "capabilities" not in marked


def test_tools_that_need_no_resolve_answer_while_it_is_closed(box: Any) -> None:
    """routes lists every route with needs_resolve; reading backups or an analysis file needs no Resolve; the rest says why it cannot."""
    b = box()
    b.app = None  # Resolve is closed
    r = b.call("routes")
    assert r["resolve_running"] is False and r["api"] == {"allowed": True, "needs_resolve": True, "open_now": False}
    assert (
        r["programs"]["needs_resolve"] is False and "ffmpeg" in r["programs"] and r["why"]["code"] in ("RESOLVE_NOT_RUNNING", "SCRIPTING_UNAVAILABLE")
    )
    assert all(w["needs_resolve"] and not w["possible"] for ways in r["operations"].values() for w in ways)
    assert b.call("list_projects", what="backups")["folder"]
    assert b.code("list_projects") in ("RESOLVE_NOT_RUNNING", "SCRIPTING_UNAVAILABLE")  # the projects themselves need Resolve
    assert b.code("plan_parts", action="cuts", analysis_file=str(b.tmp / "none.json"), fps=25) == "NOT_FOUND"  # not a connection error
    from .fake_resolve import App

    b.app = App()  # Resolve runs again
    r = b.call("routes")
    assert r["resolve_running"] is True and r["resolve"] and "why" not in r


def test_a_closed_resolve_says_so_even_without_the_api_file(tmp_path: Path) -> None:
    # GitHub runners have no DaVinciResolveScript.pyi: the empty index made a closed Resolve look like 'not supported in this version'.
    from resolve_studio_mcp.index import CapabilityIndex

    from .conftest import Box

    b = Box(tmp_path, CapabilityIndex({}))
    b.app = None  # Resolve is closed
    assert b.code("list_projects") in ("RESOLVE_NOT_RUNNING", "SCRIPTING_UNAVAILABLE")


def test_a_clip_with_another_frame_rate_is_counted_in_timeline_frames(box: Any) -> None:
    """450 source frames of a 30 fps clip are 360 frames on a 24 fps timeline: that is right, not a mismatch (seen live on 2026-12-05)."""
    b = box()
    clip = b.app.project.pool.root.clips[0]
    clip.props["FPS"] = 30.0
    out = b.call("append_clips", clips=[{"clip": clip.name, "in_frame": 0, "out_frame": 450}], new_timeline="RSMCP mixed")
    assert out["frames_added"] == 360 and out["frames_expected"] == 360 and out["verify"] == "verified"


def test_pop_with_a_named_out_back_keeps_the_asked_overshoot() -> None:
    from resolve_studio_mcp import motion

    scene = motion.Scene(tools={"Template": "TextPlus", "MediaOut1": "MediaOut"}, output="Template", text="Template", size=0.12)
    spec = motion.pop(scene, motion.Wish(amount=0.08, ease="out_back"))
    assert spec["keys"][0]["keys"][0][2] == "out_back(0.08)"
    assert motion.pop(scene, motion.Wish(ease="out_back"))["keys"][0]["keys"][0][2] == "out_back"  # no amount: the ease as named


def test_a_final_render_is_the_whole_timeline_and_its_length_is_checked(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A test render leaves marks in the render settings; a final render without a range must still cover the whole timeline, and a file
    of the wrong length is a mismatch (live chat test I1, 2026-12-05: the final render was 5 s of a 15 s timeline)."""
    from resolve_studio_mcp.toolsets import render

    b = box().yes()
    b.app.project.render.update({"SelectAllFrames": False, "MarkIn": 0, "MarkOut": 119})  # left over from a test render
    b.call("render_timeline", format="mp4", codec="H264", file_name="whole", wait_seconds=8)
    assert b.app.project.render["SelectAllFrames"] is True
    b.call("render_timeline", format="mp4", codec="H264", file_name="part", mark_in=10, mark_out=20, wait_seconds=8)
    assert b.app.project.render["SelectAllFrames"] is False and b.app.project.render["MarkIn"] == 10

    f = tmp_path / "x.mp4"
    f.write_bytes(b"1")
    job = {"TargetDir": str(tmp_path), "OutputFilename": "x.mp4", "MarkIn": 0, "MarkOut": 359, "FrameRate": "24"}
    monkeypatch.setattr(render, "ffprobe", lambda p: {"seconds": 5.01})
    bad = render.file_check(job)
    assert bad["status"] == "mismatch" and bad["expected_seconds"] == 15.0 and "5.01" in bad["problem"]
    monkeypatch.setattr(render, "ffprobe", lambda p: {"seconds": 15.0})
    assert render.file_check(job)["status"] == "verified"
    assert render.expected_seconds({"OutputFilename": "y"}) is None  # Resolve did not say: no length check


def test_tracks_of_a_timeline_that_is_not_open_are_not_called_off(box: Any) -> None:
    """Resolve 21.2 reads every track of a timeline that is not open as off (quirk track-enabled-not-open). After a 9:16 copy (which
    opens the copy) the original seemed to have V1 and A1 switched off (real-AI eval jobs 2 and 7, settled live on 2026-12-05)."""
    b = box()
    original = b.tl()
    copy = b.call("manage_timeline", action="duplicate", name="RSMCP copy", timeline=original)["timeline"]["handle"]
    assert b.tl() == original  # duplicate opens the original again, so the copy is the one that is not open
    other = b.call("get_timeline", timeline=copy)
    assert {t["enabled"] for t in other["tracks"]["video"] + other["tracks"]["audio"]} == {None}
    assert "track-enabled-not-open" in other["tracks_note"]
    here = b.call("get_timeline", timeline=original)
    assert here["tracks"]["video"][0]["enabled"] is True and "tracks_note" not in here


def test_the_eval_compares_footage_without_the_enabled_flag() -> None:
    from tests.evals.real_ai import footage_of

    open_now = {"video": [{"index": 1, "enabled": True, "clips": 1}], "audio": [{"index": 1, "enabled": True, "clips": 1}]}
    not_open = {"video": [{"index": 1, "enabled": None, "clips": 1}, {"index": 2, "clips": 1}], "audio": [{"index": 1, "enabled": None, "clips": 1}]}
    assert footage_of(open_now) == footage_of(not_open)  # V2 (the title) and the flag do not count
    assert footage_of(open_now) != footage_of({**open_now, "audio": []})


def test_a_dry_run_that_only_moves_the_view_gives_a_plan_not_a_result(box: Any) -> None:
    """Live 2026-12-05: manage_timeline action=switch with dry_run=true answered 'current: <target>' without a token, and nothing moved."""
    b = box()
    original = b.tl()
    copy = b.call("manage_timeline", action="duplicate", name="RSMCP other", timeline=original)["timeline"]["handle"]
    dry = b.envelope("manage_timeline", action="switch", timeline=copy)
    assert dry["dry_run"] is True and dry["confirm_token"] and dry["result"]["plan"]["moves"] == ["Project.SetCurrentTimeline"]
    assert b.tl() == original  # nothing moved yet
    done = b.envelope("manage_timeline", action="switch", timeline=copy, dry_run=False, confirm_token=dry["confirm_token"])
    assert done["ok"] and done["result"]["current"]["handle"] == copy


def test_auto_color_works_from_the_edit_page_and_puts_the_page_back(box: Any) -> None:
    """Live 21.2.0.6: ApplyAutoColor returns False on the Edit page and True on the Color page (quirk auto-color-color-page)."""
    b = box()
    b.app.page = "edit"
    r = b.call("apply_grade", action="auto_color", item=b.item())
    assert r["auto_color"] is True and b.app.page == "edit"


def test_a_loudness_target_uses_a_loudness_mode(box: Any) -> None:
    """Live 21.2.0.6: without a mode Resolve normalizes peaks ('Sample Peak Program') and ignores targetLoudness: asked -14 LUFS, the
    clip came out at -21.4. A loudness target now chooses a loudness mode."""
    b = box()
    r = b.call("edit_audio", action="normalize", items=[b.item()], target_loudness=-14)
    sent = [args for name, args in b.app.log if name == "Timeline.NormalizeAudioLevel"][-1][1]
    assert sent["normalizationMode"] == "ITU-R BS.1770-4" and sent["targetLoudness"] == -14 and r["mode"] == "ITU-R BS.1770-4"
    b.call("edit_audio", action="normalize", items=[b.item()], target_level=-9)
    assert "normalizationMode" not in [args for name, args in b.app.log if name == "Timeline.NormalizeAudioLevel"][-1][1]  # a peak target


def test_extended_languages_ask_for_the_extended_language_models(box: Any) -> None:
    """Live 21.2.0.6: subtitles in an Extras-package language were refused until extendedLanguageSupport was sent. The same for every language."""
    b = box()
    b.call("analyze_timeline", op="subtitles", language="french", extended_languages=True, wait_seconds=1)
    sent = [args for name, args in b.app.log if name == "Timeline.CreateSubtitlesFromAudio"][-1][0]
    assert sent["extendedLanguageSupport"] is True
    b.call("analyze_timeline", op="subtitles", language="english", wait_seconds=1)
    assert "extendedLanguageSupport" not in [args for name, args in b.app.log if name == "Timeline.CreateSubtitlesFromAudio"][-1][0]
    b.app.broken["Timeline.CreateSubtitlesFromAudio"] = "refuse"
    hint = b.envelope("analyze_timeline", op="subtitles", language="french", wait_seconds=1, timeline=b.tl())
    hint = (
        hint
        if hint.get("error")
        else b.envelope(
            "analyze_timeline", op="subtitles", language="french", wait_seconds=1, timeline=b.tl(), dry_run=False, confirm_token=hint["confirm_token"]
        )
    )
    assert hint["error"]["code"] == "CALL_FAILED" and "extended_languages=true" in hint["error"]["fix"]


def test_resolve_subtitles_that_loop_fail_the_caption_gate(box: Any) -> None:
    """0.2 b: Resolve writes auto-subtitles straight onto the timeline; right after the job they are read back and graded."""
    from resolve_studio_mcp import guards

    from .fake_resolve import Item
    from .test_guards import LOOPING_TAMIL

    b = box()
    tl = b.app.project.current
    fps = float(tl.GetSettings().get("timelineFrameRate") or 24)
    rows = [Item(b.app, r["text"], tl.GetStartFrame() + round(r["start"] * fps), max(1, round((r["end"] - r["start"]) * fps)), None, ("subtitle", 1))
            for r in guards.parse_srt(LOOPING_TAMIL)]  # fmt: skip
    tl.tracks["subtitle"] = [rows]
    # one caption gate for every language grades whatever lands on the subtitle track
    out = b.call("analyze_timeline", op="subtitles", language="auto", extended_languages=True, wait_seconds=1)
    assert out["finished"] and out["caption_gate"]["passed"] is False and out["captions_usable"] is False
    assert out["caption_gate"]["bad"] >= 2 and "manage_tracks" in out["next"]


def test_a_change_that_lands_a_moment_later_is_verified_not_silent_failure(box: Any) -> None:
    # Live 2026-12-16 (21.2.1.7): SetSpeed worked, but the first GetSpeed still had the old value, so set_item said silent_failure.
    b = box()
    it = b.app.project.current.tracks["video"][0][0]
    stale = {"reads": 0}
    real_get, real_set = it.GetSpeed, it.SetSpeed

    def set_speed(value: Any) -> Any:
        stale["reads"] = 2  # the next two reads still show the old speed, as Resolve did
        return real_set(value)

    def get_speed() -> Any:
        if stale["reads"]:
            stale["reads"] -= 1
            return {"Percentage": 100.0}
        return real_get()

    it.SetSpeed, it.GetSpeed = set_speed, get_speed
    out = b.call("set_item", items=[f"ti:{it.uid}"], speed_percent=160)
    assert out["ok"], out
    assert out["items"][0]["results"]["speed"] == {"status": "verified", "settled": True}, out["items"][0]
