"""Other Resolve servers next to this one. Reads the settings of Claude Desktop and Claude Code (never writes them) and says what may
clash: other Resolve servers, the same key for two servers, this server registered twice, and whether run_script_unsafe of Blackmagic's
server may run without asking. Values of env blocks are never read out (they can hold keys)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

KINDS = (  # (kind, words in the key or the command) - the first that fits wins
    ("this server", re.compile(r"resolve[-_]studio", re.I)),
    ("Blackmagic's server", re.compile(r"ResolveMCP(\.exe)?|DaVinciResolve\.mcpb|davinci_resolve\b", re.I)),
    ("davinci-resolve-mcp (samuelgursky)", re.compile(r"davinci-resolve-mcp|resolve_mcp_server", re.I)),
    ("open-fusion-mcp", re.compile(r"open[-_]fusion", re.I)),
    ("another Resolve server", re.compile(r"davinci|\bresolve[-_ ]?mcp|blackmagic|fusionscript", re.I)),
)


@dataclass
class Entry:
    client: str  # Claude Desktop | Claude Code
    scope: str  # app settings | extension | user | local | project | plugin
    key: str
    kind: str
    command: str
    active: bool = True  # for this folder (Claude Code local scopes of other folders are not active here)

    def short(self) -> dict[str, Any]:
        return {
            "client": self.client,
            "scope": self.scope,
            "key": self.key,
            "kind": self.kind,
            "command": self.command[:160],
            "active_here": self.active,
        }


def kind_of(key: str, spec: Any) -> str | None:
    text = (
        key
        + " "
        + (
            " ".join([str(spec.get("command", "")), *[str(a) for a in spec.get("args", []) or []], str(spec.get("url", ""))])
            if isinstance(spec, dict)
            else str(spec)
        )
    )
    return next((name for name, words in KINDS if words.search(text)), None)


def _command(spec: Any) -> str:
    if not isinstance(spec, dict):
        return ""
    return " ".join([str(spec.get("command") or spec.get("url") or ""), *[str(a) for a in spec.get("args", []) or []]]).strip()


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _servers(client: str, scope: str, servers: Any, active: bool = True) -> list[Entry]:
    out = []
    for key, spec in (servers or {}).items() if isinstance(servers, dict) else []:
        kind = kind_of(key, spec)
        if kind:
            out.append(Entry(client, scope, key, kind, _command(spec), active))
    return out


def same_folder(a: str, b: Path) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except (TypeError, ValueError):
        return False


def entries(home: Path, appdata: Path | None, folder: Path) -> tuple[list[Entry], list[dict[str, Any]]]:
    """Every Resolve server in the settings, and the permission lists of Claude Code."""
    found: list[Entry] = []
    if appdata:
        desk = _read(appdata / "Claude" / "claude_desktop_config.json") or {}
        found += _servers("Claude Desktop", "app settings", desk.get("mcpServers"))
        ext = appdata / "Claude" / "Claude Extensions"
        for m in sorted(ext.glob("*/manifest.json")) if ext.is_dir() else []:
            man = _read(m) or {}
            server = ((man.get("server") or {}).get("mcp_config")) or {}
            found += _servers(
                "Claude Desktop", "extension", {str(man.get("name") or m.parent.name): {**server, "args": [*server.get("args", []), m.parent.name]}}
            )
    code = _read(home / ".claude.json") or {}
    found += _servers("Claude Code", "user", code.get("mcpServers"))
    for proj, data in (code.get("projects") or {}).items():
        if isinstance(data, dict):
            found += _servers("Claude Code", f"local ({Path(proj).name})", data.get("mcpServers"), same_folder(proj, folder))
    found += _servers("Claude Code", "project (.mcp.json)", (_read(folder / ".mcp.json") or {}).get("mcpServers"))
    installed = _read(home / ".claude" / "plugins" / "installed_plugins.json") or {}
    for name, rows in (installed.get("plugins") or {}).items() if isinstance(installed, dict) else []:
        for row in rows if isinstance(rows, list) else [rows]:
            path = Path(str((row or {}).get("installPath") or ""))
            mcp = _read(path / ".mcp.json") or (_read(path / ".claude-plugin" / "plugin.json") or {}).get("mcpServers") or {}
            found += _servers("Claude Code", f"plugin ({name})", mcp.get("mcpServers", mcp) if isinstance(mcp, dict) else {})
    perms = []
    for p in (home / ".claude" / "settings.json", folder / ".claude" / "settings.json", folder / ".claude" / "settings.local.json"):
        data = _read(p) or {}
        if isinstance(data.get("permissions"), dict):
            perms.append({"file": str(p), "allow": list(data["permissions"].get("allow") or []), "deny": list(data["permissions"].get("deny") or [])})
    return found, perms


def unsafe_rule(key: str, perms: list[dict[str, Any]]) -> str:
    """denied | allowed | asks: how Claude Code treats run_script_unsafe of the server with this key."""
    names = {f"mcp__{key}__run_script_unsafe", f"mcp__{key}", f"mcp__{key}__*"}
    if any(r in names for p in perms for r in p["deny"]):
        return "denied"
    if any(r in names for p in perms for r in p["allow"]):
        return "allowed"
    return "asks"


def findings(found: list[Entry], perms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows like the doctor's: check, ok (True, False or None for a note), detail, fix."""
    rows: list[dict[str, Any]] = []
    others = [e for e in found if e.kind != "this server"]
    rows.append({"check": "Other Resolve servers", "ok": None if others else True, "detail": "; ".join(f"{e.kind} as '{e.key}' in {e.client} ({e.scope})" for e in others) or "none",
                 "fix": "They may read. Only this server changes projects; never run two writers at once (docs/COEXIST.md)." if others else ""})  # fmt: skip
    by_key: dict[tuple[str, str], set[str]] = {}
    for e in found:
        by_key.setdefault((e.client, e.key), set()).add(e.kind)
    clash = [f"'{k}' in {c}: {', '.join(sorted(v))}" for (c, k), v in by_key.items() if len(v) > 1]
    rows.append({"check": "Key clashes", "ok": not clash, "detail": "; ".join(clash) or "none",
                 "fix": "Give each server its own key, e.g. rename the second 'davinci-resolve' to 'davinci-resolve-native'." if clash else ""})  # fmt: skip
    twice = []
    for client in ("Claude Desktop", "Claude Code"):
        mine = [e for e in found if e.client == client and e.kind == "this server" and e.active]
        if len(mine) > 1:
            twice.append(f"{client}: " + ", ".join(f"'{e.key}' ({e.scope})" for e in mine))
    rows.append({"check": "This server registered once", "ok": not twice, "detail": "; ".join(twice) or "yes",
                 "fix": "Keep one: the extension or plugin, or the manual entry, not both (two copies fight over Resolve)." if twice else ""})  # fmt: skip
    native = [e for e in found if e.kind == "Blackmagic's server"]
    for e in native:
        if e.client == "Claude Code":
            rule = unsafe_rule(e.key, perms)
            rows.append({"check": f"run_script_unsafe of '{e.key}'", "ok": rule == "denied", "detail": {"denied": "denied", "allowed": "ALLOWED without asking", "asks": "asks each time"}[rule],
                         "fix": "" if rule == "denied" else f"Add \"mcp__{e.key}__run_script_unsafe\" to permissions.deny in .claude/settings.json."})  # fmt: skip
        else:
            rows.append({"check": f"run_script_unsafe of '{e.key}'", "ok": None, "detail": "Claude Desktop keeps this in the app",
                         "fix": "In Claude Desktop: Settings > Extensions (or Connectors) > the Resolve server > set run_script_unsafe to Blocked."})  # fmt: skip
    user_scope = [e for e in found if e.kind == "this server" and e.client == "Claude Code" and e.scope == "user"]
    if user_scope:
        rows.append({"check": "Project scope", "ok": None, "detail": "this server is set for all folders (user scope)",
                     "fix": "Prefer a project entry (.mcp.json or claude mcp add --scope project) in the folder where you edit."})  # fmt: skip
    return rows


def scan(home: Path | None = None, appdata: Path | None = None, folder: Path | None = None) -> dict[str, Any]:
    home = home or Path.home()
    appdata = appdata if appdata is not None else (Path(os.environ["APPDATA"]) if os.environ.get("APPDATA") else None)
    found, perms = entries(home, appdata, folder or Path.cwd())
    return {"servers": [e.short() for e in found], "findings": findings(found, perms)}


__all__ = ["Entry", "entries", "findings", "kind_of", "scan", "unsafe_rule"]
