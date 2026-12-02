"""resolve-studio-mcp-setup: check the machine, build the local index, print client configuration.

It never edits client configuration files and never launches Resolve. `--probe` connects to an already running
Resolve and makes read-only calls only (product, version, current project name).
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from . import __version__, indexer


def _check(paths: dict[str, Path]) -> list[dict[str, Any]]:
    rows = []

    def row(name: str, ok: bool | None, detail: str, fix: str = "") -> None:
        rows.append({"check": name, "ok": ok, "detail": detail, **({"fix": fix} if fix and not ok else {})})

    v = sys.version_info
    row("python", (3, 10) <= v[:2] <= (3, 12), f"{platform.python_implementation()} {v.major}.{v.minor}.{v.micro} "
        f"{platform.architecture()[0]}", "Use 64-bit Python 3.10-3.12 (Resolve's scripting library is built for these).")
    row("resolve_app", paths["app"].exists(), str(paths["app"]), "Install DaVinci Resolve Studio 21.x or set "
        "RESOLVE_STUDIO_MCP_APP_DIR.")
    row("scripting_library", paths["lib"].is_file(), str(paths["lib"]), "Set RESOLVE_SCRIPT_LIB to fusionscript.dll/.so.")
    stub = paths["scripting"] / "DaVinciResolveScript.pyi"
    row("scripting_stub", stub.is_file(), str(stub), "Resolve 21.x ships this file; set RESOLVE_SCRIPT_API to its folder.")
    ref = paths["fusion_docs"] / "FusionToolReference.md"
    row("fusion_reference", ref.is_file(), str(ref), "Optional: Fusion tool catalog falls back to the live registry.")
    row("ffprobe", shutil.which("ffprobe") is not None, shutil.which("ffprobe") or "not on PATH",
        "Optional: install ffmpeg so render_and_verify can check output files.")
    try:
        import pywinauto  # type: ignore[import-not-found]  # noqa: F401
        ui = True
    except ImportError:
        ui = False
    row("ui_extra", ui if platform.system() == "Windows" else None, "pywinauto installed" if ui else "not installed",
        "Optional: pip install 'resolve-studio-mcp[ui]' for command(action='uia_tree').")
    return rows


def _client_config(python_cmd: str | None) -> dict[str, Any]:
    exe = shutil.which("resolve-studio-mcp")
    command = [exe] if exe else (python_cmd or sys.executable, "-m", "resolve_studio_mcp.server")
    command = list(command)
    env = {"RESOLVE_STUDIO_MCP_PROJECTS": "<comma separated project names the AI may change>"}
    return {
        "claude_code": "claude mcp add resolve-studio --scope user "
                       + " ".join(f"-e {k}=\"{v}\"" for k, v in env.items()) + " -- " + " ".join(command),
        "json": {"mcpServers": {"resolve-studio": {"command": command[0], "args": command[1:], "env": env}}},
        "uvx": {"mcpServers": {"resolve-studio": {"command": "uvx", "args": ["--python", "3.12", "resolve-studio-mcp"],
                                                  "env": env}}},
        "optional_env": {
            "RESOLVE_STUDIO_MCP_ENABLE_UI": "1 = allow keyboard commands (command tool)",
            "RESOLVE_STUDIO_MCP_ENABLE_SCRIPT": "1 = add the confirmed `script` tool",
            "RESOLVE_STUDIO_MCP_ALLOW_LAUNCH": "1 = status(action='launch') may start Resolve",
            "RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED": "1 = allow methods missing from the 21.x stub",
            "RESOLVE_STUDIO_MCP_OUTPUT_DIR": "where backups, frames and renders go",
            "RESOLVE_STUDIO_MCP_ALLOWED_DIRS": "extra folders the server may write to (os.pathsep separated)",
            "RESOLVE_STUDIO_MCP_CALL_TIMEOUT": "seconds per Resolve call (default 30)",
        },
    }


def _probe() -> dict[str, Any]:
    from .config import Config
    from .connection import Connection
    conn = Connection(Config.from_env())
    try:
        def read(app: Any) -> dict[str, Any]:
            proj = app.GetProjectManager().GetCurrentProject()
            return {"product": app.GetProductName(), "version": app.GetVersionString(),
                    "project": proj.GetName() if proj else None}
        return {"ok": True, **conn.call(read, "probe", timeout=15)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": getattr(exc, "to_dict", lambda: {"message": str(exc)})()}
    finally:
        conn.shutdown()


def _verdict(report: dict[str, Any]) -> dict[str, Any]:
    """One clear answer: READY, or the single thing to fix first."""
    for r in report["checks"]:
        if r["ok"] is False and r["check"] in ("python", "resolve_app", "scripting_library", "scripting_stub"):
            return {"ready": False, "problem": f"{r['check']}: {r['detail']}", "fix": r.get("fix", "")}
    idx = report.get("index") or {}
    if "error" in idx:
        return {"ready": False, "problem": idx["error"], "fix": "Install DaVinci Resolve Studio 21.x."}
    if "probe" not in report:
        return {"ready": False, "problem": "Resolve was not checked (--no-probe).", "fix": "Run again without --no-probe."}
    probe = report.get("probe") or {}
    if not probe.get("ok"):
        err = probe.get("error", {})
        return {"ready": False, "problem": err.get("message", "Resolve did not answer"),
                "fix": err.get("fix", "Start DaVinci Resolve Studio and open a project."), "code": err.get("code")}
    if not probe.get("project"):
        return {"ready": False, "problem": "Resolve is running but no project is open.", "fix": "Open or create a project."}
    return {"ready": True, "resolve": f"{probe['product']} {probe['version']}", "project": probe["project"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="resolve-studio-mcp-setup", description=__doc__.splitlines()[0])
    ap.add_argument("--no-index", action="store_true", help="skip building the capability index")
    ap.add_argument("--no-probe", action="store_true", help="do not connect to a running Resolve")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    paths = indexer.default_paths()
    report: dict[str, Any] = {"version": __version__, "checks": _check(paths)}
    if not args.no_index:
        try:
            data = indexer.build_index(paths)
            report["index"] = {"path": str(indexer.write_index(data)), **data["stats"]}
        except FileNotFoundError as exc:
            report["index"] = {"error": str(exc)}
    if not args.no_probe:
        report["probe"] = _probe()
    report["client_config"] = _client_config(None)
    report["verdict"] = _verdict(report)

    if args.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        print(f"resolve-studio-mcp {__version__} setup\n")
        for r in report["checks"]:
            mark = "ok " if r["ok"] else ("-- " if r["ok"] is None else "!! ")
            print(f"  {mark}{r['check']:<18} {r['detail']}" + (f"\n       fix: {r['fix']}" if r.get("fix") else ""))
        idx = report.get("index")
        if idx:
            print("\nIndex:", json.dumps(idx, default=str) if "error" in idx else
                  f"{idx['path']} ({idx.get('methods')} methods, {idx.get('fusion_tools')} Fusion tools, "
                  f"{idx.get('doc_sections')} doc sections)")
        v = report["verdict"]
        ok_line = f"READY ({v.get('resolve')}, project '{v.get('project')}')" if v["ready"] else None
        bad_line = None if v["ready"] else f"NOT READY - {v['problem']}\n  Fix: {v['fix']}"
        print("\nRESULT: " + (ok_line or bad_line))
        print("\nAdd to Claude Code (edit the project list first):\n  " + report["client_config"]["claude_code"])
        print("\nOther clients (JSON):\n" + json.dumps(report["client_config"]["json"], indent=1))
        print("\nThis command changed nothing except the index cache. It does not edit client config files.")
    bad = [r for r in report["checks"] if r["ok"] is False and r["check"] in ("python", "scripting_library", "scripting_stub")]
    return 0 if report["verdict"]["ready"] else (1 if bad else 3)


if __name__ == "__main__":
    raise SystemExit(main())
