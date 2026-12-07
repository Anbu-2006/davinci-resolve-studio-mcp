"""The chat simulator proxy (v0.5.0 1.6a): Claude Code must see what a Claude chat sees."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("chatsim_proxy", ROOT / "evals" / "chatsim" / "proxy.py")
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)  # type: ignore[union-attr]


def test_initialize_looks_like_the_linked_chat() -> None:
    sent = proxy.client_to_server({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                   "params": {"protocolVersion": "2026-07-28", "clientInfo": {"name": "claude-code", "version": "2.1"},
                                              "capabilities": {"elicitation": {}, "sampling": {}, "tasks": {}}}})  # fmt: skip
    p = sent["params"]
    assert p["clientInfo"]["name"] == "local-agent-mode-resolve-studio" and p["protocolVersion"] == "2025-11-25"
    assert set(p["capabilities"]) == {"roots"}
    back = proxy.server_to_client(
        {"jsonrpc": "2.0", "id": 1, "result": {"instructions": "MARKER", "capabilities": {"tools": {}, "resources": {}, "prompts": {}}}}, "initialize"
    )
    assert "instructions" not in back["result"] and set(back["result"]["capabilities"]) == {"tools"}


def test_resources_and_prompts_are_empty_and_never_reach_the_server() -> None:
    assert proxy.answer_locally({"jsonrpc": "2.0", "id": 2, "method": "resources/list"})["result"] == {"resources": []}
    assert proxy.answer_locally({"jsonrpc": "2.0", "id": 3, "method": "prompts/list"})["result"] == {"prompts": []}
    assert "error" in proxy.answer_locally({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "x"}})
    assert proxy.answer_locally({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}) is None


def test_always_load_is_removed_from_tools() -> None:
    tools = {
        "tools": [{"name": "status", "_meta": {"anthropic/alwaysLoad": True}}, {"name": "x", "_meta": {"anthropic/alwaysLoad": True, "keep": 1}}]
    }
    out = proxy.server_to_client({"jsonrpc": "2.0", "id": 6, "result": tools}, "tools/list")["result"]["tools"]
    assert "_meta" not in out[0] and out[1]["_meta"] == {"keep": 1}


def test_only_the_first_image_arrives_and_structured_content_goes() -> None:
    res = {"content": [{"type": "image", "data": "A"}, {"type": "text", "text": "t"}, {"type": "image", "data": "B"}], "structuredContent": {"a": 1}}
    out = proxy.server_to_client({"jsonrpc": "2.0", "id": 7, "result": res}, "tools/call")["result"]
    assert [c.get("data") for c in out["content"] if c["type"] == "image"] == ["A"] and "structuredContent" not in out
    plain = proxy.server_to_client(
        {"jsonrpc": "2.0", "id": 8, "result": {"content": [{"type": "text", "text": "t"}], "structuredContent": {}}}, "tools/call"
    )
    assert "structuredContent" in plain["result"]  # only next to images


def test_a_slow_call_is_cut_but_the_server_keeps_going(tmp_path: Path) -> None:
    """A fake server answers after 2 s; with the cut at 1 s the client gets the chat's error, and the late answer is dropped."""
    fake = tmp_path / "slow_server.py"
    fake.write_text(
        "import json, sys, time\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if m.get('method') == 'tools/call':\n"
        "        time.sleep(2)\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': {'content': [{'type': 'text', 'text': 'late'}]}}), flush=True)\n",
        encoding="utf-8",
    )
    log = tmp_path / "calls.jsonl"
    p = subprocess.Popen([sys.executable, str(ROOT / "evals" / "chatsim" / "proxy.py"), "--log", str(log), "--cut", "1", "--", sys.executable, str(fake)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)  # fmt: skip
    assert p.stdin is not None and p.stdout is not None
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "slow_echo", "arguments": {}}}) + "\n")
    p.stdin.flush()
    first = json.loads(p.stdout.readline())
    assert first["id"] == 9 and first["result"]["isError"] and "did not respond within 60s" in first["result"]["content"][0]["text"]
    time.sleep(2.5)
    p.stdin.close()
    p.wait(timeout=10)
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [r["dir"] for r in rows] == ["cut", "late_answer_dropped"]


def test_the_runner_fails_a_run_that_used_other_tools(tmp_path: Path) -> None:
    rspec = importlib.util.spec_from_file_location("chatsim_run", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    cmd = run.command("hi", tmp_path / "m.json", 5, "haiku")
    assert cmd[cmd.index("--tools") + 1] == "ToolSearch" and "--strict-mcp-config" in cmd and "--bare" not in cmd and cmd[-1] == "haiku"
    log = tmp_path / "p.jsonl"
    log.write_text(
        json.dumps({"dir": "call", "method": "tools/call", "seconds": 3.5, "images_in": 2}) + "\n" + json.dumps({"dir": "cut"}) + "\n",
        encoding="utf-8",
    )
    use = lambda n: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": n, "input": {}}]}}  # noqa: E731
    events = [{"type": "system", "subtype": "init", "mcp_servers": [{"name": "resolve-studio", "status": "connected"}]},
              use("ToolSearch"), use("mcp__resolve-studio__status"), use("Bash"), {"type": "result", "subtype": "success", "result": "done"}]  # fmt: skip
    s = run.summarize(events, log, 60)
    assert not s["ok"] and "Bash" in s["failed"][0]
    assert (
        s["first_call"] == "status"
        and s["calls"] == 1
        and s["cut_at_55s"] == 1
        and s["longest_call_s"] == 3.5
        and s["most_images_in_one_result"] == 2
    )
    good = run.summarize([e for e in events if e is not events[3]], log, 60)
    assert good["ok"]


def test_the_mcp_config_has_both_modes_and_the_baseline_source(tmp_path: Path, monkeypatch) -> None:
    rspec = importlib.util.spec_from_file_location("chatsim_run2", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    via = run.mcp_config(tmp_path / "p.jsonl", {"X": "1"})["mcpServers"]["resolve-studio"]
    assert "proxy.py" in via["args"][0] and via["env"]["RSMCP_CHATSIM"] == "1" and via["env"]["X"] == "1"
    direct = run.mcp_config(tmp_path / "p.jsonl", {}, proxy=False)["mcpServers"]["resolve-studio"]
    assert direct["args"] == ["-m", "resolve_studio_mcp.server"] and "RSMCP_CHATSIM" not in direct["env"]
    monkeypatch.setenv("RSMCP_SERVER_SRC", str(tmp_path))
    assert run.mcp_config(tmp_path / "p.jsonl", {})["mcpServers"]["resolve-studio"]["env"]["PYTHONPATH"] == str(tmp_path)
