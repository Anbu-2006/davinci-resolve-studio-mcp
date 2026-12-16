"""One writer at a time (v0.5.0 2.3, OWASP MCP09): when two apps (or one app twice) run this server, only one changes Resolve.

The lock is taken by the first server that tries to change something (a dry run counts), not by the first one that starts: the
Claude desktop app on Windows starts two copies of a server and its chat may talk to the second one (found live 2026-12-16; with
the lock taken at start-up that chat could never change anything). A server that finds another live writer refuses changes and
says which process holds the lock; it takes over by itself when that process is gone. The lock is a file with the writer's
process id.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .errors import ResolveError

FOLDER: Path | None = None  # set by the real server (use); without it (tests, other programs) nothing is locked


def alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def claim(folder: Path) -> dict[str, Any]:
    """{'role': 'writer'} for the first server; {'role': 'reader', 'writer_pid': ..., 'since': ...} for a later one."""
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "writer.lock"
    me = {"pid": os.getpid(), "since": time.strftime("%Y-%m-%d %H:%M:%S")}
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                other = json.loads(lock.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                other = {}
            if other.get("pid") == me["pid"]:
                return {"role": "writer"}
            if alive(int(other.get("pid") or 0)):
                return {"role": "reader", "writer_pid": other.get("pid"), "since": other.get("since")}
            lock.unlink(missing_ok=True)  # the old writer is gone: take over
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(me, f)
        return {"role": "writer"}
    return {"role": "reader", "writer_pid": None, "since": None}


def use(folder: Path | None) -> None:
    """The data folder whose lock this server takes at its first change."""
    global FOLDER
    FOLDER = folder


def other_writer() -> dict[str, Any] | None:
    """The other live server that holds the lock ({'pid', 'since'}), or None: free, its process gone, or this server."""
    if FOLDER is None:
        return None
    try:
        other = json.loads((FOLDER / "writer.lock").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    pid = int(other.get("pid") or 0)
    if pid == os.getpid() or not alive(pid):
        return None
    return {"pid": pid, "since": other.get("since")}


def holds() -> bool:
    """This server holds the lock."""
    try:
        return FOLDER is not None and json.loads((FOLDER / "writer.lock").read_text(encoding="utf-8")).get("pid") == os.getpid()
    except (OSError, ValueError):
        return False


def take() -> None:
    """Before a change: become the writer, or refuse and say which server is."""
    if FOLDER is None:
        return
    role = claim(FOLDER)
    if role["role"] != "writer":
        raise ResolveError(
            "READONLY",
            f"Another resolve-studio server (process {role.get('writer_pid') or '?'}, since {role.get('since') or '?'}) is changing "
            "Resolve; this one only reads.",
            "Close the other app's connection (or its chat), then repeat the same call.",
        )


def writable(readonly_setting: bool) -> bool:
    """Changes are possible: read-only is not set and no other live server holds the lock."""
    return not readonly_setting and other_writer() is None


def writer_state() -> str:
    """For status: who may change Resolve."""
    if holds():
        return "this server"
    other = other_writer()
    if other is None:
        return "free: the first change takes it"
    return f"another server (process {other['pid']}, since {other['since']})"


def release(folder: Path) -> None:
    lock = folder / "writer.lock"
    try:
        if json.loads(lock.read_text(encoding="utf-8")).get("pid") == os.getpid():
            lock.unlink()
    except (OSError, ValueError):
        pass
