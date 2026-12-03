"""Starts the resolve-studio MCP server, for the Claude Code plugin and for the extension of the Claude desktop app (.mcpb).

1. Finds a 64-bit Python 3.10 to 3.12 that Windows knows (Resolve itself uses these); otherwise uses the Python that runs this file.
2. Makes an environment of its own in a data folder and installs the server into it (once per version, and again when its files change).
3. Starts the server. Everything except the server's own answers goes to stderr.

Only the Python standard library is used.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp"


def say(text: str) -> None:
    print(f"resolve-studio: {text}", file=sys.stderr, flush=True)


def registered() -> str | None:
    """The newest fitting Python in the Windows registry."""
    if platform.system() != "Windows":
        return None
    import winreg

    for version in ("3.12", "3.11", "3.10"):
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Python\PythonCore\{version}\InstallPath") as key:
                    exe = Path(winreg.QueryValue(key, None)) / "python.exe"
            except OSError:
                continue
            if exe.is_file():
                return str(exe)
    return None


def data_folder() -> Path:
    own = os.environ.get("CLAUDE_PLUGIN_DATA", "")
    if own and not own.startswith("${"):
        return Path(own)
    if (HERE / "manifest.json").is_file():  # the extension of the Claude desktop app
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        return Path(base) / "resolve-studio-mcp" / "app"
    return Path(tempfile.gettempdir()) / "resolve-studio-plugin"


def wanted(source: str = "") -> str:
    """The version, and for a folder on this computer also a mark of its files: a new build is then installed."""
    packed = HERE / "manifest.json"
    version = json.loads((packed if packed.is_file() else HERE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    folder = Path(source)
    if source.startswith("git+") or not source or not folder.is_dir():
        return version
    mark = hashlib.sha256()
    for f in sorted((folder / "src").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            mark.update(f.relative_to(folder).as_posix().encode() + f.read_bytes())
    return f"{version}+{mark.hexdigest()[:12]}"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, stdout=sys.stderr)


def prepare(folder: Path, version: str) -> Path:
    """The Python of the server's own environment."""
    venv = folder / "server"
    python = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    stamp = venv / "installed.txt"
    if python.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == version:
        return python
    base = registered() or sys.executable
    if base == sys.executable:
        say("no Python from python.org was found; using the Python of uv. If Resolve does not answer, install Python 3.12 for all users.")
    say("first start: installing (about 20 seconds)")
    uv = shutil.which("uv")
    folder.mkdir(parents=True, exist_ok=True)
    if not python.is_file():
        run([uv, "venv", "--python", base, str(venv)] if uv else [base, "-m", "venv", str(venv)])
    source = os.environ.get("RESOLVE_STUDIO_PLUGIN_SOURCE", SOURCE)
    get = ["--upgrade", f"resolve-studio-mcp @ {source}" if source.startswith("git+") else source]
    again = ["--reinstall-package", "resolve-studio-mcp"] if uv else ["--force-reinstall"]
    run([uv, "pip", "install", "--python", str(python), *again, *get] if uv else [str(python), "-m", "pip", "install", "--quiet", *again, *get])
    stamp.write_text(version, encoding="utf-8")
    return python


def main() -> int:
    try:
        python = prepare(data_folder(), wanted(os.environ.get("RESOLVE_STUDIO_PLUGIN_SOURCE", SOURCE)))
    except (OSError, subprocess.CalledProcessError) as exc:
        say(f"could not be installed: {exc}. Check the internet connection, then start Claude Code again.")
        return 1
    env = {**os.environ, "PYTHONUTF8": "1"}
    env.setdefault("RESOLVE_STUDIO_MCP_TOOLS_VENV", str(data_folder() / "tools-venv"))
    return subprocess.run([str(python), "-m", "resolve_studio_mcp.server", *sys.argv[1:]], env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
