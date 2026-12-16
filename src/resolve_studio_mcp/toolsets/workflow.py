"""workflow: one-look state, searching objects, several calls at once, timeline versions, execution reports, loading toolsets."""

from __future__ import annotations

import json
import time
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import instance, opsrun, versions, watchdogs
from ..config import TOOLSETS
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import timelines, uid
from ..registry import tool
from ..serialize import page as paginate
from .advanced import NEVER, guard_raw, walk_path
from .common import AsyncCtx, Confirm, import_timeline_preserving_settings, missing
from .edit import track_summary


@tool("core")
def state_snapshot(c: Ctx, items: Annotated[bool, Field(description="Also list the clips of the open timeline")] = False) -> dict[str, Any]:
    """Everything at one look: version, page, project, all timelines with handles, the open timeline's tracks, media pool size and render
    queue. Take the timeline handle for changes from here."""
    p = c.project
    current = c.api(p, "Project.GetCurrentTimeline")
    folders = c.all_folders()
    settings = c.api(p, "Project.GetSettings") or {}
    return {
        "version": c.api(c.app, "Resolve.GetVersionString"),
        "page": c.api(c.app, "Resolve.GetCurrentPage"),
        "project": {
            "name": p.GetName(),
            "may_be_changed": c.rt.config.project_allowed(p.GetName()) and instance.writable(c.rt.config.readonly),
            **{k: settings.get(k) for k in ("timelineFrameRate", "timelineResolutionWidth", "timelineResolutionHeight")},
        },
        "timelines": [c.ref(t, "Timeline") for t in timelines(p)][:100],
        "open_timeline": None
        if current is None
        else {
            **(c.ref(current, "Timeline") or {}),
            "start_frame": c.api(current, "Timeline.GetStartFrame"),
            "end_frame": c.api(current, "Timeline.GetEndFrame"),
            "playhead": c.api(current, "Timeline.GetCurrentTimecode"),
            "markers": len(c.api(current, "Timeline.GetMarkers") or {}),
            "tracks": track_summary(c, current, ["video", "audio", "subtitle"], items),
        },
        "media_pool": {"bins": len(folders), "clips": sum(len(f.GetClipList() or []) for f in folders)},
        "render": {"jobs": len(c.api(p, "Project.GetRenderJobList") or []), "rendering": c.api(p, "Project.IsRenderingInProgress")},
    }


@tool("core")
def find(
    c: Ctx,
    kind: Literal["clips", "bins", "timelines", "items", "markers"],
    query: str = "",
    timeline: Annotated[str, Field(description="items, markers: timeline handle or name; 'current' = the open one")] = "current",
    limit: int = 100,
    cursor: int = 0,
) -> dict[str, Any]:
    """Find media pool clips, bins, timelines, timeline clips or markers by name, and get their handles."""
    q = query.lower()
    rows: list[dict[str, Any]] = []
    if kind == "clips":
        rows = [{**(c.ref(x, "MediaPoolItem") or {}), "bin": f.GetName()} for f in c.all_folders() for x in f.GetClipList() or []]
    elif kind == "bins":
        rows = [c.ref(f, "Folder") or {} for f in c.all_folders()]
    elif kind == "timelines":
        rows = [c.ref(t, "Timeline") or {} for t in timelines(c.project)]
    else:
        tl = c.timeline(timeline)
        start = int(c.api(tl, "Timeline.GetStartFrame"))
        if kind == "items":
            rows = [
                {"handle": f"ti:{i['uid']}", "name": i["name"], "track": i["track"], "start": i["start"], "end": i["end"]}
                for i in versions.structure(tl)["items"]
            ]
        else:
            rows = [{"frame": int(float(k)), **v} for k, v in (c.api(tl, "Timeline.GetMarkers") or {}).items()]
        rows = [{**r, "timeline_start_frame": start} for r in rows]
    return paginate([r for r in rows if q in json.dumps(r, default=str, ensure_ascii=False).lower()], limit, cursor)


@tool("advanced", destructive=True, timeout=300, session=True)
def batch(
    c: Ctx,
    calls: Annotated[
        list[dict[str, Any]],
        Field(
            max_length=100,
            description=("[{object_path, method, args?}] as in the tool call. Use {'$result': 0} in args for the object an earlier call returned"),
        ),
    ] = [],  # noqa: B006
    ops: Annotated[
        list[dict[str, Any]],
        Field(
            max_length=100,
            description="[{tool, args}]: steps with tools such as place_title, set_keys, edit_fusion. {'$result': [0, 'comp']} in args = a value from the answer of step 0",
        ),
    ] = [],  # noqa: B006
    atomic: Annotated[bool, Field(description="ops: all or nothing. If one step fails, everything is taken back")] = False,
    stop_on_error: bool = True,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Many steps in one call: several tool calls (ops), also all-or-nothing with one undo step, or several documented Resolve calls (calls). One dry
    run, one token, one backup and one snapshot for all of them; in a work session without the dry run."""
    need(bool(calls) != bool(ops), "BAD_ARGUMENTS", "Give ops or calls.")
    if ops:
        return opsrun.run(c, ops, atomic)
    results: list[Any] = []
    objects: list[Any] = []

    def fill(v: Any) -> Any:
        if isinstance(v, dict):
            if set(v) == {"$result"}:
                n = int(v["$result"])
                need(0 <= n < len(objects), "BAD_ARGUMENTS", f"Call {n} has no result yet.")
                return objects[n]
            return {k: fill(x) for k, x in v.items()}
        return [fill(x) for x in v] if isinstance(v, list) else v

    for n, spec in enumerate(calls):  # check every call before the first one runs
        need(
            isinstance(spec.get("object_path"), str) and isinstance(spec.get("method"), str),
            "BAD_ARGUMENTS",
            f"Call {n} needs object_path and method.",
        )
        need(spec["method"] not in NEVER and not spec["method"].startswith("_"), "FEATURE_DISABLED", f"{spec['method']} cannot be called from here.")
    for n, spec in enumerate(calls):
        try:
            obj, kind = walk_path(c, spec["object_path"])
            need(c.rt.index.method(kind, spec["method"]), "NOT_SUPPORTED_IN_THIS_VERSION", f"{kind} has no documented method {spec['method']}.")
            args = [x if not isinstance(x, (dict, list)) else fill(c.consts(x)) for x in spec.get("args", [])]
            guard_raw(c, kind, spec["method"], args)
            value = c.api(obj, f"{kind}.{spec['method']}", *args)
        except ResolveError as exc:
            if exc.code in ("PLAN", "CONFIRMATION_REQUIRED") or stop_on_error and n == 0:
                raise
            results.append({"call": n, "error": exc.to_dict()})
            objects.append(None)
            if stop_on_error:
                break
            continue
        info = c.rt.index.method(kind, spec["method"]) or {}
        results.append(
            {"call": n, "method": f"{kind}.{spec['method']}", "result": c.json(value, c.rt.index.kind_from_annotation(info.get("returns")))}
        )
        objects.append(value)
    failed = [r["call"] for r in results if "error" in r]
    return {"results": results, "done": len(results) - len(failed), "asked_for": len(calls), "failed_calls": failed}


@tool("core", write=True, timeout=180)
def timeline_versions(
    c: Ctx,
    action: Literal["list", "snapshot", "diff", "rollback"],
    timeline: str = "",
    snapshot: Annotated[str, Field(description="From action=list")] = "",
    other: Annotated[str, Field(description="diff: a second snapshot; empty = the timeline as it is now")] = "",
) -> dict[str, Any]:
    """Versions of a timeline. A snapshot is taken by itself before each change. list them, take one, see the difference, or roll back:
    rollback makes a NEW timeline from the snapshot and leaves the present one alone."""
    tl = c.timeline(timeline)
    key = uid(tl) or tl.GetName()
    store = c.rt.versions
    if action == "list":
        return {"timeline": c.ref(tl, "Timeline"), "snapshots": store.list(key)[:60]}
    if action == "snapshot":
        c.changing("take a snapshot of the timeline", timeline=tl.GetName())
        return {"snapshot": c.snapshot}
    missing(snapshot=snapshot)
    found = need(store.load(key, snapshot), "NOT_FOUND", f"There is no snapshot '{snapshot}' of this timeline.")
    if action == "diff":
        second = need(store.load(key, other), "NOT_FOUND", f"There is no snapshot '{other}'.")[0] if other else versions.structure(tl)
        return {"changes": versions.diff(found[0], second), "from": snapshot, "to": other or "now"}
    need(found[1].is_file(), "NOT_FOUND", "This snapshot has no .drt copy, so it cannot be restored.", "Use the project backup of that time instead.")
    before = {uid(t) for t in timelines(c.project)}
    import_timeline_preserving_settings(c, str(found[1]))
    made = [t for t in timelines(c.project) if uid(t) not in before]
    new = need(made, "CALL_FAILED", "Resolve did not make the restored timeline.")[0]
    label = watchdogs.free_name(watchdogs.timeline_names(c.project, uid(new)), f"{found[0]['name']} restored {snapshot}")
    c.use_timeline(new)
    c.api(new, "Timeline.SetName", label, allow_false=True)
    return {
        "timeline": c.ref(new, "Timeline"),
        "differences_to_snapshot": [
            d for d in versions.diff({**found[0], "name": "", "items": []}, {**versions.structure(new), "name": "", "items": []})
        ],
        "items": len(versions.structure(new)["items"]),
        "items_in_snapshot": len(found[0]["items"]),
    }


@tool("advanced")
async def export_execution_report(
    a: AsyncCtx, format: Literal["markdown", "json"] = "markdown", limit: Annotated[int, Field(ge=1, le=200)] = 50
) -> dict[str, Any]:
    """What this server did in this session: every tool call with its result, changes and snapshots. Written to a file you can keep."""
    rows = list(a.rt.traces)[-limit:]
    folder = a.config.data_subdir("reports")
    name = f"execution_{time.strftime('%Y%m%d-%H%M%S')}"
    if format == "json":
        path = folder / f"{name}.json"
        path.write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    else:
        path = folder / f"{name}.md"
        lines = [
            "# Execution report",
            "",
            f"{len(rows)} calls, newest last.",
            "",
            "| Time | Id | Tool | Status | Check | ms | Changes |",
            "|---|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {r['time']} | {r['execution_id']} | {r['tool']} | {r['status']} | {r['verification'] or ''} | {r['ms']} | "
            f"{'; '.join(r['changes'])[:200].replace('|', '/')} |"
            for r in rows
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"file": str(path), "calls": len(rows), "failed": sum(r["status"] in ("failed", "blocked") for r in rows)}


@tool("core")
async def activate_toolset(
    a: AsyncCtx,
    toolset: Annotated[
        str,
        Field(
            description="One name, or several with commas: media, color, fusion, fairlight, render, vision, photo, interchange, analysis, ingest, overlay, ui, advanced, acquire"
        ),
    ] = "",
    toolsets: Annotated[list[str], Field(description="Several names")] = [],  # noqa: B006
    profile: Annotated[
        Literal["", "motion", "edit", "color", "audio", "deliver", "all"],
        Field(description="A ready group. motion = titles, Fusion, keyframes, easing, pictures of motion"),
    ] = "",
) -> dict[str, Any]:
    """Load more tools, as many groups as you need in ONE call: profile motion (titles, Fusion, animation, looking), edit, color, audio, deliver
    or all; or the names of toolsets: media (bins, clip details, tracks, settings), color, fusion, fairlight, render, vision (pictures), photo,
    interchange (AAF, XML, OTIO), analysis (speech, silence, scenes, beats, loudness), ingest (download, stock), overlay (graphics), ui, advanced,
    acquire (catalog, quarantine, outside installs)."""
    names = [n.strip().lower() for n in [*toolset.split(","), *toolsets, *PROFILES.get(profile, ())] if n.strip()]
    if "all" in names:
        names = list(TOOLSETS)
    need(names, "BAD_ARGUMENTS", "Give toolset, toolsets or profile.")
    wrong = [n for n in names if n not in TOOLSETS]
    need(not wrong, "BAD_ARGUMENTS", f"There is no toolset {', '.join(wrong)}.", f"Use: {', '.join(TOOLSETS[2:])}.")
    return await a.activate(",".join(dict.fromkeys(names)))


PROFILES = {
    "motion": ("fusion", "vision", "overlay", "analysis"),
    "edit": ("media", "vision", "analysis"),
    "color": ("color", "vision"),
    "audio": ("fairlight", "analysis"),
    "deliver": ("render", "vision", "interchange"),
    "all": ("all",),
}
