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


@tool("analysis", write=True)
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
    wait_seconds: Wait = 20,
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
            settings={"FormatWidth": 640, "FormatHeight": 360},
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


# ------------------------------------------------------------------------------------ Phase 3: the edit file
def _spec(c: Ctx, file: str, spec: dict[str, Any] | None) -> tuple[dict[str, Any], Path | None]:
    from .. import editfile

    if spec:
        return spec, None
    missing(file=file)
    path = c.rt.config.roots().read(file) if ":" in file.split("/")[0] and not Path(file).is_absolute() else Path(file).expanduser()
    need(path.is_file(), "NOT_FOUND", f"There is no file {file}.", "Write the edit file first (files_change action=write_text).")
    try:
        return editfile.parse(path.read_text(encoding="utf-8")), path.parent
    except ValueError as exc:
        raise ResolveError("BAD_ARGUMENTS", str(exc), "Correct the file and run action=validate again.") from exc


def _media_paths(c: Ctx, spec: dict[str, Any]) -> dict[str, Any]:
    """Media named with a root ('work:...', 'footage:...') become real paths; the roots' rules apply (footage is read-only)."""
    out = json.loads(json.dumps(spec))
    for m in (out.get("media") or {}).values():
        p = str((m or {}).get("path") or "")
        if p and ":" in p.split("/")[0] and not Path(p).is_absolute():
            m["path"] = str(c.rt.config.roots().read(p))
    return out


@tool("core", write=True, tokenless=True, timeout=900)
def edit_file(
    c: Ctx,
    action: Literal["schema", "validate", "plan", "apply", "export", "preview"],
    file: Annotated[str, Field(description="The edit file (.yaml or .json), e.g. work:edits/reel.yaml")] = "",
    spec: Annotated[dict[str, Any] | None, Field(description="Or the edit file's content as an object")] = None,
    timeline: Annotated[
        str, Field(description="plan/apply: the edit file's timeline from an earlier apply (empty = a new one); export, preview")
    ] = "",
    scope: Literal["changed", "all", "ids"] = "changed",
    ids: Annotated[list[str], Field(description="scope=ids or preview: only these item ids")] = [],  # noqa: B006
    kind: Literal["grid", "cuts", "audio"] = "grid",
    format: Literal["yaml", "json"] = "yaml",
    confirm_token: Annotated[str, Field(description="apply: from action=plan of exactly this file and timeline")] = "",
) -> Any:
    """The whole edit as one readable file (YAML/JSON, guide topic edit-file). validate: checks with the place of each problem. plan: the
    operations against the timeline (only changed items), with a confirm_token. apply: makes them (a new timeline '<name> AI vN' the
    first time; later only what changed). export: a live timeline as an edit file. preview: one picture of the items."""
    from .. import editfile

    if action == "schema":
        return {"schema": editfile.schema(), "guide": "guide topic edit-file"}
    if action == "export":
        missing(timeline=timeline)
        data = export_timeline(c, c.timeline(timeline))
        return {"file": editfile.dump(data, format), "format": format, "items": len(data.get("clips", [])) + len(data.get("titles", []))}
    if action == "preview":
        missing(timeline=timeline)
        tl = c.timeline(timeline)
        if kind == "audio":
            length = int(c.api(tl, "Timeline.GetEndFrame")) - int(c.api(tl, "Timeline.GetStartFrame"))
            return {"next": {"tool": "audio_view", "args": {"target": f"0-{length}", "timeline": timeline}}}
        side = editfile.read_sidecar(c.rt.config.data_dir, uid(tl) or "") or {}
        items = {k: v for k, v in side.get("items", {}).items() if not ids or k in ids}
        need(items, "NOT_FOUND", "This timeline has no items from an edit file (or not these ids).", "Use review action=frames for any timeline.")
        if kind == "cuts":
            frames = sorted({f for v in items.values() if v["kind"] == "clip" for f in (max(0, v["record"] - 2), v["record"] + 2)})
        else:
            frames = sorted({v["record"] + max(0, v["length"]) // 2 for v in items.values() if v["kind"] in ("clip", "title")})
        need(frames, "NOT_FOUND", "No clips or titles to look at.")
        return sheet_of(c, tl, "Timeline", frames[:36], 1280)
    raw, base = _spec(c, file, spec)
    data = _media_paths(c, raw)
    comp, problems = editfile.validate(data, base)
    errors = [p for p in problems if p.level == "error"]
    shown = [p.to_dict() for p in problems][:40]
    if action == "validate":
        return {"valid": not errors, "problems": shown, "items": len(comp.items), "follow_up": comp.follow_up}
    if errors:
        raise ResolveError(
            "BAD_ARGUMENTS", f"The edit file has {len(errors)} error(s): {errors[0].where}: {errors[0].message}",
            "Correct them and run action=validate again.", problems=shown,
        )  # fmt: skip
    c.rt.safety.check_project(need(c.project_name(), "NO_PROJECT", "No project is open in Resolve."))
    tl = c.timeline(timeline) if timeline else None
    side = editfile.read_sidecar(c.rt.config.data_dir, uid(tl) or "") if tl is not None else None
    if tl is not None:
        need(side, "BAD_ARGUMENTS", f"'{tl.GetName()}' was not made from an edit file.",
             "Leave timeline empty: apply makes a new timeline '<name> AI vN' (your timeline stays as it is).")  # fmt: skip
    ops = editfile.diff(comp, side, scope if scope != "ids" else "changed", ids if scope == "ids" else None)
    todo = [o for o in ops if o["op"] in ("add", "change", "remove")]
    seconds = round(sum(o["seconds"] for o in todo) + (editfile.SECONDS["timeline"] if tl is None else 0), 1)
    check = checksum("edit_file", data, c.project_name(), [uid(tl) if tl is not None else None, side.get("applied") if side else None, scope, ids])
    if action == "plan":
        return {
            "operations": todo, "unchanged": sum(1 for o in ops if o["op"] == "keep"), "seconds": seconds,
            "new_timeline": editplan.free_name(c, data["timeline"]["name"]) if tl is None else None,
            "by_hand": [p.to_dict() for p in problems if "by hand" in (p.fix or "")] + comp.follow_up,
            "too_long": seconds > editfile.SYNC_LIMIT_S,
            "confirm_token": c.rt.tokens.issue(check, False) if todo else None,
            "next": "Nothing to do." if not todo else (
                "Show this to the user, then action=apply with this confirm_token." if seconds <= editfile.SYNC_LIMIT_S
                else "Over 40 s: apply it in parts with scope=ids (about 40 items each)."),
        }  # fmt: skip
    need(confirm_token, "CONFIRMATION_REQUIRED", "apply needs the confirm_token of action=plan.", "Run action=plan first.")
    c.rt.tokens.match(c.rt.tokens.take(confirm_token), check)
    need(seconds <= editfile.SYNC_LIMIT_S, "BAD_ARGUMENTS", f"This apply would take about {seconds:.0f} s (over 40 s).",
         "Apply it in parts: scope=ids with about 40 items each.")  # fmt: skip
    c.rt.safety.check_readonly()
    return apply_ops(c, comp, ops, tl, side)


def apply_ops(c: Ctx, comp: Any, ops: list[dict[str, Any]], tl: Any, side: dict[str, Any] | None) -> dict[str, Any]:
    from .. import editfile

    wanted = {o["id"] for o in ops if o["op"] in ("add", "change")}
    gone = {o["id"] for o in ops if o["op"] in ("change", "remove")}
    items: dict[str, Any] = dict((side or {}).get("items", {}))
    removed = 0
    if tl is None:
        built = editplan.build(c, editfile.sub_plan(comp, wanted))
        tl = built.timeline
    else:
        c.use_timeline(tl)
        by_uid = {uid(i): i for _, _, i in track_items(tl)}
        doomed = [by_uid[u] for iid in gone for u in items.get(iid, {}).get("uids", []) if u in by_uid]
        if doomed:
            c.api(tl, "Timeline.DeleteClips", doomed, False, approved=True)  # only items this edit file made (the sidecar), on its own timeline
            removed = len(doomed)
        for iid in gone:
            old = items.pop(iid, None)
            if old and old["kind"] == "marker":
                c.api(tl, "Timeline.DeleteMarkerAtFrame", int(old["record"]), allow_false=True, approved=True)  # markers count from 0
        built = editplan.Built(tl)
        editplan.place(c, built, editfile.sub_plan(comp, wanted), tl)
    for iid in wanted:
        it = comp.items[iid]
        items[iid] = {**it, "uids": [uid(x) for x in built.placed.get(iid, [])]}
    applied = time.strftime("%Y-%m-%d %H:%M:%S")
    history = [*(side or {}).get("history", []), {"applied": applied, "ops": {o["id"]: o["op"] for o in ops if o["op"] in ("add", "change", "remove")},
               "clips_changed": any(o["kind"] == "clip" for o in ops if o["op"] in ("add", "change", "remove"))}][-50:]  # fmt: skip
    editfile.write_sidecar(c.rt.config.data_dir, uid(tl) or "", {"timeline": tl.GetName(), "applied": applied, "items": items, "history": history})
    differences, counts = editplan.compare(c, comp.plan, tl)
    bad = [s for s in built.steps if s["status"] not in ("verified", "unverifiable")]
    missing_items = [i for i in wanted if comp.items[i]["kind"] in ("clip", "title") and not items[i]["uids"]]
    return {
        "timeline": c.ref(tl, "Timeline"),
        "added_or_changed": sorted(wanted), "removed_items": removed, "kept": sum(1 for o in ops if o["op"] == "keep"),
        "differences": differences, "counts": counts, "steps_not_ok": bad[:40], "not_placed": missing_items,
        "to_do": [s for s in built.steps if s["status"] == "unverifiable"] + comp.follow_up,
        "verify": "verified" if not differences and not bad and not missing_items else "mismatch",
        "next": "Look at it: edit_file action=preview timeline=<this timeline>.",
    }  # fmt: skip


def export_timeline(c: Ctx, tl: Any) -> dict[str, Any]:
    """A live timeline as an edit file. Ids come from the edit file that made it, else c1, c2 ... in time order."""
    from .. import editfile

    s = c.api(tl, "Timeline.GetSettings") or {}
    fps = float(s.get("timelineFrameRate") or 24)
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    side = editfile.read_sidecar(c.rt.config.data_dir, uid(tl) or "") or {}
    known = {u: iid for iid, v in side.get("items", {}).items() for u in v.get("uids", [])}
    media: dict[str, Any] = {}
    paths: dict[str, str] = {}
    clips, titles = [], []
    rows = sorted(track_items(tl), key=lambda r: (r[0] != "video", r[1], r[2].GetStart()))
    video_spans = {
        (n, int(i.GetStart()), int(i.GetEnd()), (i.GetMediaPoolItem() and uid(i.GetMediaPoolItem()))) for tt, n, i in rows if tt == "video"
    }
    counter = 0
    for tt, n, it in rows:
        mpi = it.GetMediaPoolItem()
        a, b = int(it.GetStart()), int(it.GetEnd())
        if tt == "audio" and mpi is not None and (n, a, b, uid(mpi)) in video_spans:
            continue  # the sound of a video clip: it comes with it
        iid = known.get(uid(it) or "")
        if mpi is None:
            if tt == "video":
                counter += 1
                known_part = side.get("items", {}).get(iid or "", {}).get("part") or {}
                titles.append({"id": iid or f"t{counter}", "text": known_part.get("text", it.GetName()),
                               "template": known_part.get("template", it.GetName()), "track": n,
                               "at": editplan.relative(start, a), "dur": b - a})  # fmt: skip
            continue
        path = str(mpi.GetClipProperty("File Path") or "")
        if path not in paths:
            paths[path] = f"m{len(paths) + 1}"
            media[paths[path]] = {"path": path} if path else {"mpi": f"mpi:{uid(mpi)}"}
        counter += 1
        src_in = int(c.api(it, "TimelineItem.GetSourceStartFrame"))
        clips.append({"id": iid or f"c{counter}", "media": paths[path], "src": f"{src_in}-{src_in + (b - a)}",
                      "track": f"{'V' if tt == 'video' else 'A'}{n}", "at": editplan.relative(start, a)})  # fmt: skip
    marks = c.api(tl, "Timeline.GetMarkers") or {}
    out: dict[str, Any] = {
        "version": 1,
        "timeline": {
            "name": str(side.get("timeline") or tl.GetName()).split(" AI v")[0],
            "width": int(s.get("timelineResolutionWidth") or 1920),
            "height": int(s.get("timelineResolutionHeight") or 1080),
            "fps": fps,
        },  # fmt: skip
        "media": media,
        "clips": clips,
    }
    if titles:
        out["titles"] = titles
    if marks:
        out["markers"] = [{"at": int(float(f)), "color": m.get("color", "Blue"), "name": m.get("name", ""), "note": m.get("note", "")}
                          for f, m in sorted(marks.items(), key=lambda kv: float(kv[0]))]  # fmt: skip
    return out
