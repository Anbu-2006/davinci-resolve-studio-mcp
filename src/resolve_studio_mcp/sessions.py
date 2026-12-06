"""Work sessions: the person agrees once, then harmless changes on named work timelines run in one call each.

A session belongs to one project and to timelines that are only for work: "RSMCP..." scratch timelines and "<name> AI v<N>" copies. It never covers
deletions, settings, renders, installs, keys or clicks. Every change is written down. The session ends by itself if anybody else changes one of its
timelines or compositions.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ResolveError, need
from .handles import uid
from .versions import diff, fingerprint, structure

WORK_NAME = re.compile(r"^RSMCP[ _].+|.+ AI v\d+$")
MAX_OPS, MAX_MINUTES = 500, 120


def comp_print(comp: Any) -> Any:
    """Small description of a Fusion composition: its tools, what they are, and what is connected to their main inputs."""
    out = []
    raw = comp.GetToolList(False) or {}
    for t in raw.values() if isinstance(raw, dict) else raw:
        a = t.GetAttrs() or {}
        links = []
        for name in ("Input", "Background", "Foreground", "EffectMask"):
            inp = t[name] if name in INPUTS.get(str(a.get("TOOLS_RegID")), ("Input", "EffectMask")) else None
            src = inp.GetConnectedOutput() if inp is not None else None
            links.append((src.GetTool().GetAttrs() or {}).get("TOOLS_Name") if src else None)
        out.append((a.get("TOOLS_Name"), a.get("TOOLS_RegID"), a.get("TOOLB_PassThrough"), links))
    return sorted(out, key=str)


INPUTS = {
    "Merge": ("Background", "Foreground", "EffectMask"),
    "TextPlus": ("EffectMask",),
    "Background": ("EffectMask",),
    "MediaIn": (),
    "BezierSpline": (),
    "XYPath": (),
    "PolyPath": (),
}


@dataclass
class Session:
    id: str
    project: str  # unique id
    timelines: dict[str, str]  # unique id -> name
    max_ops: int
    ends: float
    every: int
    folder: Path
    allow: tuple[str, ...] = ("additive", "reversible")
    ops: int = 0
    prints: dict[str, Any] = field(default_factory=dict)  # timeline -> fingerprint after our last change
    comps: dict[str, Any] = field(default_factory=dict)  # fc handle -> fingerprint
    start: dict[str, Any] = field(default_factory=dict)  # timeline -> structure at the beginning
    closed: str = ""

    @property
    def journal(self) -> Path:
        return self.folder / f"{self.id}.jsonl"

    def write(self, **row: Any) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with self.journal.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **row}, default=str, ensure_ascii=False) + "\n")

    def close(self, why: str) -> None:
        if not self.closed:
            self.closed = why
            self.write(event="end", why=why, ops=self.ops)

    def usable(self) -> None:
        need(not self.closed, "SESSION_ENDED", f"This work session has ended: {self.closed}.")
        if time.time() > self.ends:
            self.close("its time is over")
            need(False, "SESSION_ENDED", "The time of this work session is over.")
        if self.ops >= self.max_ops:
            self.close("all its changes are used up")
            need(False, "SESSION_ENDED", f"This work session allowed {self.max_ops} changes, and they are used up.")

    # ------------------------------------------------------------ on the worker thread
    def before(self, c: Any) -> None:
        """Nobody else may have changed the project or the timeline since our last change."""
        if uid(c.project) != self.project:
            self.broken("another project is open")
        key = uid(c.pinned) or ""
        if key not in self.timelines:
            raise ResolveError(
                "WRONG_TIMELINE",
                f"The work session does not cover the timeline '{c.pinned.GetName()}'.",
                "Use one of its timelines, or make this change with a dry run.",
            )
        now = json.dumps(fingerprint(c.pinned), default=str)
        if key in self.prints and self.prints[key] != now:
            self.broken(f"the timeline '{self.timelines[key]}' was changed from outside")

    def broken(self, why: str) -> None:
        self.close(why)
        raise ResolveError("PLAN_MISMATCH", f"The work session has ended, because {why}.", "Look at the timeline again and start a new session.")

    def comp(self, handle: str, comp: Any) -> None:
        if handle in self.comps and self.comps[handle] != json.dumps(comp_print(comp), default=str):
            self.broken("a Fusion composition was changed from outside")

    def after(self, c: Any, tool: str, args: dict[str, Any], result: Any, snapshot: str | None) -> None:
        self.ops += 1
        key = uid(c.pinned) or ""
        self.prints[key] = json.dumps(fingerprint(c.pinned), default=str)
        for handle, comp in c.comps.items():
            try:
                self.comps[handle] = json.dumps(comp_print(comp), default=str)
            except Exception:  # noqa: BLE001 - its clip was taken back
                self.comps.pop(handle, None)
        undo = result.get("undo") if isinstance(result, dict) else None
        self.write(
            event="op",
            n=self.ops,
            tool=tool,
            args={k: str(v)[:400] for k, v in args.items()},
            timeline=self.timelines[key],
            undo=undo,
            snapshot=snapshot,
        )

    def report(self, c: Any) -> dict[str, Any]:
        from .handles import timelines

        now = {uid(t): structure(t) for t in timelines(c.project) if uid(t) in self.timelines}
        return {self.timelines[k]: diff(v, now[k]) if k in now else ["the timeline no longer exists"] for k, v in self.start.items()}


class Sessions:
    def __init__(self, folder: Path) -> None:
        self.folder, self._all = folder, {}

    def open(self, project: str, timelines: dict[str, Any], max_ops: int, ttl_min: float, every: int) -> Session:
        s = Session(
            "ws-" + secrets.token_hex(6),
            project,
            {k: t.GetName() for k, t in timelines.items()},
            min(max_ops, MAX_OPS),
            time.time() + 60 * min(ttl_min, MAX_MINUTES),
            max(1, every),
            self.folder,
        )
        for k, t in timelines.items():
            s.prints[k], s.start[k] = json.dumps(fingerprint(t), default=str), structure(t)
        self._all[s.id] = s
        s.write(event="begin", timelines=s.timelines, max_ops=s.max_ops, minutes=ttl_min)
        return s

    def get(self, session_id: str) -> Session:
        found = self._all.get(session_id)
        if found is None:
            raise ResolveError("SESSION_ENDED", f"There is no work session '{session_id}'.", "Start one with begin_work_session.")
        return found

    def active(self) -> list[Session]:
        return [s for s in self._all.values() if not s.closed and time.time() < s.ends]
