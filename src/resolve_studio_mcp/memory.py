"""Memory between chats (v0.5.0 H.5): chat Claude cannot write files, so the server keeps a small memory for it.

Two scopes: user (style, brand, language, caption preset, likes) and project (brief, decisions, open to-dos, the last timeline
version, so a new chat can resume). Size-capped, entries unused for 90 days expire, and nothing that looks like a secret is
stored. Everything stays in the server's data folder on this PC.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from .errors import need

SCOPES = ("user", "project")
MAX_ENTRIES = 60
MAX_TEXT = 400
EXPIRE_DAYS = 90
SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|api[_-]?key|password|passwd|token\s*[:=]|secret\s*[:=]|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,})", re.I
)


def path(data_dir: Path, scope: str, project: str = "") -> Path:
    folder = data_dir / "memory"
    folder.mkdir(parents=True, exist_ok=True)
    if scope == "user":
        return folder / "user.json"
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", project or "no_project")[:60]
    return folder / f"project_{safe}.json"


def load(f: Path) -> list[dict[str, Any]]:
    try:
        rows = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    cut = time.time() - EXPIRE_DAYS * 86400
    return [r for r in rows if r.get("used", r.get("made", 0)) >= cut]


def save(f: Path, rows: list[dict[str, Any]]) -> None:
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[-MAX_ENTRIES:], ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def note(data_dir: Path, scope: str, text: str, key: str = "", project: str = "") -> dict[str, Any]:
    need(scope in SCOPES, "BAD_ARGUMENTS", f"scope is user or project, not '{scope}'.")
    text = " ".join(text.split())[:MAX_TEXT]
    need(len(text) >= 3, "BAD_ARGUMENTS", "The note is empty.", "Write what to remember in one line.")
    need(not SECRET.search(text), "BAD_ARGUMENTS", "This looks like a secret (a key, a password or an e-mail address): it is not stored.",
         "Leave the secret out; the person keeps it in the extension settings.")  # fmt: skip
    f = path(data_dir, scope, project)
    rows = load(f)
    key = re.sub(r"[^a-z0-9_]", "_", key.lower())[:40]
    now = time.time()
    if key:
        rows = [r for r in rows if r.get("key") != key]
    rows.append({"key": key, "text": text, "made": now, "used": now})
    save(f, rows)
    return {"stored": True, "scope": scope, "entries": len(rows[-MAX_ENTRIES:]), "key": key}


def read(data_dir: Path, scope: str, project: str = "", limit: int = 30) -> list[dict[str, Any]]:
    f = path(data_dir, scope, project)
    rows = load(f)
    now = time.time()
    for r in rows[-limit:]:
        r["used"] = now
    if rows:
        save(f, rows)
    return [{"key": r["key"], "text": r["text"], "made": time.strftime("%Y-%m-%d", time.localtime(r["made"]))} for r in rows[-limit:]]


def forget(data_dir: Path, scope: str, key: str = "", project: str = "") -> int:
    f = path(data_dir, scope, project)
    rows = load(f)
    keep = [r for r in rows if key and r.get("key") != key] if key else []
    save(f, keep)
    return len(rows) - len(keep)


def summary(data_dir: Path, project: str = "", lines: int = 10) -> list[str]:
    """For start_here: at most `lines` lines, user first."""
    out = [f"you: {r['text']}" for r in read(data_dir, "user", limit=6)]
    out += [f"project: {r['text']}" for r in read(data_dir, "project", project, limit=6)]
    return out[:lines]
