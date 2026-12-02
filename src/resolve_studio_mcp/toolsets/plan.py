"""core: edit plans and the review loop."""

from __future__ import annotations

import json
import time
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio
from pydantic import Field

from .. import editplan, mediacheck
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import timelines, track_items, uid
from ..plans import checksum
from ..registry import tool
from ..versions import fingerprint
from .common import AsyncCtx, Wait, missing
from .render import render_steps
from .vision import Picture, sheet_of, shrink, write_frame

PlanArg = Annotated[dict[str, Any] | None, Field(description="The edit plan (see guide topic edit-plan)")]


@tool("core", write=True, tokenless=True, timeout=900)
def edit_plan(
    c: Ctx,
    action: Literal["validate", "dry_run", "apply", "diff", "explain", "schema"],
    plan: PlanArg = None,
    plan_file: Annotated[str, Field(description="Or a .json file that holds the plan")] = "",
    confirm_token: Annotated[str, Field(description="apply: from action=dry_run of exactly this plan")] = "",
    timeline: Annotated[str, Field(description="diff: the timeline to compare with the plan")] = "",
) -> dict[str, Any]:
    """Build a whole edit from one plan. validate checks it; dry_run lists every step with its limits and gives a confirm_token; apply
    builds a NEW timeline '<name> AI vN' and compares it with the plan; diff compares any timeline; explain tells it in words."""
    if action == "schema":
        return {"schema": editplan.schema()}
    data = editplan.load(plan, plan_file)
    problems = editplan.validate(data)
    errors = [p for p in problems if p.level == "error"]
    shown = [p.to_dict() for p in problems]
    if action == "validate":
        return {"valid": not errors, "problems": shown}
    if errors:
        raise ResolveError(
            "BAD_ARGUMENTS",
            f"The plan has {len(errors)} error(s): {errors[0].where}: {errors[0].message}",
            "Correct the problems and run action=validate again.",
            problems=shown,
        )
    if action == "explain":
        return {"text": editplan.explain(data)}
    if action == "diff":
        missing(timeline=timeline)
        differences, counts = editplan.compare(c, data, c.timeline(timeline))
        return {"differences": differences, "counts": counts, "verify": "verified" if not differences else "mismatch"}
    for s in data["sources"]:
        if "media_pool_uid" in s:
            c.clip(s["media_pool_uid"])  # must exist
    c.rt.safety.check_readonly()
    c.rt.safety.check_project(need(c.project_name(), "NO_PROJECT", "No project is open in Resolve."))
    based = data["target"].get("based_on")
    original = c._pin(based) if based else None
    check = checksum(
        "edit_plan",
        data,
        c.project_name(),
        [fingerprint(original) if original is not None else None, sorted(uid(t) or "" for t in timelines(c.project))],
    )
    if action == "dry_run":
        ops = editplan.operations(data)
        return {
            "valid": True,
            "problems": shown,
            "operations": ops,
            "by_hand": [o for o in ops if o["route"] in ("manual", "external")],
            "new_timeline": editplan.free_name(c, data["target"]["timeline_name"]),
            "seconds": round(editplan.total_length(data) / float(data["target"]["fps"]), 2),
            "confirm_token": c.rt.tokens.issue(check, False),
            "plan_checksum": check[:16],
            "next": "Show this to the user, then use action=apply with this confirm_token.",
        }
    need(confirm_token, "CONFIRMATION_REQUIRED", "apply needs the confirm_token of a dry run.", "Run action=dry_run first.")
    c.rt.tokens.match(c.rt.tokens.take(confirm_token), check)
    before = fingerprint(original) if original is not None else None
    built = editplan.build(c, data)
    differences, counts = editplan.compare(c, data, built.timeline)
    bad = [s for s in built.steps if s["status"] not in ("verified", "unverifiable")]
    return {
        "timeline": c.ref(built.timeline, "Timeline"),
        "counts": counts,
        "differences": differences,
        "steps_not_ok": bad[:60],
        "steps": len(built.steps),
        "to_do": [s for s in built.steps if s["status"] == "unverifiable"],
        "verify": "verified" if not differences and not bad else "mismatch",
        "original_untouched": None if original is None else fingerprint(original) == before,
        "next": "Look at it: review action=frames.",
    }


@lru_cache(maxsize=1)
def checklists() -> dict[str, list[str]]:
    return json.loads(resources.files("resolve_studio_mcp.data").joinpath("checklists.json").read_text(encoding="utf-8"))


def moments(c: Ctx, tl: Any) -> list[dict[str, Any]]:
    """Frames worth looking at: first, last, both sides of every cut, the middle of titles and transitions."""
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    end = editplan.relative(start, c.api(tl, "Timeline.GetEndFrame"))
    out: dict[int, str] = {0: "first frame", max(0, end - 1): "last frame"}
    for tt, n, it in track_items(tl):
        if tt != "video":
            continue
        a, b = editplan.relative(start, it.GetStart()), editplan.relative(start, it.GetEnd())
        kind = str(c.api(it, "TimelineItem.GetType")) if c.supported(it, "TimelineItem", "GetType") else ""
        if kind in ("transition", "generator") or n > 1:
            out.setdefault((a + b) // 2, f"middle of {kind or 'clip'} '{it.GetName()}'")
        for f, side in ((a - 2, "before"), (a + 2, "after")):
            if 0 < f < end:
                out.setdefault(f, f"{side} the cut at {a}")
    return [{"frame": f, "why": w} for f, w in sorted(out.items()) if 0 <= f < end]


@tool("core", write=True)
async def review(
    a: AsyncCtx,
    action: Literal["frames", "contact_sheet", "proxy_render", "checks", "checklist", "report"],
    timeline: Annotated[str, Field(description="Timeline handle")] = "",
    file: Annotated[str, Field(description="checks: a rendered file")] = "",
    video_type: Literal["shortform", "talking_head", "longform", "motion_graphics", "music_video", "ad", "tutorial", "cinematic", "other"] = "other",
    frames: Annotated[list[int], Field(description="Only these frames, counted from 0 at the start of the timeline")] = [],  # noqa: B006
    max_pictures: Annotated[int, Field(ge=1, le=16)] = 8,
    cursor: int = 0,
    max_size: Annotated[int, Field(ge=160, le=1280)] = 640,
    expected_seconds: float | None = None,
    target_lufs: float | None = None,
    peak_limit: float | None = None,
    findings: Annotated[list[dict[str, Any]], Field(description="report: [{frame, problem, severity: high|medium|low, fix?}]")] = [],  # noqa: B006
    wait_seconds: Wait = 45,
) -> Any:
    """Check an edit before it is delivered. frames: pictures at every cut, title and transition. contact_sheet: an overview.
    proxy_render: a small test file. checks: loudness, silence, black picture, length of a file. checklist: what to look for in this type
    of video. report: put your findings on the timeline as markers. Repeat at most three times, then let a person decide."""
    if action == "checklist":
        lists = checklists()
        return {
            "video_type": video_type,
            "checklist": [{"check": x, "ok": None} for x in [*lists["all"], *lists[video_type]]],
            "note": "Judge each point from the pictures. Numbers are defaults: confirm them with the user.",
        }
    if action == "checks":
        missing(file=file)
        m = await anyio.to_thread.run_sync(lambda: mediacheck.measure(Path(file)))
        await anyio.lowlevel.checkpoint_if_cancelled()
        rows = mediacheck.judge(m, expected_seconds, target_lufs, peak_limit)
        return {"measured": m, "checks": rows, "all_ok": all(r["ok"] for r in rows)}
    missing(timeline=timeline)
    if action == "frames":

        def grab(c: Ctx) -> Picture:
            tl = c._pin(timeline)
            every = [{"frame": f, "why": "asked for"} for f in frames] or moments(c, tl)
            now = every[cursor : cursor + max_pictures]
            pic = Picture(b"", "", frames=[], total=len(every))
            for m in now:
                path = write_frame(c, tl, "Timeline", m["frame"], max_size)
                data, mime, w, h = shrink(path, max_size)
                pic.pictures.append((data, mime))
                pic.links.append(str(path))
                pic["frames"].append({**m, "file": str(path), "width": w, "height": h})
            if cursor + max_pictures < len(every):
                pic["next_cursor"] = cursor + max_pictures
            return pic

        return await a.run(grab, timeout=300)
    if action == "contact_sheet":

        def sheet(c: Ctx) -> Any:
            tl = c._pin(timeline)
            end = int(c.api(tl, "Timeline.GetEndFrame")) - int(c.api(tl, "Timeline.GetStartFrame"))
            n = min(36, max(1, end))
            return sheet_of(c, tl, "Timeline", frames or [round(i * (end - 1) / max(1, n - 1)) for i in range(n)], 1280)

        return await a.run(sheet, timeout=120)
    if action == "proxy_render":
        return await render_steps(
            a,
            timeline,
            folder=str(a.config.data_subdir("proxies")),
            file_name=f"review_{time.strftime('%Y%m%d-%H%M%S')}",
            wait_seconds=wait_seconds,
            settings={"FormatWidth": 640, "FormatHeight": 360, "VideoQuality": "Low"},
        )
    need(findings, "BAD_ARGUMENTS", "report needs findings.")

    def mark(c: Ctx) -> dict[str, Any]:
        tl = c.timeline()
        c.changing("add review markers", markers=len(findings))
        colors = {"high": "Red", "medium": "Yellow", "low": "Cyan"}
        taken = {int(float(k)) for k in c.api(tl, "Timeline.GetMarkers") or {}}
        done = 0
        for n, f in enumerate(findings):
            frame = int(f.get("frame", 0))
            while frame in taken:
                frame += 1
            taken.add(frame)
            data = json.dumps({"review": True, "n": n, **{k: f.get(k) for k in ("severity", "fix")}}, ensure_ascii=False)
            done += bool(
                c.api(
                    tl,
                    "Timeline.AddMarker",
                    frame,
                    colors.get(str(f.get("severity")), "Yellow"),
                    "Review",
                    str(f.get("problem", ""))[:200],
                    1,
                    data,
                    allow_false=True,
                )
            )
        return {
            "markers": done,
            "verify": "verified" if done == len(findings) else "mismatch",
            "open_high": sum(f.get("severity") == "high" for f in findings),
        }

    return await a.run(mark, write=True)
