"""resolve-studio-mcp-setup: check this PC, print ready-to-paste settings for AI apps, and (only if asked) install them.

Without an --install flag nothing is changed except the server's own index. It never starts Resolve.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__, bootstrap, embed, external, indexer, mediatools
from .config import DEFAULT_TOOLSETS, PREFIX, TOOLSETS, Config, parse_toolsets
from .connection import Connection, resolve_process_running
from .errors import ResolveError

NAME = "resolve-studio"
REPO = "https://github.com/Anbu-2006/davinci-resolve-studio-mcp"


# ------------------------------------------------------------------------------------ checks
def checks(paths: dict[str, Path]) -> list[dict[str, Any]]:
    problem = bootstrap.python_problem()
    other = bootstrap.other_python()
    stub = paths["scripting"] / "DaVinciResolveScript.pyi"
    return [
        {
            "check": "One Python",
            "ok": None if other else True,
            "detail": f"Windows knows another Python: {other}" if other else sys.base_prefix,
            "fix": f"Install this package with that Python ({other}): Resolve may load it, and two Pythons in one program can crash."
            if other
            else "",
        },
        {
            "check": "Python",
            "ok": problem is None,
            "detail": f"{sys.version.split()[0]} {platform.architecture()[0]}",
            "fix": "Install 64-bit Python 3.12 and install this package with it.",
        },
        {"check": "Resolve", "ok": paths["app"].exists(), "detail": str(paths["app"]), "fix": "Install DaVinci Resolve Studio 21."},
        {
            "check": "Scripting library",
            "ok": paths["lib"].is_file(),
            "detail": str(paths["lib"]),
            "fix": "Install DaVinci Resolve Studio, or set RESOLVE_SCRIPT_LIB to fusionscript.dll.",
        },
        {"check": "API file", "ok": stub.is_file(), "detail": str(stub), "fix": "Update to Resolve Studio 21.1 or newer, which includes this file."},
        {
            "check": "ffprobe (optional)",
            "ok": shutil.which("ffprobe") is not None or None,
            "detail": shutil.which("ffprobe") or "not found",
            "fix": "Install ffmpeg if you want finished renders to be inspected.",
        },
    ]


def probe() -> dict[str, Any]:
    """Ask a running Resolve for version and project name. If Resolve is closed, nothing of it is loaded."""
    if resolve_process_running() is False:
        return {"ok": False, "error": ResolveError("RESOLVE_NOT_RUNNING", "DaVinci Resolve is not running.").to_dict()}
    conn = Connection(Config.from_env())

    def read(app: Any) -> dict[str, Any]:
        proj = app.GetProjectManager().GetCurrentProject()
        return {"product": app.GetProductName(), "version": app.GetVersionString(), "project": proj.GetName() if proj else None}

    try:
        return {"ok": True, **conn.call(read, "probe", timeout=15)}
    except ResolveError as exc:
        return {"ok": False, "error": exc.to_dict()}
    finally:
        conn.shutdown()


def verdict(rows: list[dict[str, Any]], found: dict[str, Any] | None) -> dict[str, Any]:
    """One clear answer: READY, or the first thing to fix."""
    for r in rows:
        if r["ok"] is False:
            return {"ready": False, "problem": f"{r['check']}: {r['detail']}", "fix": r["fix"]}
    if found is None:
        return {"ready": False, "problem": "Resolve was not asked (--no-probe).", "fix": "Run again without --no-probe."}
    if not found["ok"]:
        return {"ready": False, "problem": found["error"]["message"], "fix": found["error"]["fix"], "code": found["error"]["code"]}
    if not found.get("project"):
        return {"ready": False, "problem": "Resolve is running but no project is open.", "fix": "Open or create a project."}
    return {"ready": True, "resolve": f"{found['product']} {found['version']}", "project": found["project"]}


# ------------------------------------------------------------------------------------ settings for AI apps
def server_command() -> list[str]:
    """Absolute path of the installed program (AI apps do not search PATH reliably)."""
    exe = "resolve-studio-mcp.exe" if platform.system() == "Windows" else "resolve-studio-mcp"
    beside = Path(sys.executable).parent / exe
    for candidate in (beside, Path(sys.executable).parent / "Scripts" / exe):
        if candidate.is_file():
            return [str(candidate.absolute())]
    found = shutil.which("resolve-studio-mcp")
    return [str(Path(found).absolute())] if found else [sys.executable, "-m", "resolve_studio_mcp.server"]


def server_env(projects: str, toolsets: str, output_dir: str = "", diag: bool = False) -> dict[str, str]:
    env = {"RESOLVE_STUDIO_MCP_PROJECTS": projects, "RESOLVE_STUDIO_MCP_TOOLSETS": toolsets}
    if output_dir:
        env["RESOLVE_STUDIO_MCP_OUTPUT_DIR"] = output_dir
    if diag:
        env["RESOLVE_STUDIO_MCP_ENABLE_DIAG"] = "1"
    return env


def entry(command: list[str], env: dict[str, str]) -> dict[str, Any]:
    return {"command": command[0], "args": command[1:], "env": env}


def toml_text(value: str) -> str:
    return f"'{value}'" if "'" not in value else json.dumps(value, ensure_ascii=False)


def claude_code_command(command: list[str], env: dict[str, str]) -> list[str]:
    """The name comes first, because -e takes several values and would swallow it."""
    return ["mcp", "add", NAME, "--scope", "user", "--transport", "stdio", *[x for k, v in env.items() for x in ("-e", f"{k}={v}")], "--", *command]


def quoted(args: list[str]) -> str:
    """For PowerShell. '--' is quoted because PowerShell drops a bare one."""
    return " ".join("'--'" if a == "--" else ('"' + a + '"' if any(ch in a for ch in " =,;&|*()") or not a else a) for a in args)


def client_settings(command: list[str], env: dict[str, str]) -> dict[str, dict[str, str]]:
    plain = entry(command, env)
    stdio = {"type": "stdio", **plain}
    pretty = lambda d: json.dumps(d, indent=2, ensure_ascii=False)  # noqa: E731
    codex = [
        f"[mcp_servers.{NAME}]",
        f"command = {toml_text(command[0])}",
        f"args = [{', '.join(toml_text(a) for a in command[1:])}]",
        "startup_timeout_sec = 60",
        "tool_timeout_sec = 600",
        "",
        f"[mcp_servers.{NAME}.env]",
        *[f"{k} = {toml_text(v)}" for k, v in env.items()],
    ]
    home = Path.home()
    return {
        "Claude desktop app": {
            "where": str(claude_desktop_config()),
            "text": pretty({"mcpServers": {NAME: plain}}),
            "note": "Or run this program with --install-claude-desktop, or install the .mcpb file.",
        },
        "Claude Code": {
            "where": "PowerShell",
            "text": "claude " + quoted(claude_code_command(command, env)),
            "note": "Or use --install-claude-code.",
        },
        "Cursor (Grok Build)": {"where": str(home / ".cursor" / "mcp.json"), "text": pretty({"mcpServers": {NAME: plain}}), "note": ""},
        "VS Code": {
            "where": str(home / ".copilot" / "mcp-config.json"),
            "text": pretty({"mcpServers": {NAME: {**stdio, "tools": ["*"]}}}),
            "note": "Older VS Code: put the same entry in .vscode/mcp.json, with 'servers' instead of 'mcpServers' and without 'tools'.",
        },
        "Codex": {"where": str(home / ".codex" / "config.toml"), "text": "\n".join(codex), "note": ""},
        "Gemini CLI": {
            "where": str(home / ".gemini" / "settings.json"),
            "text": pretty({"mcpServers": {NAME: {**plain, "timeout": 600000}}}),
            "note": "",
        },
    }


# ------------------------------------------------------------------------------------ installing
def claude_desktop_candidates() -> list[Path]:
    """Claude Desktop has used several places in 2026; an existing file wins, newest first."""
    local, roaming = Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("APPDATA", ""))
    if platform.system() == "Darwin":
        return [Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"]
    if platform.system() != "Windows":
        return [Path.home() / ".config" / "Claude" / "claude_desktop_config.json"]
    packages = local / "Packages"
    store = list(packages.glob("Claude_*/LocalCache/Roaming/Claude")) if packages.is_dir() else []
    return [folder / "claude_desktop_config.json" for folder in (roaming / "Claude", *store, local / "Claude-Data")]


def claude_desktop_config() -> Path:
    found = [p for p in claude_desktop_candidates() if p.is_file()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else claude_desktop_candidates()[0]


def merge_json(path: Path, name: str, server: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """(new text, the entry it replaces). Everything else in the file is kept. Unreadable files are refused."""
    data: Any = {}
    if path.is_file() and path.read_text(encoding="utf-8-sig").strip():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path} is not valid JSON ({exc}). Nothing was changed. Correct the file first.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise SystemExit(f"{path} does not look like a settings file. Nothing was changed.")
    old = data.get("mcpServers", {}).get(name)
    return json.dumps({**data, "mcpServers": {**data.get("mcpServers", {}), name: server}}, indent=2, ensure_ascii=False) + "\n", old


def backup(path: Path) -> Path | None:
    if not path.is_file():
        return None
    copy = path.with_name(f"{path.name}.backup-{time.strftime('%Y%m%d-%H%M%S')}")
    n = 1
    while copy.exists():
        n += 1
        copy = path.with_name(f"{path.name}.backup-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
    shutil.copy2(path, copy)
    return copy


def yes(question: str, ask: Callable[[str], str]) -> bool:
    try:
        return ask(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def extension_installed() -> Path | None:
    """This server as an extension of the Claude app. The settings file must not start it a second time."""
    for config in claude_desktop_candidates():
        folder = config.parent / "Claude Extensions"
        found = [f for f in folder.glob("*resolve-studio-mcp*") if f.is_dir()] if folder.is_dir() else []
        if found:
            return found[0]
    return None


def install_claude_desktop(command: list[str], env: dict[str, str], path: Path | None = None, ask: Callable[[str], str] = input) -> bool:
    path = path or claude_desktop_config()
    server = entry(command, env)
    text, old = merge_json(path, NAME, server)
    print(f"\nClaude desktop app: {path}")
    extension = extension_installed()
    if extension:
        print(f"  The extension is installed already ({extension}). Use only one way. Nothing was changed.")
        return False
    others = [p for p in claude_desktop_candidates() if p.is_file() and p != path]
    if others:
        print("  Other settings files exist too (use --claude-desktop-config to choose):", *others, sep="\n    ")
    print(f"  {'replace' if old else 'add'} the entry '{NAME}':\n  " + json.dumps(server, ensure_ascii=False))
    if not yes("Write this? Other servers are kept and a backup is made.", ask):
        print("  Nothing was changed.")
        return False
    copy = backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".rsmcp_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)
    print(f"  Written. Backup: {copy or 'not needed (new file)'}. Quit Claude completely and start it again.")
    return True


def claude_program() -> str | None:
    """The real claude program. A .cmd wrapper would break values with special characters."""
    for name in ("claude.exe", "claude"):
        found = shutil.which(name)
        if found and (platform.system() != "Windows" or found.lower().endswith(".exe")):
            return found
    wrapper = shutil.which("claude.cmd") or shutil.which("claude")
    if wrapper and platform.system() == "Windows":
        inside = Path(wrapper).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        return str(inside) if inside.is_file() else None
    return wrapper


def run_claude(program: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([program, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL)


def install_claude_code(
    command: list[str], env: dict[str, str], ask: Callable[[str], str] = input, program: str | None = None, settings: Path | None = None
) -> bool:
    program = program or claude_program()
    args = claude_code_command(command, env)
    print("\nClaude Code (all your projects):\n  claude " + quoted(args))
    if not program:
        print("  The claude program was not found. Run the line above in PowerShell yourself.")
        return False
    exists = run_claude(program, ["mcp", "get", NAME]).returncode == 0
    if exists:
        print(f"  A server named '{NAME}' is there already and will be replaced.")
    if not yes("Run this? A backup of your Claude settings is made.", ask):
        print("  Nothing was changed.")
        return False
    copy = backup(settings or Path.home() / ".claude.json")
    if exists:
        run_claude(program, ["mcp", "remove", NAME, "--scope", "user"])
    res = run_claude(program, args)
    if res.returncode != 0:
        print(f"  It did not work: {(res.stderr or res.stdout).strip()[:500]}\n  Your settings before this are in {copy}.")
        return False
    print(f"  Done. Backup: {copy or 'not needed'}. Start a new Claude Code session to use it.")
    return True


# ------------------------------------------------------------------------------------ extra programs
# av 17 and newer break speech to text in faster-whisper 1.2.1; mediapipe 0.10.22 and newer have no "solutions" (both tried on 2026-12-03)
TOOL_PACKAGES = [
    "faster-whisper>=1.1",
    "av>=15,<17",
    "librosa>=0.10",
    "scenedetect>=0.6.5",
    "mediapipe>=0.10,<0.10.22",
    "yt-dlp",
    "onnxruntime>=1.17",
    "tokenizers>=0.20",
]


def doctor(config: Config) -> list[dict[str, Any]]:
    """The extra programs: what is there, what it is for, and how to get it."""
    from .toolsets.ingest import installed

    have = installed(config)
    rows = [
        ("ffmpeg and ffprobe", have["ffmpeg"] and have["ffprobe"], "checks of files, proxies, ducking", "winget install --id Gyan.FFmpeg -e"),
        ("Analysis packages", have["tools_python"], "speech to text, scenes, beats, faces, downloads", "resolve-studio-mcp-setup --install-tools"),
        (
            "ffmpeg-skill",
            have["ffmpeg_skill"],
            "optional: better silence and loudness tools",
            f"see {mediatools.SKILL_PAGE} and set RESOLVE_STUDIO_MCP_FFMPEG_SKILL",
        ),
        ("Search model", embed.installed(config), "optional: search by meaning", "resolve-studio-mcp-setup --install-tools"),
        ("Node.js", have["node"], "needed for HyperFrames", "winget install --id OpenJS.NodeJS.LTS -e"),
        ("HyperFrames", have["hyperframes"], "transparent motion graphics", "npm install -g hyperframes"),
        ("Blender", bool(external.blender()), "optional: 3D graphics", "winget install --id BlenderFoundation.Blender -e"),
        ("Manim", bool(external.manim()), "optional: animations from a Python script", "uv tool install manim"),
    ]
    from . import assets, generators

    for name, p in assets.PROVIDERS.items():
        key = os.environ.get(f"{PREFIX}{name.upper()}_KEY", "")
        rows.append(
            (
                f"{name} key",
                bool(key) and not key.startswith("${"),
                "optional: stock media with licences" + (", and you pick each image" if p.opt_in else ""),
                f"free key: {p.key_hint}",
            )
        )
    for name, e in generators.ENGINES.items():
        rows.append(
            (
                f"Generator {name}",
                generators.available(config, name),
                f"optional: {e['kind']} made by a local model; licence: {assets.MODELS[name]['license']}",
                e["setup"],
            )
        )
    found = [{"check": n, "ok": True if ok else None, "detail": "found" if ok else f"missing ({why})", "fix": fix} for n, ok, why, fix in rows]
    from . import coexist

    return found + coexist.scan()["findings"]  # other Resolve servers, read only


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return bytes(r.read())


def install_tools(config: Config, ask: Callable[[str], str] = input) -> bool:
    """A Python of its own for the analysis packages, so that they never disturb the server."""
    venv = mediatools.tools_venv(config)
    uv = shutil.which("uv")
    python = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    make = [uv, "venv", "--python", "3.12", str(venv)] if uv else [sys.executable, "-m", "venv", str(venv)]
    get = [uv, "pip", "install", "--python", str(python), *TOOL_PACKAGES] if uv else [str(python), "-m", "pip", "install", *TOOL_PACKAGES]
    print(f"\nAnalysis packages (about 2 GB) into {venv}:\n  " + "\n  ".join(TOOL_PACKAGES))
    if not yes("Install them from the internet?", ask):
        print("  Nothing was installed.")
        return False
    for cmd in ([] if python.is_file() else [make]) + [get]:
        if subprocess.run(cmd, stdin=subprocess.DEVNULL, check=False).returncode != 0:
            print(f"  It did not work: {quoted(cmd)}")
            return False
    if not embed.installed(config):
        try:
            ok = embed.download(config, fetch)
        except OSError:
            ok = False
        if not ok:
            print("  The small search model (34 MB) was not downloaded. The search works with words only.")
    print("  Done.")
    return True


# ------------------------------------------------------------------------------------ main
def main(argv: list[str] | None = None, ask: Callable[[str], str] = input) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="resolve-studio-mcp-setup", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--projects", default="", help="projects the AI may change, comma separated (for example MCP_TEST); * = all")
    ap.add_argument("--toolsets", default=",".join(DEFAULT_TOOLSETS), help=f"from: {', '.join(TOOLSETS)}; or all")
    ap.add_argument("--output-dir", default="", help="folder for renders, exports and pictures; it is made if it is not there")
    ap.add_argument("--diag", action="store_true", help="also offer slow_echo, a test of how long the app waits")
    ap.add_argument("--install-claude-desktop", action="store_true", help="add the server to the Claude desktop app (asks first, makes a backup)")
    ap.add_argument("--install-claude-code", action="store_true", help="add the server to Claude Code (asks first, makes a backup)")
    ap.add_argument("--claude-desktop-config", type=Path, help="settings file of the Claude desktop app, if the found one is wrong")
    ap.add_argument("command", nargs="?", choices=["doctor"], help="doctor: also check the extra programs")
    ap.add_argument("--install-tools", action="store_true", help="install the analysis packages in their own Python (asks first)")
    ap.add_argument("--no-probe", action="store_true", help="do not ask a running Resolve anything")
    ap.add_argument("--no-index", action="store_true", help="do not build the index")
    ap.add_argument("--json", action="store_true", help="output for programs")
    args = ap.parse_args(argv)
    if args.install_tools:
        return 0 if install_tools(Config.from_env(), ask) else 1
    unknown = [t for t in args.toolsets.split(",") if t.strip() and t.strip().lower() not in (*TOOLSETS, "all")]
    if unknown:
        ap.error(f"unknown toolset(s): {', '.join(unknown)}")
    toolsets = "all" if "all" in args.toolsets.lower() else ",".join(parse_toolsets(args.toolsets))

    bootstrap.setup_environment()
    paths = indexer.default_paths()
    report: dict[str, Any] = {"version": __version__, "checks": checks(paths)}
    if args.command == "doctor":
        report["checks"] += doctor(Config.from_env())
    if not args.no_index:
        try:
            data = indexer.build_index(paths)
            report["index"] = {
                "file": str(indexer.write_index(data)),
                "methods": data["stats"]["methods"],
                "fusion_tools": data["stats"]["fusion_tools"],
            }
        except (OSError, SyntaxError) as exc:
            report["index"] = {"error": str(exc)}
    report["verdict"] = verdict(report["checks"], None if args.no_probe else probe())
    folder = str(Path(args.output_dir).expanduser().absolute()) if args.output_dir else ""
    if folder and (args.install_claude_desktop or args.install_claude_code):
        Path(folder).mkdir(parents=True, exist_ok=True)
    command, env = server_command(), server_env(args.projects, toolsets, folder, args.diag)
    report["clients"] = client_settings(command, env)

    if args.json:
        print(json.dumps(report, indent=1, default=str, ensure_ascii=False))
    else:
        print(f"resolve-studio-mcp {__version__}\n")
        for r in report["checks"]:
            print(f"  {'ok' if r['ok'] else ('--' if r['ok'] is None else '!!')}  {r['check']:<20} {r['detail']}")
        idx = report.get("index", {})
        if idx:
            print(
                f"  ..  Index                {idx.get('error') or str(idx['methods']) + ' API methods, ' + str(idx['fusion_tools']) + ' Fusion tools'}"
            )
        v = report["verdict"]
        print(
            "\nRESULT: " + (f"READY ({v['resolve']}, project '{v['project']}')" if v["ready"] else f"NOT READY - {v['problem']}\n  Fix: {v['fix']}")
        )
        if not args.projects:
            print('\nNo project is allowed yet, so the AI can look but not change anything. Add --projects "MCP_TEST" to allow one.')
        if args.command == "doctor":
            for r in report["checks"]:
                if not r["ok"]:
                    print(f"  {r['check']}: {r['fix']}")
        elif not (args.install_claude_desktop or args.install_claude_code):
            for name, c in report["clients"].items():
                print(f"\n--- {name}: {c['where']}\n{c['text']}" + (f"\n({c['note']})" if c["note"] else ""))
            print("\nIf the file already has an mcpServers part, add only the resolve-studio entry to it. Nothing was changed by this program.")
    ok = True
    if args.install_claude_desktop:
        ok = install_claude_desktop(command, env, args.claude_desktop_config, ask) and ok
    if args.install_claude_code:
        ok = install_claude_code(command, env, ask) and ok
    if args.install_claude_desktop or args.install_claude_code:
        return 0 if ok else 1
    return 0 if report["verdict"]["ready"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
