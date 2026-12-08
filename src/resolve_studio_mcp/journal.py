"""The server's journal (v0.5.0 2.3): kept in SQLite under the data folder, so a new chat or a server restart loses nothing.

First table: idempotency. A changing call with an idempotency_key stores its answer; a retry with the same key and the same
arguments gets that answer back (replayed) and does NOT act again (R35). That is how an AI recovers after a client cut a call off
at 60 s while the server finished it. Work sessions, jobs and approvals join this journal in Phase W.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

KEEP_SECONDS = 24 * 3600


def args_hash(tool: str, args: dict[str, Any]) -> str:
    keep = {k: v for k, v in args.items() if k not in ("dry_run", "confirm_token", "idempotency_key", "response_format")}
    return hashlib.sha256(json.dumps([tool, keep], sort_keys=True, default=str).encode("utf-8")).hexdigest()


class Journal:
    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "journal.sqlite3"
        self.lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._writes = 0
        self._pruned = 0.0
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS replies (key TEXT PRIMARY KEY, tool TEXT, args TEXT, at REAL, answer TEXT, error INTEGER)")

    def _db(self) -> sqlite3.Connection:
        """ONE connection for the server's life (used under self.lock): a new connection per call left the write-ahead log growing
        (the soak, GAP 34). `with db:` commits each change at once (Windows may kill the server 300 ms after stdin closes)."""
        if self._conn is None:
            self._conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def _tidy(self, db: sqlite3.Connection) -> None:
        self._writes += 1
        if self._writes % 200 == 0:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # keep the log file small

    def close(self) -> None:
        with self.lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def reply(self, key: str, tool: str, args: dict[str, Any]) -> tuple[str, bool] | str | None:
        """(answer text, error) when this key already acted with these arguments; 'other' when it acted on something else; else None."""
        with self.lock, self._db() as db:
            if time.time() - self._pruned > 60:
                db.execute("DELETE FROM replies WHERE at < ?", (time.time() - KEEP_SECONDS,))
                self._pruned = time.time()
            row = db.execute("SELECT tool, args, answer, error FROM replies WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        if row[0] != tool or row[1] != args_hash(tool, args):
            return "other"
        return row[2], bool(row[3])

    def keep(self, key: str, tool: str, args: dict[str, Any], answer: str, error: bool) -> None:
        with self.lock, self._db() as db:
            db.execute(
                "INSERT OR REPLACE INTO replies VALUES (?, ?, ?, ?, ?, ?)", (key, tool, args_hash(tool, args), time.time(), answer, int(error))
            )
        with self.lock:
            self._tidy(self._db())

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.lock, self._db() as db:
            rows = db.execute("SELECT key, tool, at, error FROM replies ORDER BY at DESC LIMIT ?", (limit,)).fetchall()
        return [
            {"idempotency_key": k, "tool": t, "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(a)), "failed": bool(e)} for k, t, a, e in rows
        ]
