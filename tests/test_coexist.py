"""Phase 7: next to other Resolve servers. The settings scan (read only), and the refusal when somebody else changed a composition between
the dry run and the real run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from resolve_studio_mcp import coexist, setup_cli
from resolve_studio_mcp.config import Config

OURS = {"command": "C:/x/.venv/Scripts/resolve-studio-mcp.exe", "env": {"RESOLVE_STUDIO_MCP_PEXELS_KEY": "secret-123"}}
GURSKY = {
    "type": "stdio",
    "command": "C:/Users/a/AppData/Local/davinci-resolve-mcp/venv/Scripts/python.exe",
    "args": ["C:/Users/a/AppData/Local/davinci-resolve-mcp/src/server.py"],
}
NATIVE = {"command": "C:/Program Files/Blackmagic Design/DaVinci Resolve/ResolveMCP.exe", "args": []}


def setup(
    tmp: Path, *, desktop: dict[str, Any], user: dict[str, Any], local: dict[str, Any], project: dict[str, Any], perms: dict[str, Any] | None = None
) -> tuple[Path, Path, Path]:
    home, app, folder = tmp / "home", tmp / "app", tmp / "work"
    for p in (home / ".claude", app / "Claude", folder / ".claude"):
        p.mkdir(parents=True)
    (app / "Claude" / "claude_desktop_config.json").write_text(json.dumps({"mcpServers": desktop}))
    (home / ".claude.json").write_text(
        json.dumps(
            {"mcpServers": user, "projects": {str(folder): {"mcpServers": local}, str(tmp / "elsewhere"): {"mcpServers": {"resolve-studio": OURS}}}}
        )
    )
    (folder / ".mcp.json").write_text(json.dumps({"mcpServers": project}))
    if perms is not None:
        (folder / ".claude" / "settings.local.json").write_text(json.dumps({"permissions": perms}))
    return home, app, folder


def rows(found: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["check"]: r for r in found["findings"]}


def test_a_clean_setup(tmp_path: Path) -> None:
    home, app, folder = setup(tmp_path, desktop={"resolve-studio": OURS}, user={}, local={"resolve-studio": OURS}, project={})
    r = rows(coexist.scan(home, app, folder))
    assert r["Other Resolve servers"]["ok"] is True and r["Key clashes"]["ok"] and r["This server registered once"]["ok"]
    assert "secret-123" not in json.dumps(coexist.scan(home, app, folder))  # env values are never read out


def test_other_servers_clashes_and_twice(tmp_path: Path) -> None:
    ext = tmp_path / "app" / "Claude" / "Claude Extensions" / "ant.dir.blackmagic.davinci-resolve"
    home, app, folder = setup(
        tmp_path, desktop={"resolve-studio": OURS}, user={"davinci-resolve": GURSKY}, local={"resolve-studio": OURS},
        project={"resolve-studio": OURS, "davinci-resolve": NATIVE}, perms={"allow": ["mcp__davinci-resolve__*"], "deny": []},
    )  # fmt: skip
    ext.mkdir(parents=True)
    (ext / "manifest.json").write_text(
        json.dumps({"name": "DaVinci Resolve", "server": {"mcp_config": {"command": "${__dirname}/ResolveMCP.exe", "args": []}}})
    )
    found = coexist.scan(home, app, folder)
    kinds = {(s["client"], s["key"], s["kind"]) for s in found["servers"]}
    assert ("Claude Code", "davinci-resolve", "davinci-resolve-mcp (samuelgursky)") in kinds and (
        "Claude Desktop",
        "DaVinci Resolve",
        "Blackmagic's server",
    ) in kinds
    r = rows(found)
    assert r["Other Resolve servers"]["ok"] is None and "samuelgursky" in r["Other Resolve servers"]["detail"]
    assert r["Key clashes"]["ok"] is False and "davinci-resolve" in r["Key clashes"]["detail"]
    assert r["This server registered once"]["ok"] is False and "project (.mcp.json)" in r["This server registered once"]["detail"]
    assert r["run_script_unsafe of 'davinci-resolve'"]["ok"] is False and "ALLOWED" in r["run_script_unsafe of 'davinci-resolve'"]["detail"]
    assert r["run_script_unsafe of 'DaVinci Resolve'"]["ok"] is None  # Claude Desktop keeps it in the app
    assert sum(s["key"] == "resolve-studio" and not s["active_here"] for s in found["servers"]) == 1  # another folder's entry does not count


def test_unsafe_rules() -> None:
    assert coexist.unsafe_rule("rn", [{"allow": [], "deny": ["mcp__rn__run_script_unsafe"]}]) == "denied"
    assert coexist.unsafe_rule("rn", [{"allow": ["mcp__rn"], "deny": []}]) == "allowed"
    assert coexist.unsafe_rule("rn", [{"allow": [], "deny": []}]) == "asks"
    assert coexist.kind_of("whatever", NATIVE) == "Blackmagic's server" and coexist.kind_of("dns-resolver", {"command": "x"}) is None


def test_the_doctor_lists_them(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(
        coexist, "scan", lambda: {"servers": [], "findings": [{"check": "Key clashes", "ok": False, "detail": "x", "fix": "Rename one."}]}
    )
    assert any(r["check"] == "Key clashes" and r["ok"] is False for r in setup_cli.doctor(Config(data_dir=tmp_path, output_dir=tmp_path)))


def test_a_composition_changed_after_the_dry_run(box: Any) -> None:
    b = box()
    fc = f"fc:{b.title()[3:]}:Composition 1"
    args = {"op": "set_inputs", "item": fc, "tool_name": "Template", "inputs": {"Size": 0.3}, "timeline": b.tl()}
    plan = b.envelope("edit_fusion", **args)
    comp = b.app.project.current.tracks["video"][-1][0].comps["Composition 1"]
    comp.AddTool("Blur")  # another server or a person
    out = b.envelope("edit_fusion", **args, dry_run=False, confirm_token=plan["confirm_token"])
    assert out["error"]["code"] == "PLAN_MISMATCH" and comp.FindTool("Template").vals.get("Size") != 0.3
    plan = b.envelope("edit_fusion", **args)
    assert b.envelope("edit_fusion", **args, dry_run=False, confirm_token=plan["confirm_token"])["ok"]  # unchanged: it goes through
