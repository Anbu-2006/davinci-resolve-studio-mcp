"""The kill switch (R20, v0.5.0 W.6): stop_all from the AI, or tripping by itself, sets a STOPPED file that survives a restart.

While it is set the server is read-only, every job is cancelled, every work session is ended and every confirm_token is void. Only the
person re-arms it, at the PC:   python -m resolve_studio_mcp.killswitch resume    (or delete the STOPPED file the status names).
It trips by itself after 5 path or recipe refusals within 2 minutes, or when the output disk has less than 5 GB free.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

REFUSALS = 5
WINDOW_S = 120.0
MIN_FREE_GB = 5.0


def flag(data_dir: Path) -> Path:
    return data_dir / "STOPPED"


def stopped(data_dir: Path) -> dict[str, Any] | None:
    f = flag(data_dir)
    if not f.is_file():
        return None
    try:
        return dict(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {"reason": "unknown", "since": "?"}


def trip(rt: Any, reason: str, by: str) -> dict[str, Any]:
    """Stop everything now. Never needs an approval; only the person undoes it."""
    data_dir = rt.config.data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    record = {"reason": reason[:300], "by": by, "since": time.strftime("%Y-%m-%d %H:%M:%S")}
    flag(data_dir).write_text(json.dumps(record), encoding="utf-8")
    rt.config.readonly = True
    cancelled = rt.jobq.cancel_all()
    ended = 0
    for s in rt.sessions.active():
        s.close(f"stopped: {reason[:80]}")
        ended += 1
    approvals_voided = rt.broker.void_all() if getattr(rt, "broker", None) else 0
    with rt.tokens._lock:  # every confirm_token is void
        voided = len(rt.tokens._claims)
        rt.tokens._claims.clear()
    rt.safety.audit(
        event="stop_all", **record, jobs_cancelled=cancelled, sessions_ended=ended, tokens_voided=voided, approvals_voided=approvals_voided
    )
    return {
        **record,
        "jobs_cancelled": cancelled,
        "sessions_ended": ended,
        "tokens_voided": voided,
        "approvals_voided": approvals_voided,
        "read_only": True,
    }


def note_refusal(rt: Any, code: str) -> None:
    """Path and recipe refusals: 5 within 2 minutes trip the switch (something is probing the edges)."""
    if code != "PATH_NOT_ALLOWED" or stopped(rt.config.data_dir):
        return
    now = time.monotonic()
    rt.refusals = [t for t in getattr(rt, "refusals", []) if now - t < WINDOW_S] + [now]
    if len(rt.refusals) >= REFUSALS:
        trip(rt, f"{len(rt.refusals)} path refusals within {int(WINDOW_S)} s", "the server itself")


def check_disk(rt: Any) -> None:
    free = shutil.disk_usage(rt.config.output_dir if rt.config.output_dir.exists() else Path.home()).free / 2**30
    if free < MIN_FREE_GB and not stopped(rt.config.data_dir):
        trip(rt, f"only {free:.1f} GB free on the output disk", "the server itself")


def resume(data_dir: Path) -> bool:
    f = flag(data_dir)
    if f.is_file():
        f.unlink()
        return True
    return False


if __name__ == "__main__":
    from .config import Config

    if len(sys.argv) > 1 and sys.argv[1] == "resume":
        done = resume(Config.from_env().data_dir)
        print("re-armed: restart Claude Desktop (or the server) to leave read-only mode" if done else "it was not stopped")
