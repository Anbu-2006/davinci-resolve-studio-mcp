"""core: work sessions. The person agrees once; then harmless changes on work timelines run in one call each."""

from __future__ import annotations

import json
import re
import time
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import instance
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import timelines as all_timelines
from ..handles import uid
from ..registry import load_all, tool
from ..sessions import WORK_NAME, Session
from .common import AsyncCtx


def next_name(c: Ctx, base: str, pattern: str) -> str:
    """The first free name 'base 1', 'base 2', ... (pattern with {n})."""
    have = {t.GetName() for t in all_timelines(c.project)}
    n = 1
    while pattern.format(base=base, n=n) in have:
        n += 1
    return pattern.format(base=base, n=n)


@tool("core", write=True, tokenless=True, timeout=240)
async def begin_work_session(
    a: AsyncCtx,
    timelines: Annotated[
        list[str], Field(description="Handles (tl:...). scratch: RSMCP timelines, or empty = make a new one. variant: timelines to copy first")
    ] = [],  # noqa: B006
    scope: Annotated[
        Literal["scratch", "variant"], Field(description="variant: work on a new copy '<name> AI v<N>', the original stays as it is")
    ] = "variant",
    max_ops: Annotated[int, Field(ge=1, le=500)] = 200,
    ttl_min: Annotated[int, Field(ge=1, le=120, description="Minutes")] = 30,
    snapshot_every: Annotated[int, Field(ge=1, le=100, description="A safety copy of the timeline every N changes")] = 10,
) -> dict[str, Any]:
    """Start a work session: titles, Fusion graphics, keyframes and animation in one call each, without a dry run for every small step. The
    server asks the user once. Give the session id to the tools as session=... It works only on scratch timelines (RSMCP...) or on new copies
    ('<name> AI v<N>') of the test project. Deleting, rendering, settings, installs, keys and clicks still need a dry run."""
    cfg = a.config
    need(not cfg.readonly, "READONLY", "The server is in read-only mode.")
    instance.take()  # one writer: a work session changes things
    need(timelines or scope == "scratch", "BAD_ARGUMENTS", "scope=variant needs the handles of the timelines to copy.")

    def look(c: Ctx) -> dict[str, Any]:
        name = need(c.project_name(), "NO_PROJECT", "No project is open in Resolve.")
        c.rt.safety.check_project(name)
        need(
            name in cfg.session_projects,
            "PROJECT_NOT_ALLOWED",
            f"Work sessions are only allowed in: {', '.join(cfg.session_projects)}.",
            "Set RESOLVE_STUDIO_MCP_SESSION_PROJECTS, or use dry runs.",
        )
        scratch_project = name == "MCP_TEST" or name.startswith("RSMCP_")
        if cfg.require_certification and not scratch_project:
            from .. import __version__, certify

            have = certify.level(cfg.data_dir, __version__)
            need(have in ("L2", "L3", "L4", "L5"), "GATE_FAILED", f"Work on the person's project '{name}' needs this server version certified to L2 (now: {have}).",
                 "Practise on MCP_TEST: course action=next, then certify action=start level=L2. The person can turn this off (require_certification).")  # fmt: skip
            need(c.rt.__dict__.get("started_here") and c.rt.__dict__.get("preflight"), "GATE_FAILED", "This chat has not done its preflight yet.",
                 "Call start_here, then pass one L0 or L1 exercise: course action=next.")  # fmt: skip
        found = [c._pin(h) for h in timelines]
        if scope == "scratch":
            bad = [t.GetName() for t in found if not WORK_NAME.match(t.GetName())]
            need(not bad, "BAD_ARGUMENTS", f"Not a work timeline: {', '.join(bad)}.", "Use scope=variant: it works on a copy.")
        return {"project": name, "timelines": [t.GetName() for t in found] or ["a new scratch timeline"]}

    facts = await a.run(look)
    text = (
        f"Start a work session in the project {facts['project']}?\n\n"
        f"The AI may make up to {max_ops} changes in {ttl_min} minutes without asking again for each one:\n"
        "titles, Fusion graphics, keyframes, effects, markers, new tracks.\n\n"
        + (
            f"It works on a NEW COPY of: {', '.join(facts['timelines'])}. The original stays as it is."
            if scope == "variant"
            else f"It works on: {', '.join(facts['timelines'])}."
        )
        + "\n\nNot included: deleting, rendering, settings, installing, keys and clicks."
    )
    answer, words = await a.ask_person(text) if a.ask_person else ("cannot", "")
    if answer == "no":
        raise ResolveError(
            "NOT_APPROVED", f"The user did not agree: {words or 'no reason given'}.", "Work with dry runs, or ask again when the user wants it."
        )
    need(answer == "yes", "CONFIRMATION_REQUIRED", "Nobody could be asked.", "Work with dry runs.")

    def start(c: Ctx) -> dict[str, Any]:
        c.require_project()
        chosen: dict[str, Any] = {}
        made = []
        if scope == "scratch" and not timelines:
            t = c.api(c.pool, "MediaPool.CreateEmptyTimeline", next_name(c, "RSMCP work", "{base} {n}"))
            need(t, "CALL_FAILED", "Resolve did not make the scratch timeline.")
            made.append(t)
        for h in timelines:
            t = c._pin(h)
            if scope == "variant":
                base = re.sub(r" AI v\d+$", "", t.GetName())
                t = need(
                    c.api(t, "Timeline.DuplicateTimeline", next_name(c, base, "{base} AI v{n}")), "CALL_FAILED", "Resolve did not copy the timeline."
                )
                made.append(t)
            chosen[uid(t) or ""] = t
        for t in made:
            chosen[uid(t) or ""] = t
        first = next(iter(chosen.values()))
        c.open_timeline(first)
        s = c.rt.sessions.open(uid(c.project) or "", chosen, max_ops, ttl_min, snapshot_every)
        c.rt.safety.audit(event="work_session", id=s.id, project=c.project_name(), timelines=list(s.timelines.values()), max_ops=s.max_ops)
        return {
            "session": s.id,
            "timelines": c.refs(list(chosen.values()), "Timeline"),
            "open_timeline": c.ref(first, "Timeline"),
            "frame_rate": (first.GetSettings() or {}).get("timelineFrameRate"),
            "tracks": {tt: first.GetTrackCount(tt) for tt in ("video", "audio")},
            "max_ops": s.max_ops,
            "minutes": ttl_min,
            "tools": sorted(x.name for x in load_all().values() if x.session),
            "next": "Call these tools with session='" + s.id + "' (timeline is not needed if there is only one). End with end_work_session.",
            "verify": "verified" if all(uid(t) in s.timelines for t in chosen.values()) else "mismatch",
        }

    return dict(await a.run(start, write=True))


@tool("core", write=True, tokenless=True)
def end_work_session(c: Ctx, session: Annotated[str, Field(description="Id from begin_work_session")]) -> dict[str, Any]:
    """End a work session: gives a summary of every change, what is different on each timeline, and where the list of changes is."""
    s: Session = c.rt.sessions.get(session)
    changes = s.report(c)
    rows = []
    if s.journal.is_file():
        rows = [json.loads(x) for x in s.journal.read_text(encoding="utf-8").splitlines()]
    ops = [r for r in rows if r.get("event") == "op"]
    was = s.closed
    s.close("ended by end_work_session")
    tools: dict[str, int] = {}
    for r in ops:
        tools[r["tool"]] = tools.get(r["tool"], 0) + 1
    return {
        "session": s.id,
        "ended_before": was or None,
        "changes_made": s.ops,
        "by_tool": tools,
        "snapshots": [r["snapshot"] for r in ops if r.get("snapshot")],
        "changes": changes,
        "journal": str(s.journal),
        "minutes_left": max(0, round((s.ends - time.time()) / 60)),
    }
