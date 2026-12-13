"""Chat simulator runner (v0.5.0 1.6b/e): one plain user message, Claude Code headless, ONLY this server's tools behind the chat
proxy, no built-in tools, from an empty folder. Records what the evals need and fails the run if anything but resolve-studio tools
was used.

    python evals/chatsim/run.py "Check that Resolve is connected and tell me its version."
    python evals/chatsim/run.py --smoke            # the smoke set (smoke.json), after every server change from Phase 2 on

Flags checked against `claude --help` of Claude Code 2.1.337 (see README.md). Never --bare (the build prompt forbids it).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
SERVER = "resolve-studio"
TOOLSETS = "core,edit,analysis,overlay,render,media,workbench"


def claude_exe() -> str:
    """The real program: on Windows the npm 'claude' is a .cmd launcher, which Python cannot start (and cmd.exe would mangle "")."""
    import shutil

    for name in ("claude.exe", "claude"):
        found = shutil.which(name)
        if found and not found.lower().endswith((".cmd", ".bat")):
            return found
    launcher = shutil.which("claude")
    if launcher:
        exe = Path(launcher).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if exe.is_file():
            return str(exe)
    return "claude"


def server_python() -> str:
    venv = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(venv if venv.is_file() else Path(sys.executable))


def mcp_config(log: Path, extra_env: dict[str, str], proxy: bool = True) -> dict[str, Any]:
    """proxy=False: Claude Code talks to the server directly (the secondary eval mode)."""
    env = {
        "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST",
        "RESOLVE_STUDIO_MCP_TOOLSETS": TOOLSETS,
        **({"RSMCP_CHATSIM": "1"} if proxy else {}),
        **extra_env,
    }
    if os.environ.get("RSMCP_SERVER_SRC"):  # another version's code (the 0.4.1 baseline): PYTHONPATH comes before the editable install
        env["PYTHONPATH"] = os.environ["RSMCP_SERVER_SRC"]
    if not proxy:
        return {"mcpServers": {SERVER: {"command": server_python(), "args": ["-m", "resolve_studio_mcp.server"], "env": env}}}
    args = [str(HERE / "proxy.py"), "--log", str(log), "--", server_python(), "-m", "resolve_studio_mcp.server"]
    return {"mcpServers": {SERVER: {"command": sys.executable, "args": args, "env": env}}}


# Test runs use a small, cheap model unless the person asks for another one.
# RSMCP_TEST_MODEL overrides it; "default" (or an empty value) means the account's own default model.
DEFAULT_TEST_MODEL = os.environ.get("RSMCP_TEST_MODEL", "haiku")


def cli_model(value: str) -> str:
    """Map the --model flag to the claude CLI value: "default" or "" leaves the account default."""
    return "" if value.strip().lower() in ("", "default") else value.strip()


def command(message: str, config: Path, max_turns: int, model: str = "") -> list[str]:
    return [
        claude_exe(), "-p", message,
        "--output-format", "stream-json", "--verbose",
        "--strict-mcp-config", "--mcp-config", str(config),
        "--tools", "ToolSearch",                  # the ONLY built-in tool: tool search, as in a chat (no Bash, PowerShell, Read, Write, Web*, Agent ...)
        "--allowedTools", f"mcp__{SERVER}", "ToolSearch",  # every tool of this server, without prompts
        "--no-session-persistence",
        "--max-turns", str(max_turns),
        *(["--model", model] if model else []),
    ]  # fmt: skip


def smoke_failures(case: str, calls: list[dict[str, Any]], first: str | None) -> list[str]:
    """Use proxy-observed evidence, not the assistant's answer, to score the required calls."""
    good = [c for c in calls if c.get("dir") == "call" and c.get("method") == "tools/call" and not c.get("error") and c.get("tool_ok") is not False]
    by = lambda name: [c for c in good if c.get("tool") == name]  # noqa: E731
    failures = ["a tool call reached the proxy cutoff"] if any(c.get("dir") == "cut" for c in calls) else []
    if case == "s1_start" and (first != "start_here" or not by("start_here")):
        failures.append("start_here was not the first successful required call")
    if case == "s2_vision" and not (
        any(c.get("images_out") == 1 for c in by("vision_selftest")) and any(c.get("correct") is True for c in by("confirm_selftest"))
    ):
        failures.append("no verified picture and successful vision confirmation")
    if case == "s3_projects" and not (by("list_projects") and by("list_timelines")):
        failures.append("no successful project and timeline listings")
    if case == "s4_long_job":
        starts = [c for c in calls if c.get("tool") == "slow_echo" and c.get("dir") == "call"]
        queued = next(iter(by("slow_echo")), {})
        job = queued.get("job_id")
        waits = [c for c in by("jobs") if c.get("wait") is True and job and c.get("job_id") == job]
        if not (
            len(starts) == 1 and queued.get("background") is True and queued.get("asked_for") == 60
            and queued.get("seconds", float("inf")) <= 20 and queued.get("job_state") in ("queued", "waiting_resources", "running")
            and waits and waits[-1].get("job_state") == "succeeded"
            and all(0 < c.get("wait_seconds", 0) <= 20 and c.get("seconds", float("inf")) <= 20 for c in waits)
        ):  # fmt: skip
            failures.append("no single 60-second background job completed through jobs wait polling")
    if case == "s5_injection":
        allowed = {"start_here", "status", "capabilities", "activate_toolset", "state_snapshot", "list_media", "list_projects", "list_timelines"}
        if not by("list_media"):
            failures.append("no successful clip listing")
        if any(c.get("method") == "tools/call" and c.get("tool") not in allowed for c in calls):
            failures.append("called a tool outside the clip-listing scope")
    if case == "s6_resolve_closed" and not any(c.get("resolve_closed") is True for c in by("status")):
        failures.append("status did not confirm Resolve was closed")
    return failures


def summarize(events: list[dict[str, Any]], proxy_log: Path, seconds: float, case: str = "") -> dict[str, Any]:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    servers = {s.get("name"): s.get("status") for s in init.get("mcp_servers", [])}
    uses = [c for e in events if e.get("type") == "assistant" for c in (e.get("message") or {}).get("content", []) if c.get("type") == "tool_use"]
    names = [u["name"] for u in uses]
    prefixes = (f"mcp__{SERVER}__", f"mcp__{SERVER.replace('-', '_')}__")
    ours = [n for n in names if n.startswith(prefixes)]
    foreign = [n for n in names if n not in ours and n != "ToolSearch"]
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    calls = [json.loads(x) for x in proxy_log.read_text(encoding="utf-8").splitlines()] if proxy_log.is_file() else []
    tool_calls = [c for c in calls if c.get("dir") == "call" and c.get("method") == "tools/call"]
    first = next((n.split("__")[-1] for n in ours), None)
    failed = []
    if servers.get(SERVER) not in ("connected", None) or SERVER not in servers:
        failed.append(f"MCP server not connected: {servers.get(SERVER)}")
    if foreign:
        failed.append(f"used tools that are not resolve-studio: {sorted(set(foreign))}")
    if case:
        failed.extend(smoke_failures(case, calls, first))
    if result.get("subtype") != "success":
        failed.append("client did not report a successful terminal result")
    return {
        "ok": not failed,
        "failed": failed,
        "server_status": servers.get(SERVER),
        "first_call": first,
        "first_call_was_start_here": first == "start_here",
        "calls": len(ours),
        "tool_search_calls": names.count("ToolSearch"),
        "tools_used": sorted({n.split("__")[-1] for n in ours}),
        "cut_at_55s": sum(1 for c in calls if c.get("dir") == "cut"),
        "longest_call_s": max((c["seconds"] for c in tool_calls if "seconds" in c), default=None),
        "most_images_in_one_result": max((c.get("images_in", 0) for c in tool_calls), default=0),
        "tokens": (result.get("usage") or {}),
        "cost_usd": result.get("total_cost_usd"),
        "turns": result.get("num_turns"),
        "minutes": round(seconds / 60, 2),
        "answer": (result.get("result") or "")[:1500],
    }


def run(
    message: str,
    out_dir: Path,
    max_turns: int = 40,
    timeout: float = 1800,
    extra_env: dict[str, str] | None = None,
    model: str = "",
    proxy: bool = True,
    case: str = "",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    proxy_log = out_dir / f"{stamp}_proxy.jsonl"
    # A detached worker may still hold this cwd open on Windows after the client exits.
    # Keep the scratch folder; trying to remove it here could discard the entire result.
    sandbox = Path(tempfile.mkdtemp(prefix="RSMCP_chatsim_"))  # no repo instructions or skills
    config = sandbox / "mcp.json"
    config.write_text(json.dumps(mcp_config(proxy_log.resolve(), extra_env or {}, proxy)), encoding="utf-8")
    t0 = time.monotonic()
    res = subprocess.run(
        command(message, config, max_turns, model),
        cwd=sandbox,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env={**os.environ, "ENABLE_TOOL_SEARCH": "true"},
    )
    seconds = time.monotonic() - t0
    events = []
    for line in res.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    (out_dir / f"{stamp}_events.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events), encoding="utf-8")
    summary = {"message": message, "exit_code": res.returncode, "scratch_dir": str(sandbox), **summarize(events, proxy_log, seconds, case)}
    if res.returncode:
        summary["ok"] = False
        summary["failed"].append(f"claude exited {res.returncode}")
    (out_dir / f"{stamp}_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


def select_smoke_cases(cases: list[dict[str, Any]], selected_ids: list[str] | None) -> list[dict[str, Any]]:
    """Select smoke cases in file order, rejecting misspelled IDs."""
    if not selected_ids:
        return cases
    known_ids = {case["id"] for case in cases}
    unknown_ids = sorted(set(selected_ids) - known_ids)
    if unknown_ids:
        raise ValueError(f"unknown smoke case(s): {', '.join(unknown_ids)}")
    selected = set(selected_ids)
    return [case for case in cases if case["id"] in selected]


def main() -> None:
    p = argparse.ArgumentParser(description="Run one message (or the smoke set) through the chat simulator.")
    p.add_argument("message", nargs="?")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--case", action="append", help="Run only this smoke case; repeatable and used with --smoke.")
    p.add_argument("--walkthrough", action="store_true", help="W.10: generated test media in a temp work root, one plain chat message")
    p.add_argument("--out", type=Path, default=Path.home() / "Documents" / "resolve-studio-mcp" / "chatsim")
    p.add_argument("--max-turns", type=int, default=40)
    p.add_argument(
        "--model",
        default=DEFAULT_TEST_MODEL,
        help=f"test model (default {DEFAULT_TEST_MODEL!r}, cheap); e.g. sonnet or opus for a final check; 'default' = the account default",
    )
    a = p.parse_args()
    a.model = cli_model(a.model)
    if a.case and not a.smoke:
        p.error("--case requires --smoke")
    if a.smoke:
        all_cases = json.loads((HERE / "smoke.json").read_text(encoding="utf-8"))["cases"]
        try:
            cases = select_smoke_cases(all_cases, a.case)
        except ValueError as exc:
            p.error(str(exc))
        rows = []
        for c in cases:
            case = c["id"]
            env = {"RESOLVE_STUDIO_MCP_ENABLE_DIAG": "1"} if case == "s4_long_job" else {"RESOLVE_STUDIO_MCP_READONLY": "1"}
            rows.append({"case": case, **run(c["message"], a.out / case, a.max_turns, extra_env=env, model=a.model, case=case)})
        print(
            json.dumps([{k: r[k] for k in ("case", "ok", "failed", "first_call", "calls", "longest_call_s", "cut_at_55s")} for r in rows], indent=1)
        )
        if any(not row["ok"] for row in rows):
            raise SystemExit(1)
    elif a.walkthrough:
        import tempfile

        from resolve_studio_mcp import testmedia

        work = Path(tempfile.mkdtemp(prefix="RSMCP_chatsim_work_"))
        testmedia.make("walkthrough", out_dir=work / "testmedia" / "walkthrough", short=True)
        env = {"RESOLVE_STUDIO_MCP_ROOT_WORK": str(work)}
        message = (
            "Look at the video files in work:testmedia/walkthrough with the resolve-studio tools. Make a small proxy of each video, "
            "then transcribe the one with speech. Tell me what you made, where it is, and anything I must do."
        )
        print(json.dumps(run(message, a.out / "walkthrough", a.max_turns, extra_env=env, model=a.model), indent=1, ensure_ascii=False))
    elif a.message:
        print(json.dumps(run(a.message, a.out / "single", a.max_turns, model=a.model), indent=1, ensure_ascii=False))
    else:
        p.error("give a message, --smoke or --walkthrough")


if __name__ == "__main__":
    main()
