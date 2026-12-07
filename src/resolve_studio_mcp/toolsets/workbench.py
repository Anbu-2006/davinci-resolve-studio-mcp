"""workbench: what a terminal gave the builder, as safe tools for chat Claude (v0.5.0 Phase W): files in named roots.

Every path goes through paths.Roots (W.1). Reading never follows links out of a root; writing never overwrites, never goes through a
link or a hard link, and footage is read-only. There is no delete: trash moves a file into the server's trash with a manifest, and
only the person empties it (class 5).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
from fnmatch import fnmatch
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import paths
from ..engine import Ctx
from ..errors import ResolveError, need
from ..plans import PlanStop
from ..registry import tool
from .common import AsyncCtx

TEXT_TYPES = (".txt", ".srt", ".vtt", ".md", ".json", ".csv", ".yaml", ".yml", ".edl", ".xml", ".fcpxml", ".otio", ".log")
MAX_ENTRIES = 2000
WALK_SECONDS = 8.0
MAX_COPY = 2 * 2**30  # bigger copies are jobs (W.2)


def step(c: Ctx, what: str, **details: Any) -> None:
    """Before a file change: never in read-only mode, and a dry run stops here (no Resolve project needed for files)."""
    c.rt.safety.check_readonly()
    if c.planning:
        raise PlanStop(what, **details)


def entry(p: Path, base: Path) -> dict[str, Any]:
    link = paths.is_link(p)
    try:
        st = p.lstat()
    except OSError:
        return {"name": p.name, "kind": "unreadable"}
    kind = "link (not followed)" if link else ("folder" if p.is_dir() else "file")
    row: dict[str, Any] = {
        "name": str(p.relative_to(base)).replace("\\", "/"),
        "kind": kind,
        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
    }
    if kind == "file":
        row["bytes"] = st.st_size
    return row


def walk(top: Path, deadline: float, max_depth: int = 64) -> Any:
    """Files and folders under top: links and junctions are listed but never entered; stops at the time budget."""
    stack = [(top, 0)]
    while stack:
        folder, depth = stack.pop()
        try:
            children = sorted(folder.iterdir(), key=lambda x: x.name.lower())
        except OSError:
            continue
        for ch in children:
            if time.monotonic() > deadline:
                return
            yield ch, depth + 1
            if ch.is_dir() and not paths.is_link(ch) and depth + 1 < max_depth:
                stack.append((ch, depth + 1))


@tool("workbench", offline=True)
def files(
    c: Ctx,
    action: Literal["roots", "list", "search", "tree", "info", "probe", "read_text"],
    path: Annotated[str, Field(description="root:relative/path, e.g. work:testmedia/walkthrough or footage:Day1")] = "",
    pattern: Annotated[str, Field(description="search: a name pattern like *.mov or *KITCHEN*")] = "*",
    depth: Annotated[int, Field(ge=1, le=6)] = 2,
    limit: Annotated[int, Field(ge=1, le=500)] = 100,
    cursor: int = 0,
    max_chars: Annotated[int, Field(ge=100, le=40_000)] = 20_000,
) -> dict[str, Any]:
    """Files in the named roots (footage, work, outputs, scratch, delivery): list a folder, search by name, show a tree, file info,
    media facts (ffprobe: size, rotation, HDR, frame rate, VFR), or read a text file (SRT, JSON, CSV ...). Never changes anything."""
    roots = c.rt.config.roots()
    if action == "roots" or not path:
        return {"roots": roots.describe(), "note": "Write paths as root:relative/path. Roots are set by the person in the extension settings."}
    target = roots.read(path)
    base = target if target.is_dir() else target.parent
    if action == "list":
        need(target.is_dir(), "BAD_ARGUMENTS", f"{path} is a file.", "Use action=info or probe.")
        rows = [entry(p, target) for p in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:MAX_ENTRIES]]
        page = rows[cursor : cursor + limit]
        return {"path": path, "items": page, "total": len(rows), **({"next_cursor": cursor + limit} if cursor + limit < len(rows) else {})}
    if action in ("search", "tree"):
        need(target.is_dir(), "BAD_ARGUMENTS", f"{path} is a file.")
        deadline, found, cut = time.monotonic() + WALK_SECONDS, [], False
        for p, _depth in walk(target, deadline, depth if action == "tree" else 64):
            if action == "search" and not fnmatch(p.name.lower(), pattern.lower()):
                continue
            found.append(entry(p, base))
            if len(found) >= MAX_ENTRIES:
                cut = True
                break
        cut = cut or time.monotonic() > deadline
        page = found[cursor : cursor + limit]
        out: dict[str, Any] = {"path": path, "items": page, "total": len(found)}
        if cursor + limit < len(found):
            out["next_cursor"] = cursor + limit
        if cut:
            out["note"] = "Stopped at the time or size budget: search a smaller folder."
        return out
    need(target.is_file(), "BAD_ARGUMENTS", f"{path} is a folder.", "Use action=list.")
    if action == "info":
        st = target.stat()
        return {
            "path": path,
            "bytes": st.st_size,
            "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
            "suffix": target.suffix.lower(),
        }
    if action == "probe":
        from .ingest import probe

        facts = probe(target)
        facts["file"] = path
        return facts
    need(target.suffix.lower() in TEXT_TYPES, "BAD_ARGUMENTS", f"{target.suffix} is not a text file I read.", f"Text files: {', '.join(TEXT_TYPES)}.")
    raw = target.read_bytes()[: max_chars * 4]
    text = raw.decode("utf-8-sig", errors="replace")[:max_chars]
    return {"path": path, "text": text, "chars": len(text), "complete": len(text) < max_chars and len(raw) == target.stat().st_size}


@tool("workbench", write=True, offline=True)
def files_change(
    c: Ctx,
    action: Literal["copy", "move", "rename", "mkdir", "write_text", "trash"],
    path: Annotated[str, Field(description="root:relative/path of the file or folder")],
    to: Annotated[str, Field(description="copy, move: root:relative/path of the new file; rename: the new name only")] = "",
    text: Annotated[str, Field(max_length=1_000_000, description="write_text: the content (UTF-8)")] = "",
    on_conflict: Literal["rename", "refuse"] = "rename",
) -> dict[str, Any]:
    """Change files in the work, outputs, scratch or delivery roots: copy (also from footage), move, rename, make a folder, write a text
    file, or move a file to the trash. Footage is never changed, nothing is overwritten, and nothing is deleted."""
    roots = c.rt.config.roots()

    def dest(raw: str) -> Path:
        try:
            target, _ = roots.write(raw)
            return target
        except ResolveError as e:
            if e.code == "BAD_ARGUMENTS" and "already exists" in e.message and on_conflict == "rename":
                target, _ = roots.write(raw, overwrite=True)
                return paths.free_name(target)
            raise

    if action == "mkdir":
        root_name, _, rel = path.partition(":")
        need(rel, "BAD_ARGUMENTS", "Give root:folder/path.")
        parts = paths.check_parts(rel)
        step(c, "files_change mkdir", path=path)
        made, here = [], f"{root_name}:"
        for p in parts:
            here = f"{here}{'/' if here[-1] != ':' else ''}{p}"
            try:
                roots.read(here)
            except ResolveError:
                target, _ = roots.write(here)
                target.mkdir()
                made.append(here)
        return {"path": path, "made": made, "verify": "verified" if roots.read(path).is_dir() else "mismatch"}
    if action == "write_text":
        need(Path(path).suffix.lower() in TEXT_TYPES, "BAD_ARGUMENTS", "write_text writes text files only.", f"Use one of: {', '.join(TEXT_TYPES)}.")
        target = dest(path)
        step(c, "files_change write_text", path=path, chars=len(text))
        paths.write_bytes(target, text.encode("utf-8"))
        return {
            "file": str(target),
            "bytes": target.stat().st_size,
            "verify": "verified" if target.read_text(encoding="utf-8") == text else "mismatch",
        }
    source = roots.read(path)
    if action == "copy":
        need(to, "BAD_ARGUMENTS", "copy needs to.")
        need(source.is_file(), "BAD_ARGUMENTS", "copy copies one file.")
        need(
            source.stat().st_size <= MAX_COPY,
            "BAD_ARGUMENTS",
            "The file is too big for a direct copy.",
            "Large copies run as a job (media_tool, Phase W.3).",
        )
        target = dest(to)
        step(c, "files_change copy", path=path, to=to)
        tmp = target.with_name(target.name + ".tmp")
        shutil.copy2(source, tmp)
        os.replace(tmp, target)
        same = target.stat().st_size == source.stat().st_size
        return {"file": str(target), "bytes": target.stat().st_size, "verify": "verified" if same else "mismatch"}
    writable = {r.name for rs in roots.roots.values() for r in rs if r.writable}
    owner = next((r for rs in roots.roots.values() for r in rs if paths.inside(source, r.path)), None)
    need(owner is not None and owner.name in writable, "PATH_NOT_ALLOWED", f"{path} is in a read-only root.", "Copy it to work: first.")
    if action == "rename":
        need(to and "/" not in to and "\\" not in to, "BAD_ARGUMENTS", "rename takes a new name only.")
        root_name, _, rel = path.partition(":")
        new = f"{root_name}:{'/'.join([*paths.check_parts(rel)[:-1], to])}" if rel else to
        target = dest(new)
        step(c, "files_change rename", path=path, to=to)
        os.replace(source, target)
        return {"file": str(target), "verify": "verified" if target.exists() and not source.exists() else "mismatch"}
    if action == "move":
        need(to, "BAD_ARGUMENTS", "move needs to.")
        target = dest(to)
        step(c, "files_change move", path=path, to=to)
        shutil.move(str(source), str(target))
        return {"file": str(target), "verify": "verified" if target.exists() and not source.exists() else "mismatch"}
    # trash
    bin_ = c.rt.config.data_dir / "trash" / time.strftime("%Y%m%d-%H%M%S")
    step(c, "files_change trash", path=path)
    bin_.mkdir(parents=True, exist_ok=True)
    kept = paths.free_name(bin_ / source.name)
    shutil.move(str(source), str(kept))
    with (c.rt.config.data_dir / "trash" / "manifest.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "from": path, "kept_as": str(kept)}) + "\n")
    return {
        "trashed": path,
        "kept_as": str(kept),
        "note": "Only the person empties the trash.",
        "verify": "verified" if kept.exists() and not source.exists() else "mismatch",
    }


SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{20,}|(?i:(api[_-]?key|token|secret|password)\s*[=:]\s*)\S+)")


@tool("workbench", write=True, tokenless=True, offline=True)
async def jobs(
    a: AsyncCtx,
    action: Literal["list", "get", "wait", "log", "cancel", "retry", "recent"],
    job: Annotated[str, Field(description="Job id, like tr-0007")] = "",
    seconds: Annotated[float, Field(ge=0, le=20, description="wait: at most 20 s; returns early when the job changes")] = 20,
    lines: Annotated[int, Field(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    """Long jobs (transcription, proxies, renders of files, downloads) in the background worker: list them, get one, wait up to 20 s,
    read the last lines of its log, cancel or retry it, or see what happened to your last calls after a time-out (recent)."""
    q = a.rt.jobq
    if action == "list":
        return {"jobs": q.list(20), "worker_running": q.worker_alive()}
    if action == "recent":
        return {
            "jobs": q.list(10),
            "changes": a.rt.journal.recent(10),
            "note": "After a call was cut off, check here before you run a change again: a change listed here already happened.",
        }
    need(job, "BAD_ARGUMENTS", f"{action} needs job.", "List the jobs with action=list.")
    if action == "get":
        return {"job": q.get(job)}
    if action == "wait":
        j = await asyncio.to_thread(q.wait, job, seconds)
        return {"job": j, "next": "jobs action=wait again" if j["state"] in ("queued", "waiting_resources", "running") else None}
    if action == "log":
        rows = [SECRET.sub("[hidden]", x)[:400] for x in q.log(job, lines)]
        return {"job": job, "lines": rows}
    if action == "cancel":
        return {"job": q.cancel(job), "verify": "verified" if q.get(job)["state"] in ("cancelled", "running") else "mismatch"}
    new = q.retry(job)
    return {"job": q.get(new), "retry_of": job}
