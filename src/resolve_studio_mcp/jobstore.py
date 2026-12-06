"""One folder per edit job. Everything is written to files at once, so that a job can go on after a crash.

<output>/edit_jobs/<job>/ brief.json, state.json, analysis/, plan_v<N>.json, qa_v<N>.json, frames/, renders/, report.md
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

from .config import Config
from .errors import ResolveError, need


def media_hash(path: Path) -> str:
    """Size, and the first and last megabyte: changes whenever the file changes, and is fast for large files."""
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with path.open("rb") as f:
        h.update(f.read(1 << 20))
        f.seek(max(0, size - (1 << 20)))
        h.update(f.read(1 << 20))
    return h.hexdigest()[:24]


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class Job:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.id = folder.name

    # ------------------------------------------------------------ files
    def path(self, name: str) -> Path:
        p = self.folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def write(self, name: str, data: Any) -> Path:
        p = self.path(name)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        tmp.replace(p)  # never a half-written file
        return p

    def read(self, name: str) -> Any:
        p = self.folder / name
        if not p.is_file():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ResolveError("CALL_FAILED", f"{p} is damaged: {exc}", "Correct or delete this file.") from exc

    # ------------------------------------------------------------ state
    @property
    def state(self) -> dict[str, Any]:
        return self.read("state.json") or {}

    def update(self, **values: Any) -> dict[str, Any]:
        state = {**self.state, **values}
        self.write("state.json", state)
        return state

    def log(self, action: str, **facts: Any) -> None:
        rows = self.state.get("log", [])
        self.update(log=[*rows, {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "action": action, **facts}][-300:])

    @property
    def brief(self) -> dict[str, Any]:
        return need(self.read("brief.json"), "NOT_FOUND", f"The job {self.id} has no brief.", "Use brief action=create.")

    @property
    def version(self) -> int:
        return int(self.state.get("plan_version", 0))

    def plan(self, version: int | None = None) -> dict[str, Any]:
        n = version or self.version
        return need(self.read(f"plan_v{n}.json"), "NOT_FOUND", f"The job {self.id} has no plan {n or ''}.", "Use edit_job action=plan.")

    def qa(self, version: int) -> dict[str, Any] | None:
        data = self.read(f"qa_v{version}.json")
        return data if isinstance(data, dict) else None

    def history(self) -> list[dict[str, Any]]:
        """One entry per checked version, oldest first. Versions before a new strategy do not count."""
        first = int(self.state.get("first_version", 1))
        return [q for n in range(first, self.version + 1) if (q := self.qa(n)) is not None]

    # ------------------------------------------------------------ the three checkpoints
    def approve(self, what: str, content: Any, user_said: str, asked: str) -> None:
        """asked: 'in the app', or 'in a window on the computer'. Always by the server, never by the AI."""
        rows = {
            **self.state.get("approvals", {}),
            what: {"digest": digest(content), "user_said": user_said, "asked": asked, "time": time.strftime("%Y-%m-%d %H:%M:%S")},
        }
        self.update(approvals=rows)
        self.log(f"approved {what}", asked=asked)

    def approved(self, what: str, content: Any) -> bool:
        row = self.state.get("approvals", {}).get(what)
        return bool(row) and row["digest"] == digest(content)

    def minutes(self) -> float:
        """Time since the brief was approved."""
        return (time.time() - float(self.state.get("clock", time.time()))) / 60


def root(config: Config) -> Path:
    return config.subdir("edit_jobs")


def create(config: Config, name: str, brief: dict[str, Any]) -> Job:
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")[:40] or "edit"
    folder, n = root(config) / base, 1
    while folder.exists():
        n += 1
        folder = root(config) / f"{base}-{n}"
    folder.mkdir(parents=True)
    job = Job(folder)
    job.write("brief.json", brief)
    job.update(id=job.id, created=time.strftime("%Y-%m-%d %H:%M:%S"), approvals={}, plan_version=0, renders=0, timelines={})
    return job


def get(config: Config, job_id: str) -> Job:
    need(re.fullmatch(r"[A-Za-z0-9_-]{1,60}", job_id), "BAD_ARGUMENTS", "job is the id that brief action=create gave.")
    folder = root(config) / job_id
    need((folder / "state.json").is_file(), "NOT_FOUND", f"There is no job '{job_id}'.", "List them with brief action=list.")
    return Job(folder)


def listing(config: Config) -> list[dict[str, Any]]:
    out = []
    for f in sorted(root(config).glob("*/state.json"), key=lambda p: -p.stat().st_mtime):
        s = Job(f.parent).state
        out.append(
            {"job": f.parent.name, "created": s.get("created"), "plan_version": s.get("plan_version"), "approved": sorted(s.get("approvals", {}))}
        )
    return out


def patch(plan: dict[str, Any], changes: list[dict[str, Any]]) -> dict[str, Any]:
    """Change a plan: [{op: set|remove|add, path: 'clips/3/src_out' or 'clips/#intro/src_out', value}]. '#id' finds an entry by its id."""
    out: dict[str, Any] = json.loads(json.dumps(plan))
    for n, ch in enumerate(changes):
        parts = [p for p in str(ch.get("path", "")).split("/") if p]
        need(parts and ch.get("op") in ("set", "remove", "add"), "BAD_ARGUMENTS", f"Change {n + 1} needs op (set, remove, add) and path.")

        def step(node: Any, part: str, n: int = n) -> Any:
            if isinstance(node, list):
                if part.startswith("#"):
                    k = next((k for k, x in enumerate(node) if isinstance(x, dict) and x.get("id") == part[1:]), None)
                    return need(k is not None, "NOT_FOUND", f"Change {n + 1}: there is no entry with the id '{part[1:]}'.") and k
                need(re.fullmatch(r"-?\d+", part) and -len(node) <= int(part) < len(node), "NOT_FOUND", f"Change {n + 1}: there is no entry {part}.")
                return int(part)
            return part

        node: Any = out
        for p in parts[:-1]:
            key = step(node, p)
            need(isinstance(node, list) or (isinstance(node, dict) and key in node), "NOT_FOUND", f"Change {n + 1}: there is no '{p}' in the plan.")
            node = node[key]
        need(isinstance(node, (dict, list)), "BAD_ARGUMENTS", f"Change {n + 1}: the path goes too deep.")
        last = parts[-1]
        if ch["op"] == "add" and isinstance(node, dict) and isinstance(node.get(last), list):
            node[last].append(ch.get("value"))
        elif ch["op"] == "add" and isinstance(node, list):
            node.insert(len(node) if last == "end" else step(node, last), ch.get("value"))
        elif ch["op"] == "remove":
            key = step(node, last)
            need(isinstance(node, list) or key in node, "NOT_FOUND", f"Change {n + 1}: there is no '{last}'.")
            del node[key]
        else:
            node[step(node, last)] = ch.get("value")
    return out
