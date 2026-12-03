"""Process start-up: Resolve scripting environment, Python check, logging that never touches stdout."""

from __future__ import annotations

import logging
import logging.handlers
import os
import platform
import struct
import sys
from pathlib import Path

from .indexer import default_paths

log = logging.getLogger("resolve_studio_mcp")


def python_problem(version: tuple[int, int] | None = None, bits: int | None = None) -> str | None:
    """None if this Python fits Resolve's scripting library, otherwise the reason."""
    v = version or sys.version_info[:2]
    b = bits or struct.calcsize("P") * 8
    if b != 64:
        return f"Python is {b}-bit; a 64-bit Python is needed."
    if not (3, 10) <= tuple(v) <= (3, 12):
        return f"Python {v[0]}.{v[1]} is not supported; use 3.10, 3.11 or 3.12."
    return None


def other_python(base: str | None = None) -> str | None:
    """A Python that Windows knows and that is not the one running here. Resolve's library may load it, too, and two Pythons in one program
    can crash it. None if there is no such Python."""
    if platform.system() != "Windows":
        return None
    import winreg

    here = Path(base or sys.base_prefix).resolve()
    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for version in ("3.12", "3.11", "3.10"):
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Python\PythonCore\{version}\InstallPath") as key:
                    folder = Path(winreg.QueryValue(key, None))
            except OSError:
                continue
            if (folder / "python.exe").is_file():
                found.append(folder.resolve())
    return str(found[0]) if found and here not in found else None


def setup_environment() -> dict[str, str]:
    """Fill in RESOLVE_SCRIPT_API, RESOLVE_SCRIPT_LIB and sys.path if the user has not set them."""
    paths = default_paths()
    os.environ.setdefault("RESOLVE_SCRIPT_API", str(paths["scripting"]))
    os.environ.setdefault("RESOLVE_SCRIPT_LIB", str(paths["lib"]))
    modules = str(Path(os.environ["RESOLVE_SCRIPT_API"]) / "Modules")
    if modules not in sys.path:
        sys.path.append(modules)
    return {
        "RESOLVE_SCRIPT_API": os.environ["RESOLVE_SCRIPT_API"],
        "RESOLVE_SCRIPT_LIB": os.environ["RESOLVE_SCRIPT_LIB"],
        "modules": modules,
        "platform": platform.platform(),
    }


def setup_logging(log_dir: Path, level: int = logging.INFO) -> Path:
    """Everything goes to stderr and to a rotating file; stdout stays free for MCP messages."""
    log_dir.mkdir(parents=True, exist_ok=True)
    for old in sorted(log_dir.glob("server-*.log*"), key=lambda f: f.stat().st_mtime)[:-12]:
        try:
            old.unlink()
        except OSError:
            pass
    path = log_dir / f"server-{os.getpid()}.log"  # one file per process: two servers must not rotate the same file
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    err = logging.StreamHandler(sys.stderr)
    err.setLevel(logging.WARNING)
    file = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8", delay=True)
    for h in (err, file):
        h.setFormatter(fmt)
        root.addHandler(h)
    root.setLevel(level)
    logging.getLogger("mcp.server.lowlevel.server").setLevel(logging.WARNING)
    return path
