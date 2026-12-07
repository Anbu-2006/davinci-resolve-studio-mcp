"""One writer at a time (v0.5.0 2.3, OWASP MCP09): when the Claude desktop app and Claude Code both start this server, the first one
may change things and every later one runs read-only and says so in status. The lock is a file with the writer's process id; a
lock whose process is gone is taken over.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any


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


def release(folder: Path) -> None:
    lock = folder / "writer.lock"
    try:
        if json.loads(lock.read_text(encoding="utf-8")).get("pid") == os.getpid():
            lock.unlink()
    except (OSError, ValueError):
        pass
