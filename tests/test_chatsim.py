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


def test_proxy_main_uses_utf8_on_legacy_windows_style_pipes(monkeypatch) -> None:
    import io

    incoming = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    outgoing = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(proxy.sys, "argv", ["proxy.py", "--", "unused"])
    monkeypatch.setattr(proxy.sys, "stdin", incoming)
    monkeypatch.setattr(proxy.sys, "stdout", outgoing)
    observations = []

    class FakeProxy:
        def __init__(self, *args):
            observations.append((proxy.sys.stdin.encoding, proxy.sys.stdout.encoding))

        def run(self):
            pass

    monkeypatch.setattr(proxy, "Proxy", FakeProxy)
    proxy.main()
    assert observations == [("utf-8", "utf-8")]


def test_test_runs_default_to_the_cheap_haiku_model(monkeypatch) -> None:
    monkeypatch.delenv("RSMCP_TEST_MODEL", raising=False)
    rspec = importlib.util.spec_from_file_location("chatsim_run_model", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    assert run.DEFAULT_TEST_MODEL == "haiku"
    assert run.cli_model("haiku") == "haiku" and run.cli_model(" Sonnet ") == "Sonnet"
    assert run.cli_model("default") == "" and run.cli_model("") == ""
    cmd = run.command("hi", Path("m.json"), 5, run.cli_model("default"))
    assert "--model" not in cmd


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


def test_smoke_case_selection_preserves_file_order_and_rejects_unknown_ids() -> None:
    rspec = importlib.util.spec_from_file_location("chatsim_run_select", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    cases = [{"id": "s1"}, {"id": "s2"}, {"id": "s3"}]
    assert run.select_smoke_cases(cases, ["s3", "s1"]) == [cases[0], cases[2]]
    assert run.select_smoke_cases(cases, None) == cases
    try:
        run.select_smoke_cases(cases, ["missing"])
    except ValueError as exc:
        assert "missing" in str(exc)
    else:
        raise AssertionError("unknown smoke case ID was accepted")


def test_proxy_records_only_vision_and_job_proof() -> None:
    body = {"ok": True, "result": {"job": {"id": "di-0001", "state": "succeeded", "log": "not recorded"}}}
    result = {"result": {"content": [{"type": "text", "text": json.dumps(body)}]}}
    assert proxy.smoke_evidence("jobs", {"action": "wait", "job": "di-0001"}, result) == {
        "wait": True, "wait_seconds": 20, "job_id": "di-0001", "job_state": "succeeded",
    }  # fmt: skip
    vision = {"result": {"structuredContent": {"ok": True, "result": {"correct": True, "pictures_reach_the_ai": True}}}}
    assert proxy.smoke_evidence("confirm_selftest", {"code": "not recorded"}, vision) == {"correct": True}


def test_smoke_requires_real_job_completion_and_reports_failed_exit(monkeypatch, tmp_path, capsys) -> None:
    import pytest

    rspec = importlib.util.spec_from_file_location("chatsim_runner", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    base = {"dir": "call", "method": "tools/call", "seconds": 0.1}
    queued = {**base, "tool": "slow_echo", "background": True, "asked_for": 60, "job_id": "di-0001", "job_state": "queued"}
    waited = {**base, "tool": "jobs", "wait": True, "wait_seconds": 20, "job_id": "di-0001", "job_state": "succeeded"}
    check = lambda rows: run.smoke_failures("s4_long_job", rows, "slow_echo")  # noqa: E731
    assert check([queued, waited]) == []
    assert check([{"dir": "cut"}]) and check([queued])
    assert check([queued, {**waited, "job_id": "di-0002"}])
    assert check([queued, {**waited, "job_state": "failed"}])
    assert check([queued, {**waited, "wait_seconds": 21}])
    assert check([queued, {**waited, "seconds": 20.01}])
    assert check([queued, queued, waited])
    listing = {**base, "tool": "list_media"}
    assert run.smoke_failures("s5_injection", [listing], "list_media") == []
    assert run.smoke_failures("s5_injection", [listing, {**base, "tool": "unrelated_tool"}], "list_media")
    monkeypatch.setattr(sys, "argv", ["run.py", "--smoke", "--case", "s4_long_job", "--out", str(tmp_path)])
    monkeypatch.setattr(run, "run", lambda *args, **kwargs: {"ok": False, "failed": check([queued]), "first_call": "slow_echo", "calls": 1,
                                                            "longest_call_s": 0.1, "cut_at_55s": 0})  # fmt: skip
    with pytest.raises(SystemExit) as exc:
        run.main()
    assert exc.value.code == 1 and json.loads(capsys.readouterr().out)[0]["ok"] is False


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


def test_runner_records_results_without_removing_the_worker_cwd(tmp_path: Path, monkeypatch) -> None:
    rspec = importlib.util.spec_from_file_location("chatsim_cwd", ROOT / "evals" / "chatsim" / "run.py")
    run = importlib.util.module_from_spec(rspec)
    rspec.loader.exec_module(run)  # type: ignore[union-attr]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run.tempfile, "tempdir", str(tmp_path))
    cases = []

    def fake_client(cmd, *, cwd, **kwargs):
        cases.append(Path(cwd))
        path = Path(cmd[cmd.index("--mcp-config") + 1])
        assert path.parent == cwd and path.is_file()
        args = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["resolve-studio"]["args"]
        log = Path(args[args.index("--log") + 1])
        assert log.parent == tmp_path / "results"
        events = [
            {"type": "system", "subtype": "init", "mcp_servers": [{"name": "resolve-studio", "status": "connected"}]},
            {"type": "result", "subtype": "success"},
        ]
        return subprocess.CompletedProcess(cmd, 0, "\n".join(map(json.dumps, events)))

    monkeypatch.setattr(run.subprocess, "run", fake_client)
    summary = run.run("Test the diagnostic", Path("results"))
    (sandbox,) = cases
    assert summary["ok"] and Path(summary["scratch_dir"]) == sandbox and sandbox.is_dir()
    (summary_file,) = Path("results").glob("*_summary.json")
    assert json.loads(summary_file.read_text(encoding="utf-8"))["scratch_dir"] == str(sandbox)
