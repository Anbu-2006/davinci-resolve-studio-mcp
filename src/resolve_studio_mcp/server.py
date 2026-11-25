"""resolve-studio MCP server: safe, self-describing control of DaVinci Resolve Studio 21.x.

Tools (27): 18 core + 8 workflows + 1 opt-in (`script`, only when RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1).
Every tool returns a JSON object; failures return {"ok": false, "error": {code, message, fix, ...}} instead of raising.
"""

from __future__ import annotations

import contextlib
import io
import json
import time
import traceback
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, knowledge, routes, workflows
from . import errors as E
from .config import Config
from .handles import ALIASES, _items, _timelines, _walk_folders
from .index import CapabilityIndex
from .runtime import Runtime
from .serialize import object_ref, paginate

INSTRUCTIONS = """\
Controls DaVinci Resolve Studio 21.x through its scripting API, Fusion scripting, the effects API, grade/LUT/DCTL files,
Fusion templates, interchange files and (opt-in) keyboard commands.

How to work:
1. status() then state_snapshot() to see what is open. Handles such as 'tl:<uid>' or 'ti:<uid>' identify objects;
   aliases 'resolve', 'pm', 'project', 'pool', 'timeline', 'storage', 'gallery', 'root_folder', 'current_folder'
   always mean the current object.
2. Not sure how to do something? capabilities(query=...) searches every feature, API method, Fusion tool, effect and
   documentation section; guide(topic=...) explains a page, feature, recipe, class, method or Fusion tool in depth.
3. Prefer task tools (workflows, grade, effects, fusion_call, import_assets, render_and_verify) over raw call().
4. Workflows default to dry_run=true: show the plan, then repeat with dry_run=false.
5. Destructive actions return error CONFIRMATION_REQUIRED with a preview and confirm_token. Show the preview to the
   user and repeat the identical call with confirm_token only if they agree. A .drp backup is made first.
6. Check result.verify.status after every write: verified, silent_failure (Resolve said yes but nothing changed),
   mismatch, reported_failure or unverifiable. Use export_frame to check visual results.
7. Long AI operations (transcription, scene cuts, smart reframe, subtitles, slate) are jobs: poll async_jobs.
"""

RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)


class _State:
    """Lazily created runtime, so the server starts (and can explain itself) even before Resolve or the index exist."""

    def __init__(self) -> None:
        self.config = Config.from_env()
        self._rt: Runtime | None = None
        self._index_error: E.ResolveStudioError | None = None

    def index(self) -> CapabilityIndex | None:
        if self._rt is not None:
            return self._rt.index
        try:
            return self.rt().index
        except E.ResolveStudioError:
            return None

    def rt(self) -> Runtime:
        if self._rt is None:
            self._rt = Runtime(self.config)
        return self._rt


STATE = _State()


def _err(exc: E.ResolveStudioError) -> dict[str, Any]:
    return {"ok": False, "error": exc.to_dict()}


async def _safe(coro_fn: Callable[[], Awaitable[Any]]) -> Any:
    try:
        return await coro_fn()
    except E.ResolveStudioError as exc:
        return _err(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback as a protocol error
        return {"ok": False, "error": {"code": E.CALL_FAILED, "message": f"{type(exc).__name__}: {exc}",
                                       "retryable": False, "trace": traceback.format_exc(limit=3)[-1500:]}}


async def _run(fn: Callable[[Runtime, Any], Any], label: str, timeout: float | None = None) -> Any:
    rt = STATE.rt()
    return await rt.run(lambda app: fn(rt, app), label, timeout)


mcp = FastMCP("resolve-studio", instructions=INSTRUCTIONS)

# =============================================================================================== core tools


@mcp.tool(annotations=RO)
async def status(action: Literal["check", "launch", "reset", "timings"] = "check") -> dict[str, Any]:
    """Connection and server status: Resolve product/version, current project and page, busy state, index stats,
    enabled features. action='launch' starts Resolve (only if RESOLVE_STUDIO_MCP_ALLOW_LAUNCH=1); 'reset' drops the
    cached connection; 'timings' shows per-tool latency."""
    async def go():
        rt = STATE.rt()
        if action == "launch":
            return {"ok": True, **rt.conn.launch()}
        if action == "reset":
            rt.conn.reset()
            rt.handles.clear()
            return {"ok": True, "reset": True}
        if action == "timings":
            return {"ok": True, "ms": {k: {"n": len(v), "avg": round(sum(v) / len(v), 1), "max": round(max(v), 1)}
                                       for k, v in rt.timings.items() if v}}

        def check(rt, app):
            proj = app.GetProjectManager().GetCurrentProject()
            tl = proj.GetCurrentTimeline() if proj else None
            return {"product": rt.conn.product, "version": rt.conn.version, "page": app.GetCurrentPage(),
                    "project": proj.GetName() if proj else None, "timeline": tl.GetName() if tl else None}
        out = {"ok": True, "server": f"resolve-studio-mcp {__version__}", "busy": rt.conn.busy_info(),
               "features": {"projects_allowlist": rt.config.projects or "unset (all projects writable, warned)",
                            "ui_commands": rt.config.enable_ui, "script_tool": rt.config.enable_script,
                            "undocumented_methods": rt.config.allow_undocumented, "launch": rt.config.allow_launch,
                            "output_dir": str(rt.config.output_dir)},
               "index": rt.index.stats()}
        try:
            out["resolve"] = await _run(check, "status", timeout=10)
            out["connected"] = True
        except E.ResolveStudioError as exc:
            out["connected"] = False
            out["resolve_error"] = exc.to_dict()
        return out
    return await _safe(go)


@mcp.tool(annotations=RO)
async def capabilities(query: Annotated[str | None, Field(description="What you want to do, in plain words")] = None,
                       kinds: list[Literal["feature", "method", "fusion_tool", "effect", "command", "doc"]] | None = None,
                       page: str | None = None, limit: int = 20) -> dict[str, Any]:
    """Search everything this server can reach: Resolve features (by page, with the route and tool to use), the 530+
    scripting API methods, 400+ Fusion tools, installed effects (after effects(action='list')), keyboard commands and the
    local Resolve documentation. Without a query: counts, pages and the feature list (optionally for one page)."""
    async def go():
        index = STATE.rt().index
        if not query:
            feats = index.map.get("features", [])
            if page:
                feats = [f for f in feats if f["page"].lower() == page.lower()]
            return {"ok": True, "stats": index.stats(), "routes": index.map.get("routes", {}),
                    "features": [{"page": f["page"], "feature": f["feature"], "edition": f["edition"],
                                  "routes": sorted(f["routes"])} for f in feats][:300],
                    "next": "capabilities(query=...) or guide(topic='<feature or page>')"}
        hits = index.search(query, limit=max(1, min(limit, 100)), kinds=tuple(kinds) if kinds else
                            ("feature", "method", "fusion_tool", "effect", "command", "doc"))
        if page:
            hits = [h for h in hits if h.get("type") != "feature" or h.get("page", "").lower() == page.lower()]
        return {"ok": True, "query": query, "results": hits}
    return await _safe(go)


@mcp.tool(annotations=RO)
async def api_describe(target: Annotated[str, Field(description="Class ('Timeline'), method ('Timeline.AddMarker'), "
                                                                "TypedDict name, or a handle to list what it supports")]
                       ) -> dict[str, Any]:
    """Exact signature, parameters, return type, TypedDict fields, risk, Studio/Extras needs, version added, README
    references and known quirks for an API class or method. Pass a handle to see which methods that object supports
    (documented methods plus, after a live probe, undocumented ones)."""
    async def go():
        rt = STATE.rt()
        index = rt.index
        kind = rt.handles.kind_of(target)
        if kind:
            cls = index.describe_class(kind) or {"class": kind}
            return {"ok": True, "handle": target, **cls,
                    "methods_list": [m["signature"] for m in index.methods_of(kind)],
                    "undocumented_live": index.live_methods.get(kind, [])}
        res = knowledge.lookup(index, target)
        return {"ok": not res.get("not_found"), **res}
    return await _safe(go)


@mcp.tool(annotations=DESTRUCTIVE)
async def call(handle: Annotated[str, Field(description="Object handle or alias (resolve, project, pool, timeline, ...)")],
               method: str, args: list[Any] | None = None, kwargs: dict[str, Any] | None = None,
               confirm_token: str | None = None, dry_run: bool = False, verify: bool = True,
               timeout_s: float | None = None) -> dict[str, Any]:
    """Call any documented Resolve API method on a handle. Arguments are validated against the 21.x stub first.
    Pass objects as {"$handle": "..."}; returned objects come back as handles. Set* calls are read back with the
    matching Get* (result.verify). Destructive methods need confirm_token (first call returns a preview + token).
    dry_run=true validates and previews without calling Resolve."""
    async def go():
        return await STATE.rt().invoke(handle, method, args, kwargs, confirm_token, verify, True, dry_run, timeout_s)
    return await _safe(go)


@mcp.tool(annotations=DESTRUCTIVE)
async def batch(calls: Annotated[list[dict[str, Any]], Field(description=(
                    "Steps: {handle, method, args?, kwargs?, verify?}. Use {'$ref': '<step>.result.handle'} or the string "
                    "'$ref:<step>.result.handle' to pass an earlier step's result"))],
                stop_on_error: bool = True, confirm_token: str | None = None, dry_run: bool = False,
                timeout_s: float | None = None) -> dict[str, Any]:
    """Run several API calls in one round trip, in order. One confirm token and one backup cover every destructive
    step. Results are returned per step with their read-back."""
    async def go():
        rt = STATE.rt()
        return await rt.run(lambda app: rt.batch_sync(app, calls, stop_on_error, confirm_token, dry_run), "batch",
                            timeout_s or max(rt.config.call_timeout, 10 * len(calls)))
    return await _safe(go)


def _snapshot(rt: Runtime, app: Any, depth: int) -> dict[str, Any]:
    pm = app.GetProjectManager()
    proj = pm.GetCurrentProject()
    out: dict[str, Any] = {"ok": True, "product": app.GetProductName(), "version": app.GetVersionString(),
                           "page": app.GetCurrentPage()}
    if not proj:
        out["project"] = None
        return out
    out["project"] = {"handle": rt.handles.register(proj, "Project"), "name": proj.GetName(),
                      "timelines": int(proj.GetTimelineCount() or 0),
                      "render_jobs": len(proj.GetRenderJobList() or []),
                      "rendering": bool(proj.IsRenderingInProgress())}
    with contextlib.suppress(Exception):
        out["project"]["settings"] = {k: v for k, v in (proj.GetSettings() or {}).items() if k in (
            "timelineFrameRate", "timelineResolutionWidth", "timelineResolutionHeight", "colorScienceMode")}
    out["timelines"] = [object_ref(t, "Timeline", rt.handles, None) for t in list(_timelines(proj))[:50]]
    tl = proj.GetCurrentTimeline()
    if tl:
        cur: dict[str, Any] = {"handle": rt.handles.register(tl, "Timeline"), "name": tl.GetName(),
                               "start_frame": tl.GetStartFrame(), "end_frame": tl.GetEndFrame(),
                               "timecode": tl.GetCurrentTimecode(), "markers": len(tl.GetMarkers() or {}), "tracks": {}}
        for tt in ("video", "audio", "subtitle"):
            tracks = []
            for i in range(1, int(tl.GetTrackCount(tt) or 0) + 1):
                items = tl.GetItemListInTrack(tt, i) or []
                tr: dict[str, Any] = {"index": i, "name": tl.GetTrackName(tt, i), "items": len(items)}
                if depth >= 2:
                    tr["clips"] = [{"handle": rt.handles.register(it, "TimelineItem"), "name": it.GetName(),
                                    "start": it.GetStart(), "end": it.GetEnd()} for it in items[:100]]
                tracks.append(tr)
            cur["tracks"][tt] = tracks
        out["current_timeline"] = cur
    pool = proj.GetMediaPool()
    root = pool.GetRootFolder()
    folders = list(_walk_folders(root))
    out["media_pool"] = {"folders": len(folders), "clips": sum(len(f.GetClipList() or []) for f in folders),
                         "current_folder": pool.GetCurrentFolder().GetName() if pool.GetCurrentFolder() else None}
    return out


@mcp.tool(annotations=RO)
async def state_snapshot(depth: Annotated[int, Field(ge=1, le=2, description="2 also lists clips per track")] = 1
                         ) -> dict[str, Any]:
    """One-call picture of Resolve: version, page, project, timelines, current timeline tracks/items/markers,
    media pool counts and render queue. Returns handles for the project, timelines and (depth=2) items."""
    return await _safe(lambda: _run(lambda rt, app: _snapshot(rt, app, depth), "state_snapshot", 60))


def _find(rt: Runtime, app: Any, kind: str, query: str | None, limit: int, cursor: int, track: str | None) -> dict:
    proj = app.GetProjectManager().GetCurrentProject()
    if not proj:
        raise E.ResolveStudioError(E.NOT_FOUND, "No project is open.")
    q = (query or "").lower()
    rows: list[dict[str, Any]] = []
    if kind == "projects":
        rows = [{"name": n} for n in (app.GetProjectManager().GetProjectListInCurrentFolder() or [])]
    elif kind == "timelines":
        rows = [object_ref(t, "Timeline", rt.handles, None) for t in _timelines(proj)]
    elif kind in ("clips", "folders"):
        for folder in _walk_folders(proj.GetMediaPool().GetRootFolder()):
            if kind == "folders":
                rows.append(object_ref(folder, "Folder", rt.handles, None))
                continue
            for clip in folder.GetClipList() or []:
                ref = object_ref(clip, "MediaPoolItem", rt.handles, None)
                ref["folder"] = folder.GetName()
                rows.append(ref)
    elif kind == "items":
        tl = proj.GetCurrentTimeline()
        _need_tl(tl)
        for tt in ([track] if track else ["video", "audio", "subtitle"]):
            for i in range(1, int(tl.GetTrackCount(tt) or 0) + 1):
                for it in tl.GetItemListInTrack(tt, i) or []:
                    ref = object_ref(it, "TimelineItem", rt.handles, None)
                    ref.update({"track": f"{tt}{i}", "start": it.GetStart(), "end": it.GetEnd()})
                    rows.append(ref)
    elif kind == "markers":
        tl = proj.GetCurrentTimeline()
        _need_tl(tl)
        rows = [{"frame": int(f), **{k: v for k, v in m.items()}} for f, m in sorted((tl.GetMarkers() or {}).items())]
    elif kind == "render_jobs":
        rows = [dict(j) for j in proj.GetRenderJobList() or []]
    elif kind == "render_presets":
        rows = [{"name": n} for n in proj.GetRenderPresetList() or []]
    elif kind == "albums":
        gallery = proj.GetGallery()
        rows = [{**object_ref(a, "GalleryStillAlbum", rt.handles, None), "name": gallery.GetAlbumName(a)}
                for a in gallery.GetGalleryStillAlbums() or []]
    elif kind == "color_groups":
        rows = [object_ref(g, "ColorGroup", rt.handles, None) for g in proj.GetColorGroupsList() or []]
    else:
        raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown kind '{kind}'.")
    if q:
        rows = [r for r in rows if q in json.dumps(r, default=str).lower()]
    return {"ok": True, "kind": kind, **paginate(rows, limit, cursor)}


def _need_tl(tl: Any) -> None:
    if not tl:
        raise E.ResolveStudioError(E.NOT_FOUND, "No current timeline.", fix="Open a timeline first.")


@mcp.tool(annotations=RO)
async def find(kind: Literal["clips", "folders", "timelines", "items", "markers", "render_jobs", "render_presets",
                             "albums", "color_groups", "projects"],
               query: str | None = None, track: Literal["video", "audio", "subtitle"] | None = None,
               limit: int = 100, cursor: int = 0) -> dict[str, Any]:
    """Find objects and get handles: media pool clips/folders, timelines, items on the current timeline (with track,
    start, end), timeline markers, render jobs/presets, gallery albums, color groups, projects. query filters by text."""
    return await _safe(lambda: _run(lambda rt, app: _find(rt, app, kind, query, max(1, min(limit, 500)), cursor, track),
                                    f"find:{kind}", 60))


@mcp.tool(annotations=RO)
async def fusion_catalog(query: str | None = None, tool_id: str | None = None, limit: int = 50,
                         cursor: int = 0) -> dict[str, Any]:
    """Browse Fusion tools (from the local Fusion Tool Reference): script ID, category, summary and every control
    with its input ID, type and default. tool_id returns one tool in full (use these IDs with fusion_call)."""
    async def go():
        rt = STATE.rt()
        if rt.index.fusion_tools:
            return routes.fusion_catalog(rt, None, query, tool_id, limit, cursor)
        return await _run(lambda rt, app: routes.fusion_catalog(rt, app, query, tool_id, limit, cursor), "fusion_catalog")
    return await _safe(go)


@mcp.tool(annotations=WRITE)
async def fusion_call(op: Literal["list_tools", "add_tool", "delete_tool", "set_inputs", "get_inputs", "list_inputs",
                                  "connect", "set_text", "add_keyframes", "set_attrs"],
                      target: Annotated[dict[str, Any], Field(description=(
                          "{'item': <timeline item handle>, 'comp_index': 1 | 'comp_name': str} or "
                          "{'effect': <effect handle>} or {'page': true} for the Fusion page comp"))],
                      params: Annotated[dict[str, Any] | None, Field(description=(
                          "add_tool {tool_id, name?, x?, y?}; delete_tool {name, confirm_token?}; set_inputs {tool, "
                          "inputs: {InputID: value}, time?}; get_inputs {tool, ids?, time?}; list_inputs {tool}; connect "
                          "{target_tool, input, source_tool}; set_text {text, tool?}; add_keyframes {tool, input, keys: "
                          "{frame: value}}; set_attrs {tool, attrs}"))] = None) -> dict[str, Any]:
    """Build and edit Fusion compositions (titles, motion graphics, masks, keys, effects). Every input change is read
    back per input. Find tool IDs and input IDs with fusion_catalog."""
    return await _safe(lambda: _run(lambda rt, app: routes.fusion_op(rt, app, target, op, params or {}), f"fusion:{op}"))


@mcp.tool(annotations=WRITE)
async def effects(action: Literal["list", "on_item", "add", "params", "set_params", "enable", "move", "remove"],
                  params: Annotated[dict[str, Any] | None, Field(description=(
                      "list {media: video|audio, query?}; on_item {item}; add {item, category: fusion|ofx|audio, "
                      "effect_id}; params {effect, tool?}; set_params {effect, inputs, tool?, time?}; enable {effect, "
                      "enabled}; move {effect, index}; remove {item, effects: [handles], confirm_token?}"))] = None
                  ) -> dict[str, Any]:
    """ResolveFX, OpenFX, Fusion and audio effects on timeline items (Resolve 21.1.2+ effects API): list what is
    installed, add, read and set parameters, enable/disable, reorder, remove."""
    return await _safe(lambda: _run(lambda rt, app: routes.effects_op(rt, app, action, params or {}), f"effects:{action}"))


@mcp.tool(annotations=WRITE)
async def grade(action: Literal["describe", "set_cdl", "set_lut", "set_node", "apply_drx", "auto_color",
                                "copy_grades", "grab_still"],
                params: Annotated[dict[str, Any] | None, Field(description=(
                    "describe {item, layer?}; set_cdl {item, node, slope, offset, power, saturation}; set_lut {item, "
                    "node, lut_path, layer?}; set_node {item, node, label?, color?, enabled?}; apply_drx {item, path, "
                    "grade_mode 0|1|2, all_layers?, confirm_token?}; auto_color {item}; copy_grades {item, targets, "
                    "confirm_token?}; grab_still {}"))] = None) -> dict[str, Any]:
    """Color page: read a clip's node graph (labels, LUTs, CDL, tools per node), set CDL/LUT/node state, apply a
    DRX grade, auto color, copy grades, grab stills. All writes are read back."""
    return await _safe(lambda: _run(lambda rt, app: routes.grade_op(rt, app, action, params or {}), f"grade:{action}"))


@mcp.tool(annotations=WRITE)
async def import_assets(kind: Literal["media", "timeline", "subtitles", "drx", "stills", "lut", "dctl", "fusion_macro",
                                      "fusion_comp"],
                        params: Annotated[dict[str, Any], Field(description=(
                            "media {paths, folder?}; timeline {path (AAF/EDL/XML/FCPXML/DRT/ADL/OTIO), name?, "
                            "import_source_clips?, source_clips_path?}; subtitles {path, folder?}; drx {item, path, "
                            "grade_mode?}; stills {paths}; lut|dctl {path, overwrite?, force?}; fusion_macro {path, overwrite?, category: Titles|"
                            "Transitions|Generators|Effects}; fusion_comp {item, path}"))]) -> dict[str, Any]:
    """Bring files into Resolve: media, timelines from interchange files, subtitles, DRX grades, stills, LUTs and DCTLs
    (installed to a namespaced folder in the LUT directory), Fusion macros/templates and .comp files. Read back."""
    return await _safe(lambda: _run(lambda rt, app: routes.import_op(rt, app, kind, params), f"import:{kind}", 300))


EXPORT_TYPES = {"otio": "EXPORT_OTIO", "drt": "EXPORT_DRT", "edl": "EXPORT_EDL", "aaf": "EXPORT_AAF",
                "fcp7": "EXPORT_FCP_7_XML", "fcpxml_1_8": "EXPORT_FCPXML_1_8", "fcpxml_1_9": "EXPORT_FCPXML_1_9",
                "fcpxml": "EXPORT_FCPXML_1_10", "fcpxml_1_10": "EXPORT_FCPXML_1_10", "csv": "EXPORT_TEXT_CSV",
                "tab": "EXPORT_TEXT_TAB", "ale": "EXPORT_ALE", "ale_cdl": "EXPORT_ALE_CDL",
                "hdr10_a": "EXPORT_HDR_10_PROFILE_A", "hdr10_b": "EXPORT_HDR_10_PROFILE_B",
                "dolby_vision_2_9": "EXPORT_DOLBY_VISION_VER_2_9", "dolby_vision_4_0": "EXPORT_DOLBY_VISION_VER_4_0",
                "dolby_vision_5_1": "EXPORT_DOLBY_VISION_VER_5_1"}
EXPORT_FIDELITY = {  # community round-trip measurements (see guide('interchange'))
    "drt": "Resolve's own format: keeps everything.",
    "fcpxml": "Loses clip colour, item and timeline markers; fades did not survive on 21.1.",
    "fcp7": "Loses clip colour and item markers, some transforms.",
    "aaf": "Loses clip colour and item markers, transforms. Subtype EXPORT_AAF_NEW or EXPORT_AAF_EXISTING.",
    "otio": "Good structure; source frames are timecode-absolute. Re-import can go offline without a media TC origin.",
    "edl": "Single video track cut list; only cross dissolves and linear speed. Subtype EXPORT_CDL/SDL/MISSING_CLIPS/NONE.",
}


def _render(rt: Runtime, app: Any, action: str, p: dict[str, Any]) -> dict[str, Any]:
    if action == "prepare":
        return routes.render_prepare(rt, app, p)
    if action == "start":
        job_ids = p.get("job_ids") or []
        rt.safety.require_confirmation({"render": job_ids}, p.get("confirm_token"),
                                       {"action": "start rendering", "jobs": job_ids,
                                        "project": rt.current_project_name(app),
                                        "note": "Writes media files to each job's target folder."})
        rt.safety.check_project(rt.current_project_name(app), "write")
        res = rt.invoke_sync(app, "project", "StartRendering", [job_ids] if job_ids else [], verify=False,
                             _pre_confirmed=True)
        res["note"] = ("StartRendering can return False while jobs still render; poll render_and_verify(action='status') "
                       "and confirm the file with action='verify'.")
        return res
    if action == "status":
        return {"ok": True, **routes.render_job_status(app, p["job_id"])}
    if action == "verify":
        st = routes.render_job_status(app, p["job_id"])
        return {"ok": True, "status": st["status"], "file": routes.verify_render_file(st["job"], p.get("expected_frames"))}
    if action == "export_timeline":
        fmt = str(p.get("format", "otio")).lower()
        const = EXPORT_TYPES.get(fmt)
        if not const:
            raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown format '{fmt}'.", fix=f"Formats: {sorted(EXPORT_TYPES)}")
        sub = p.get("subtype") or ("EXPORT_AAF_NEW" if fmt == "aaf" else "EXPORT_NONE")
        family = "fcpxml" if fmt.startswith("fcpxml") else fmt
        ext = {"otio": ".otio", "drt": ".drt", "edl": ".edl", "aaf": ".aaf", "fcp7": ".xml", "csv": ".csv",
               "tab": ".txt", "ale": ".ale", "ale_cdl": ".ale", "fcpxml": ".fcpxml"}.get(family, ".xml")
        tl_handle = p.get("timeline", "timeline")
        tl, _ = rt.handles.get(tl_handle, app)
        path = p.get("path") or str(rt.config.subdir("exports") /
                                    ("".join(c if c.isalnum() or c in "-_" else "_" for c in tl.GetName()) + ext))
        res = rt.invoke_sync(app, tl_handle, "Export", [path, {"$const": const}, {"$const": sub}], verify=False)
        from pathlib import Path as _P
        exists = _P(path).exists()
        res["verify"] = {"status": "verified" if exists else "silent_failure", "path": path,
                         "note": "FCPXML exports as a folder containing Info.fcpxml." if fmt.startswith("fcpxml") else None}
        res["fidelity"] = EXPORT_FIDELITY.get(family)
        return res
    if action == "formats":
        proj = app.GetProjectManager().GetCurrentProject()
        fmts = proj.GetRenderFormats() or {}
        out = {"formats": fmts}
        if p.get("format"):
            out["codecs"] = proj.GetRenderCodecs(p["format"]) or {}
        return {"ok": True, **out}
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be prepare, start, status, verify, formats or "
                                                "export_timeline.")


@mcp.tool(annotations=WRITE)
async def render_and_verify(action: Literal["prepare", "start", "status", "verify", "formats", "export_timeline"],
                            params: Annotated[dict[str, Any] | None, Field(description=(
                                "prepare {preset?, format?, codec?, target_dir?, name?, mark_in?, mark_out?, settings?}; "
                                "start {job_ids?, confirm_token?}; status {job_id}; verify {job_id, expected_frames?}; "
                                "formats {format?}; export_timeline {format: otio|drt|edl|aaf|fcp7|fcpxml|csv|ale|..., "
                                "timeline?, path?, subtype?}"))] = None) -> dict[str, Any]:
    """Deliver page: set up a render job (read back from the queue), start it (needs confirmation), poll it, and verify
    the output file on disk with ffprobe (frames, codec, size). Also exports a timeline as OTIO/DRT/EDL/AAF/XML/FCPXML/
    CSV/ALE for other apps, with what each format keeps or loses."""
    return await _safe(lambda: _run(lambda rt, app: _render(rt, app, action, params or {}), f"render:{action}", 120))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                      openWorldHint=False), structured_output=False)
async def export_frame(handle: str = "timeline", frame: int = 0, max_dimension: int = 1280,
                       format: Literal["png", "jpg"] = "png", thumbnails: list[int] | None = None,
                       include_image: bool = True) -> list[Any]:
    """Render one frame (timeline, timeline item, clip or photo) to an image and return it so you can look at it:
    the way to check titles, grades, framing and effects visually. frame is 0-based from the start of the object.
    thumbnails=[frames] exports a contact sheet instead (Resolve 21.2)."""
    async def go():
        res = await _run(lambda rt, app: routes.export_frame_op(rt, app, {
            "handle": handle, "frame": frame, "max_dimension": max_dimension, "format": format,
            "thumbnails": thumbnails}), "export_frame", 60)
        path = res.pop("_image_path", None)
        parts: list[Any] = [json.dumps(res)]
        if include_image and path:
            data, fmt = routes.encode_image(path)
            parts.insert(0, Image(data=data, format=fmt))
        return parts
    out = await _safe(go)
    return out if isinstance(out, list) else [json.dumps(out)]


@mcp.tool(annotations=WRITE)
async def project_backup(action: Literal["create", "list", "restore"] = "list", file: str | None = None,
                         name: str | None = None, reason: str | None = None,
                         confirm_token: str | None = None) -> dict[str, Any]:
    """Project safety net: export the current project to a .drp backup, list backups, or restore one as a NEW project
    (the original is never overwritten)."""
    return await _safe(lambda: _run(lambda rt, app: routes.backup_op(rt, app, action, {
        "file": file, "name": name, "reason": reason or "manual", "confirm_token": confirm_token}),
        f"backup:{action}", 300))


_last_ui = [0.0]


def _command(rt: Runtime, app: Any, action: str, p: dict[str, Any]) -> dict[str, Any]:
    if not rt.config.enable_ui:
        raise E.ResolveStudioError(E.FEATURE_DISABLED, "UI commands are disabled.",
                                   fix="Set RESOLVE_STUDIO_MCP_ENABLE_UI=1 (keyboard) and install the [ui] extra (UIA).")
    if action == "list":
        cat = routes.keyboard_catalog(rt, app)
        q = (p.get("query") or "").lower()
        rows = [c for c in cat if not q or q in json.dumps(c).lower()]
        return {"ok": True, **paginate(rows, p.get("limit", 100), p.get("cursor", 0))}
    if action == "uia_tree":
        return routes.uia_tree(int(p.get("depth", 3)), int(p.get("limit", 300)))
    if action == "run":
        combo = p.get("shortcut")
        if not combo and p.get("command"):
            match = [c for c in routes.keyboard_catalog(rt, app) if c["command"].lower() == p["command"].lower()]
            if not match:
                raise E.ResolveStudioError(E.NOT_FOUND, f"No shortcut for '{p['command']}'.",
                                           fix="command(action='list', query=...) shows commands with shortcuts.")
            combo = match[0]["shortcut"]
        if not combo:
            raise E.ResolveStudioError(E.BAD_ARGUMENTS, "Give command or shortcut.")
        routes.parse_shortcut(combo)
        rt.safety.require_confirmation({"shortcut": combo, "page": p.get("page")}, p.get("confirm_token"),
                                       {"action": "press keyboard shortcut in Resolve", "shortcut": combo,
                                        "command": p.get("command"), "page": app.GetCurrentPage(),
                                        "note": "Keystrokes cannot be read back; check the result with export_frame or "
                                                "state_snapshot."})
        if p.get("page"):
            app.OpenPage(p["page"])
            time.sleep(0.3)
        if not routes._foreground_is_resolve():
            raise E.ResolveStudioError(E.UI_NOT_FOREGROUND, "Resolve is not the foreground window.",
                                       fix="Bring Resolve to the front and repeat (a new confirm token is needed).")
        wait = 1.0 / max(rt.config.ui_rate_per_sec, 0.1) - (time.monotonic() - _last_ui[0])
        if wait > 0:
            time.sleep(wait)
        routes.send_shortcut(combo)
        _last_ui[0] = time.monotonic()
        rt.safety.audit({"tool": "command", "shortcut": combo, "command": p.get("command")})
        return {"ok": True, "pressed": combo, "verify": {"status": "unverifiable",
                                                          "next": "state_snapshot() or export_frame() to check"}}
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be list, run or uia_tree.")


@mcp.tool(annotations=DESTRUCTIVE)
async def command(action: Literal["list", "run", "uia_tree"] = "list",
                  params: Annotated[dict[str, Any] | None, Field(description=(
                      "list {query?}; run {command | shortcut, page?, confirm_token?}; uia_tree {depth?, limit?}"))] = None
                  ) -> dict[str, Any]:
    """Opt-in (RESOLVE_STUDIO_MCP_ENABLE_UI=1) last resort for features with no API: list Resolve's keyboard commands
    (from the current keyboard preset), press one shortcut (confirmed, Resolve must be in front, rate limited), or
    read the window's UI Automation tree (Windows, [ui] extra). Results cannot be read back automatically."""
    return await _safe(lambda: _run(lambda rt, app: _command(rt, app, action, params or {}), f"command:{action}"))


def _jobs(rt: Runtime, app: Any, action: str, p: dict[str, Any]) -> dict[str, Any]:
    if action == "list":
        return {"ok": True, "jobs": {k: {kk: vv for kk, vv in v.items() if kk != "result"} for k, v in rt.jobs.items()},
                "kinds": {k: {"method": v[0], "status": v[1]} for k, v in routes.ASYNC_KINDS.items()}}
    if action == "status":
        return routes.job_status(rt, app, p["job_id"])
    if action == "start":
        kind = p.get("kind")
        if kind not in routes.ASYNC_KINDS:
            raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"kind must be one of {sorted(routes.ASYNC_KINDS)}.")
        method = routes.ASYNC_KINDS[kind][0]
        return workflows.start_job(rt, app, kind, p.get("target", "timeline"), method, list(p.get("args") or []),
                                   p.get("confirm_token"))
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, "action must be list, status or start.")


@mcp.tool(annotations=WRITE)
async def async_jobs(action: Literal["list", "status", "start"] = "list",
                     params: Annotated[dict[str, Any] | None, Field(description=(
                         "status {job_id}; start {kind: transcribe|scene_cuts|smart_reframe|subtitles|slate, target, "
                         "args?}"))] = None) -> dict[str, Any]:
    """Long-running Resolve AI operations (21.1.1+ non-blocking): start one and poll its status until done."""
    return await _safe(lambda: _run(lambda rt, app: _jobs(rt, app, action, params or {}), f"jobs:{action}"))


@mcp.tool(annotations=RO)
async def guide(topic: Annotated[str, Field(description=(
        "'' for the overview; a page (media, cut, edit, fusion, color, fairlight, deliver, photo, ai); a recipe name; "
        "'quirks'; 'docs' (list local documentation sections) or a section id; a feature name; 'Class' or "
        "'Class.Method'; a TypedDict; a Fusion tool ID"))] = "") -> dict[str, Any]:
    """Explains Resolve and this server: what every page and feature does, its sub-features and options, which tool
    reaches it, step-by-step recipes, known 21.x quirks, and the Resolve documentation installed on this machine."""
    async def go():
        return {"ok": True, **knowledge.lookup(STATE.index(), topic)}
    return await _safe(go)

# =============================================================================================== workflow tools


def _wf(name: str):
    async def runner(params: dict[str, Any]) -> dict[str, Any]:
        timeout = 600 if name in ("rough_cut", "social_reformat") else 120
        return await _safe(lambda: _run(lambda rt, app: workflows.WORKFLOWS[name](rt, app, params), f"wf:{name}", timeout))
    return runner


@mcp.tool(annotations=WRITE)
async def rough_cut(cuts: Annotated[list[dict[str, Any]], Field(description=(
                        "[{clip: <clip handle or exact name>, in: <source frame>, out: <source frame, exclusive>, "
                        "track?: 1, media_type?: 1 video only | 2 audio only}]"))],
                    name: str | None = None, dry_run: bool = True) -> dict[str, Any]:
    """Build a NEW timeline from a list of source ranges, in order (assembly / rough cut / selects). Source timelines
    are never touched. Verifies the item count and total duration."""
    return await _wf("rough_cut")({"cuts": cuts, "name": name, "dry_run": dry_run})


@mcp.tool(annotations=DESTRUCTIVE)
async def markers_bulk(action: Literal["add", "delete", "list"], target: str = "timeline",
                       markers: Annotated[list[Any] | None, Field(description=(
                           "add: [{frame, color?, name?, note?, duration?, custom_data?}]; delete: [frame, ...]"))] = None,
                       dry_run: bool = True, confirm_token: str | None = None) -> dict[str, Any]:
    """Add, delete or list markers on a timeline, timeline item or clip in one go, with read-back. Colors: Blue, Cyan,
    Green, Yellow, Red, Pink, Purple, Fuchsia, Rose, Lavender, Sky, Mint, Lemon, Sand, Cocoa, Cream."""
    return await _wf("markers_bulk")({"action": action, "target": target, "markers": markers or [], "dry_run": dry_run,
                                      "confirm_token": confirm_token})


@mcp.tool(annotations=WRITE)
async def titles(text: str, template: str = "Text+", timecode: str | None = None,
                 inputs: Annotated[dict[str, Any] | None, Field(description=(
                     "Extra Text+ inputs, e.g. {'Size': 0.08, 'Font': 'Open Sans', 'Center': [0.5, 0.15]}"))] = None,
                 dry_run: bool = True) -> dict[str, Any]:
    """Insert a Fusion title at the playhead (or timecode) on the current timeline and set its text and style."""
    return await _wf("titles")({"text": text, "template": template, "timecode": timecode, "inputs": inputs,
                                "dry_run": dry_run})


@mcp.tool(annotations=WRITE)
async def captions(mode: Literal["auto", "srt"] = "auto", path: str | None = None,
                   settings: dict[str, Any] | None = None, dry_run: bool = True) -> dict[str, Any]:
    """Captions: 'auto' creates subtitles from the timeline audio (Studio AI, runs as a job); 'srt' imports a subtitle
    file into the Media Pool."""
    return await _wf("captions")({"mode": mode, "path": path, "settings": settings, "dry_run": dry_run})


@mcp.tool(annotations=WRITE)
async def multicam(action: Literal["create", "auto_align", "smart_switch", "flatten"],
                   clips: list[str] | None = None, items: list[str] | None = None, item: str | None = None,
                   options: dict[str, Any] | None = None, dry_run: bool = True,
                   confirm_token: str | None = None) -> dict[str, Any]:
    """Multicam: create a multicam clip from clips, auto-align timeline clips (by audio/timecode), run Multicam
    SmartSwitch (Studio AI), or flatten a multicam item."""
    return await _wf("multicam")({"action": action, "clips": clips or [], "items": items or [], "item": item,
                                  "options": options, "settings": options, "dry_run": dry_run,
                                  "confirm_token": confirm_token})


@mcp.tool(annotations=WRITE)
async def audio_cleanup(action: Literal["voice_isolation", "normalize", "analyze", "ripple_delete_silence", "modes"],
                        item: str | None = None, items: list[str] | None = None, track: int | None = None,
                        enabled: bool = True, amount: int = 100, options: dict[str, Any] | None = None,
                        dry_run: bool = True, confirm_token: str | None = None) -> dict[str, Any]:
    """Fairlight helpers: voice isolation on a clip or track, loudness normalization, level analysis, ripple delete
    silence, and the list of normalization modes."""
    return await _wf("audio_cleanup")({"action": action, "item": item, "items": items or [], "track": track,
                                       "enabled": enabled, "amount": amount, "options": options, "dry_run": dry_run,
                                       "confirm_token": confirm_token})


@mcp.tool(annotations=WRITE)
async def ai_ops(op: Literal["transcribe", "scene_cuts", "smart_reframe", "subtitles", "audio_classification",
                             "intellisearch", "slate", "motion_deblur"],
                 target: str | None = None, args: list[Any] | None = None, speaker_detection: bool | None = None,
                 dry_run: bool = True, confirm_token: str | None = None) -> dict[str, Any]:
    """DaVinci Neural Engine operations (Studio; some need Extras downloads): transcription, scene cut detection, smart
    reframe, subtitles from audio, audio classification, IntelliSearch analysis, slate analysis, motion deblur.
    Long ones return a job_id for async_jobs."""
    return await _wf("ai_ops")({"op": op, "target": target, "args": args, "speaker_detection": speaker_detection,
                                "dry_run": dry_run, "confirm_token": confirm_token})


@mcp.tool(annotations=WRITE)
async def social_reformat(width: int = 1080, height: int = 1920, timeline: str = "timeline", name: str | None = None,
                          smart_reframe: bool = True, dry_run: bool = True) -> dict[str, Any]:
    """Make a vertical/square version of a timeline: duplicates it (the original is untouched), sets the new
    resolution and optionally runs Smart Reframe on every video item."""
    return await _wf("social_reformat")({"width": width, "height": height, "timeline": timeline, "name": name,
                                         "smart_reframe": smart_reframe, "dry_run": dry_run})

# =============================================================================================== opt-in script tool


def _script(rt: Runtime, app: Any, code: str, confirm_token: str | None) -> dict[str, Any]:
    rt.safety.require_confirmation({"script": code}, confirm_token,
                                   {"action": "run Python in the server with full Resolve API access",
                                    "project": rt.current_project_name(app), "code": code[:4000],
                                    "note": "Not validated, not read back, no automatic backup."})
    rt.safety.check_project(rt.current_project_name(app), "write")
    backup = rt.backup_project(app, "script")
    pm = app.GetProjectManager()
    proj = pm.GetCurrentProject()
    env = {"resolve": app, "pm": pm, "project": proj, "pool": proj.GetMediaPool() if proj else None,
           "timeline": proj.GetCurrentTimeline() if proj else None, "result": None}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(code, "<resolve-studio-script>", "exec"), env)  # noqa: S102 - opt-in, confirmed, audited
    rt.safety.audit({"tool": "script", "project": rt.current_project_name(app), "chars": len(code)})
    return {"ok": True, "stdout": buf.getvalue()[-20000:], "result": routes._jsonable(env.get("result")),
            "backup": backup}


def _register_script_tool() -> None:
    @mcp.tool(annotations=DESTRUCTIVE)
    async def script(code: Annotated[str, Field(description=(
                         "Python run with resolve, pm, project, pool, timeline in scope; set `result` to return data"))],
                     confirm_token: str | None = None, timeout_s: float = 60) -> dict[str, Any]:
        """Opt-in escape hatch (RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1): run Python against the Resolve API. Every run needs
        confirmation and makes a .drp backup first. Prefer the typed tools."""
        return await _safe(lambda: _run(lambda rt, app: _script(rt, app, code, confirm_token), "script", timeout_s))


if STATE.config.enable_script:
    _register_script_tool()

# =============================================================================================== resources & prompts


@mcp.resource("resolve-studio://overview", mime_type="application/json")
def res_overview() -> str:
    """What this server can do and how to start."""
    return json.dumps(knowledge.overview(STATE.index()), indent=1)


@mcp.resource("resolve-studio://pages/{page}", mime_type="text/markdown")
def res_page(page: str) -> str:
    """Guide for one Resolve page: features, sub-features, and the tool for each."""
    return knowledge.pages().get(page.lower(), f"No guide for '{page}'. Pages: {sorted(knowledge.pages())}")


@mcp.resource("resolve-studio://recipes/{name}", mime_type="text/markdown")
def res_recipe(name: str) -> str:
    """Step-by-step tool sequence for a common job."""
    return knowledge.recipes().get(name, f"No recipe '{name}'. Recipes: {sorted(knowledge.recipes())}")


@mcp.resource("resolve-studio://quirks", mime_type="application/json")
def res_quirks() -> str:
    """Known DaVinci Resolve 21.x scripting quirks and workarounds."""
    return json.dumps(knowledge.quirks(), indent=1)


@mcp.resource("resolve-studio://api/{name}", mime_type="application/json")
def res_api(name: str) -> str:
    """API class, Class.Method or TypedDict description from the local index."""
    return json.dumps(knowledge.lookup(STATE.index(), name), indent=1, default=str)


@mcp.prompt()
def plan_edit(goal: str) -> str:
    """Plan an edit in Resolve safely, step by step."""
    return (f"Goal: {goal}\n\n1. Call status() and state_snapshot(depth=2).\n2. Use capabilities(query=...) and guide(...) "
            "to choose tools; prefer workflow tools.\n3. Run each workflow with dry_run=true, show me the plan, then run it "
            "with dry_run=false.\n4. After each write check verify.status; use export_frame to check visuals.\n5. Never "
            "send a confirm_token without showing me the preview first.")


@mcp.prompt()
def match_look(reference_still: str, items: str) -> str:
    """Match a grade across clips using stills/DRX and CDL, with visual checks."""
    return (f"Reference: {reference_still}. Clips: {items}.\nUse guide('color') first. Read each clip with "
            "grade(action='describe'), export_frame before and after each change, prefer CDL and DRX over node edits, "
            "and report verify statuses.")


@mcp.prompt()
def deliver(spec: str) -> str:
    """Render a deliverable and prove the file is correct."""
    return (f"Deliverable spec: {spec}.\nUse render_and_verify(action='formats') to pick format/codec, 'prepare', show me "
            "the job, 'start' only after I confirm, poll 'status', then 'verify' and report the ffprobe results.")


def main() -> None:
    mcp.run()


__all__ = ["mcp", "main", "STATE", "ALIASES", "_items"]

if __name__ == "__main__":
    main()
