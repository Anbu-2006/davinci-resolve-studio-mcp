"""core: connection, help, pages, projects, project settings, backups."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import __version__, apiflags, cards, docpages, instance, knowledge, motion_intent
from ..connection import resolve_process_running
from ..engine import UNTITLED, Ctx
from ..errors import ResolveError, need
from ..index import summary
from ..registry import tool
from ..serialize import page as paginate
from .common import JOBS, AsyncCtx, Confirm, job_status, missing, settings_write

# The server's instructions do not reach every AI (not in Claude chat), so the first answer of status repeats the five most important ones.
RULES = (
    "1. Search first: capabilities('what you want to do') finds the tool and shows how to call it.",
    "2. Motion (pop, slide, fade, easing) is made in Fusion, not with a fixed value of set_item.",
    "3. Use handles (tl:, ti:, mpi:) from the answers. Never 'current'.",
    "4. Look before you say it is done: export_frame or contact_sheet at several moments.",
    "5. One writer: no other program or AI changes this project at the same time.",
)
START = (
    "New here? learn topic='motion-graphics' (or learn without a topic for all pages): the manual of this server.",
    "Editor's contract (12 lines, each with its check): learn topic='contract'.",
    "Animation in 6 calls: status, begin_work_session, place_title, animate, preview_animation, end_work_session.",
    "Recipes A to P: run_recipe recipe='a' comp='fc:...'.",
)
Page = Literal["media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo"]


@tool("core")
async def status(a: AsyncCtx) -> dict[str, Any]:
    """Connection check of DaVinci Resolve: whether it is connected, its version, the open page, project and timeline, whether the
    project may be changed, which toolsets are on, and where backups and logs are. Never starts Resolve."""
    cfg, rt = a.config, a.rt

    def look(c: Ctx) -> dict[str, Any]:
        proj = c.api(c.pm, "ProjectManager.GetCurrentProject")
        tl = c.api(proj, "Project.GetCurrentTimeline") if proj else None
        name = proj.GetName() if proj else None
        return {
            "product": c.api(c.app, "Resolve.GetProductName"),
            "version": c.api(c.app, "Resolve.GetVersionString"),
            "page": c.api(c.app, "Resolve.GetCurrentPage"),
            "project": name,
            "timeline": c.ref(tl, "Timeline"),
            "project_may_be_changed": bool(name) and cfg.project_allowed(name) and instance.writable(cfg.readonly),
        }

    out: dict[str, Any] = {
        "rules": list(RULES),
        "start_here": list(START),
        "server": f"resolve-studio-mcp {__version__}",
        "python": sys.version.split()[0],
    }
    out["app"] = a.client["key"]
    try:
        out["resolve"] = await a.run(look, timeout=10)
        out["connected"] = True
    except ResolveError as exc:
        out["connected"], out["problem"] = False, exc.to_dict()
        out["resolve_process_running"] = resolve_process_running()
    out["settings"] = {
        "allowed_projects": cfg.projects or "none: set RESOLVE_STUDIO_MCP_PROJECTS to allow changes",
        "readonly": not instance.writable(cfg.readonly),
        "writer": instance.writer_state(),
        "toolsets": list(cfg.toolsets),
        "fusion_scripts": cfg.enable_script,
        "network": cfg.enable_network,
        "keyboard": cfg.enable_ui,
        "look_at_window": cfg.enable_ui_look,
        "background_ui": cfg.background_ui,
        "background_ui_actions_proven": cfg.background_ui_proven,
        "foreground_burst": cfg.foreground_burst,
        "midi": cfg.midi,
    }
    other = instance.other_writer()
    if other is not None:  # 2.3, MCP09
        out["second_instance"] = (
            f"Another resolve-studio server (process {other['pid']}) holds the writer lock; this one only reads until it is closed. "
            "Close the other app's connection (or its chat) to change things here."
        )
    out["metrics"] = call_metrics(list(rt.traces))  # 2.3: per tool count, p50/p95 ms and failures since the server started
    out["protocol"] = a.client.get("protocol")
    out["folders"] = {"output": str(cfg.output_dir), "backups": str(cfg.data_dir / "backups"), "logs": str(cfg.data_dir / "logs")}
    out["backups_this_session"] = list(rt.backed_up.values())
    out["busy"] = rt.conn.busy_info()
    out["api_methods_known"] = rt.index.stats().get("methods", 0)
    out["api_file"] = {"found": rt.index.available}
    if not rt.index.available:
        out["api_file"]["fix"] = "Install DaVinci Resolve Studio 21.1 or newer; until then most tools cannot run."
    return out


@tool("core")
async def guide(
    a: AsyncCtx,
    topic: Annotated[
        str,
        Field(
            description=(
                "'' = overview; a page (media, cut, edit, fusion, color, fairlight, deliver, photo, ai, interchange); a recipe name; a skill such as 'edit-plan' or 'skill:captions'; "
                "'quirks' = known Resolve problems; 'docs' = list of Resolve documentation on this PC, or one section id; a feature; "
                "'Class' or 'Class.Method'; a Fusion tool ID; any id from capabilities, e.g. 'tool:render_timeline' or 'effect:...'"
            )
        ),
    ] = "",
) -> dict[str, Any]:
    """Explains how Resolve and this server work: every page and feature, which tool does it, its options and limits, and
    step-by-step recipes. Use it when you are not sure how to do something. Works without Resolve running."""
    return knowledge.lookup(a.rt.index, topic)


@tool("core")
async def capabilities(
    a: AsyncCtx,
    query: Annotated[str, Field(description="What you want to do, in plain words. Empty: list everything that fits the filters")] = "",
    kinds: Annotated[
        list[str],
        Field(
            description=(
                "Only these: task, tool, effect, transition, title, generator, render_format, render_codec, preset, keyboard_command, menu_item, "
                "fusion_tool, fusion_input, fusion_action, setting_key, api_method, feature, ai_feature, native_mcp_tool, doc"
            )
        ),
    ] = [],  # noqa: B006
    page: Literal["", "media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo"] = "",
    route: Annotated[str, Field(description="Only this way: tool, api, fusion, effects, file, keyboard, uia, vision, none")] = "",
    status: Annotated[str, Field(description="Part of the live status, e.g. passed or untested")] = "",
    detail: Annotated[Literal["name", "summary", "full"], Field(description="name: only ids; full: with the help page (5 at most)")] = "summary",
    limit: Annotated[int, Field(ge=1, le=100)] = 8,
    cursor: int = 0,
) -> dict[str, Any]:
    """Search: find the right tool, effect, command or setting for any editing task, in plain words ('make it vertical', 'duck the music').
    Gives the call to use, says if something is only partly possible or not possible, and what to do instead. Works without Resolve running."""
    index = a.rt.index
    if kinds or page or route or status or cursor or not query.strip():
        found = index.browse(query, kinds, page, route, status)
    else:
        found = index.search(query, max(limit, 8) + 1)
    if not kinds or "feature" in kinds:
        route_rung = {"api": "api", "fusion_script": "fusion", "fusion_button": "fusion", "fusion_action": "fusion",
                      "file": "file", "outside_tool": "outside", "burst_key": "keyboard", "burst_pointer": "uia",
                      "uia_bg": "uia", "post_bg": "uia", "vision_bg": "vision", "hand_off": "none"}  # fmt: skip
        extra = []
        card_limit = max(limit, 8) if query.strip() else 1000
        for card in cards.search(query, limit=card_limit):
            if page and card["page"] != page:
                continue
            rung = card["routes"][0]["rung"]
            if route and route_rung.get(rung, "tool") != route:
                continue
            if status and status not in card["last_live"]["result"]:
                continue
            extra.append(
                {
                    "type": "feature", "id": f"card:{card['id']}", "what": card["title"], "page": card["page"],
                    "call": card["routes"][0]["call"] if card["routes"][0]["call"] != "-" else card["hand_off_text"],
                    "live_result": card["last_live"]["result"], "chat_ok": card["chat_ok"],
                }
            )  # fmt: skip
        found = [*extra, *found] if not query.strip() and "feature" in kinds else [*found, *extra]
    total, hits = len(found), found[cursor : cursor + limit]
    best = next((r for r in hits if r["type"] == "task"), None)
    out: dict[str, Any] = {"query": query}
    if detail == "name":
        out["results"] = [r["id"] for r in hits]
    elif detail == "full":
        out["results"] = [{**summary(r), **(docpages.page(index, r["id"]) or {})} for r in hits[:5]]
    else:
        out["results"] = [summary(r) for r in hits]
    if detail != "name":
        from .. import live_reach

        for row in out["results"]:
            if not isinstance(row, dict):
                continue
            if row.get("type") == "feature":
                card = live_reach.for_feature(str(row.get("what") or row.get("feature") or row.get("id") or ""))
                if card:
                    row["feature_card"] = card  # the card is the source: rung, chat use and the words for a person
            name = row.get("tool") or (row.get("id", "")[5:] if str(row.get("id", "")).startswith("tool:") else None)
            seen = live_reach.live(name)
            if seen:
                row["coverage"] = seen  # reached with proof, ui_only, person_only, broken or not_tested
    if not query.strip() or re.search(r"\b(api|flags?|versions?|supported)\b", query, re.I):
        out["resolve_api"] = apiflags.summary(index, a.rt.conn.version)  # newer methods: there, or the fallback the tools use
    if best is not None and best["possible"] != "yes":
        out["note"] = f"'{best['task']}' is {'only partly' if best['possible'] == 'partly' else 'not'} possible by script: {best['how']}"
    shown = min(limit, 5) if detail == "full" else limit
    if cursor + shown < total:
        out["next_cursor"] = cursor + shown
    if hits:
        out["more"] = "guide(topic='<id>') opens the help page."
    if motion_intent.wants_motion(query):
        out["for_motion"] = (
            "For motion use animate (ready motions), set_keys (your own keys with easing) or fusion_build (a graph); look with preview_animation. A fixed value of set_item never moves."
        )
    return out


@tool("core", title="Job status")
def async_jobs(c: Ctx, job: Literal["transcribe", "slate", "scene_cuts", "smart_reframe", "subtitles"]) -> dict[str, Any]:
    """Progress of a long Resolve job started by analyze_media, analyze_timeline or reframe_timeline."""
    finished, percent, info = job_status(c, job)
    return {"job": job, "finished": finished, "percent": percent, "status": info, "next": JOBS[job][1] if finished else "Ask again in a few seconds."}


@tool("core")
def get_page(c: Ctx) -> dict[str, Any]:
    """Which Resolve page is open now (media, cut, edit, fusion, color, fairlight, deliver or photo)."""
    return {"page": c.api(c.app, "Resolve.GetCurrentPage")}


@tool("core")
def open_page(c: Ctx, page: Page) -> dict[str, Any]:
    """Switch Resolve to another page. Some actions only work on a certain page. Stop playback first."""
    c.api(c.app, "Resolve.OpenPage", page)
    now = c.api(c.app, "Resolve.GetCurrentPage")
    return {"page": now, "opened": now == page}


_DATABASE_TO_LIBRARY = {"Disk": "Local", "PostgreSQL": "Network"}
_LIBRARY_TO_DATABASE = {v: k for k, v in _DATABASE_TO_LIBRARY.items()}


def _database_view(library: dict[str, Any] | None) -> dict[str, Any] | None:
    """Map the native 21.2.1 response back to the existing database tool contract."""
    if library is None:
        return None
    kind = library.get("ProjectLibraryType")
    return {
        "DbType": _LIBRARY_TO_DATABASE.get(kind, kind),
        "DbName": library.get("ProjectLibraryName"),
        **{key: library[key] for key in ("IpAddress",) if key in library},
    }


@tool("core", offline=True)
def list_projects(c: Ctx, what: Literal["projects", "databases", "backups"] = "projects", details: bool = False) -> dict[str, Any]:
    """Projects and folders in the current project folder, the project databases, or the .drp backups this server made.
    details=true adds dates and notes."""
    if what == "backups":
        folder = c.rt.config.data_dir / "backups"
        files = sorted(folder.glob("*.drp"), key=lambda f: f.stat().st_mtime, reverse=True) if folder.is_dir() else []
        return {"folder": str(folder), **paginate([{"file": str(f), "bytes": f.stat().st_size} for f in files], 50)}
    if what == "databases":
        pm = c.pm
        if c.supported(pm, "ProjectManager", "GetCurrentProjectLibrary") and c.supported(pm, "ProjectManager", "GetProjectLibraryList"):
            current = c.api(pm, "ProjectManager.GetCurrentProjectLibrary")
            libraries = c.api(pm, "ProjectManager.GetProjectLibraryList") or []
            return {"current": _database_view(current), "databases": [_database_view(library) for library in libraries]}
        return {"current": c.api(pm, "ProjectManager.GetCurrentDatabase"), "databases": c.api(pm, "ProjectManager.GetDatabaseList")}
    out = {
        "folder": c.api(c.pm, "ProjectManager.GetCurrentFolder"),
        "open_project": c.project_name(),
        "projects": c.api(c.pm, "ProjectManager.GetProjectListInCurrentFolder") or [],
        "folders": c.api(c.pm, "ProjectManager.GetFolderListInCurrentFolder") or [],
    }
    if details:
        out["details"] = c.json(c.api(c.pm, "ProjectManager.GetProjectAttributesInCurrentFolder"))
        out["last_modified"] = {n: c.api(c.pm, "ProjectManager.GetProjectLastModifiedTime", n) for n in out["projects"][:100]}
    return out


def leave_project(c: Ctx, why: str) -> None:
    """Before another project takes over: save the open one if it may be changed, otherwise ask, because unsaved work is lost."""
    name = c.project_name()
    if name is None:
        return
    if c.rt.config.project_allowed(name) and name != UNTITLED:
        c.session_backup()
        c.api(c.pm, "ProjectManager.SaveProject")
    else:
        c.ask(why, warning=f"Unsaved changes in '{name}' will be lost, because this server may not save that project.")


@tool("core", destructive=True, timeout=300)
def project_manager(
    c: Ctx,
    action: Literal[
        "create",
        "load",
        "save",
        "close",
        "rename",
        "export",
        "import",
        "archive",
        "restore",
        "delete",
        "create_folder",
        "delete_folder",
        "open_folder",
        "parent_folder",
        "root_folder",
        "set_database",
    ],
    name: Annotated[str, Field(description="Project or folder name")] = "",
    file_path: Annotated[str, Field(description=".drp or .dra file for export, import, archive and restore")] = "",
    media_path: Annotated[str, Field(description="create: folder for the project's media")] = "",
    include_stills_and_luts: bool = True,
    include_media: bool = True,
    include_render_cache: bool = False,
    include_proxies: bool = False,
    database: Annotated[dict[str, Any] | None, Field(description="{DbType: Disk|PostgreSQL, DbName, IpAddress?}")] = None,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Create, open, save, close, rename, export, import, archive, restore or delete projects, and move between project folders
    and databases. Only projects on the allow-list can be created, changed or deleted. The open project is saved first when
    another one takes over. Deleting, and leaving a project that cannot be saved, need the user's agreement."""
    pm, safety = c.pm, c.rt.safety
    path = str(Path(file_path).expanduser()) if file_path else ""
    if action in ("create", "import", "restore", "rename", "delete"):
        name = name or (Path(path).stem if action in ("import", "restore") else "")
        missing(name=name)
        safety.check_project(name)
    if action == "create":
        leave_project(c, f"create project '{name}'")
        proj = c.api(pm, "ProjectManager.CreateProject", name, media_path or None)
        need(proj, "CALL_FAILED", f"Resolve did not create '{name}'.", "Choose a name that is not in use yet.")
        return {"created": name, "open_project": c.project_name()}
    if action == "load":
        missing(name=name)
        if c.project_name() == name:
            return {"open_project": name, "already_open": True}
        leave_project(c, f"open project '{name}'")
        proj = c.api(pm, "ProjectManager.LoadProject", name, approved=True)
        need(proj, "NOT_FOUND", f"Resolve could not open '{name}'.", "List the projects and check the folder and the name.")
        return {"open_project": c.project_name()}
    if action == "save":
        c.require_project()
        return {"saved": c.api(pm, "ProjectManager.SaveProject"), "project": c.project_name()}
    if action == "close":
        closing = c.project_name()
        leave_project(c, f"close project '{closing}'")
        c.api(pm, "ProjectManager.CloseProject", c.project, approved=True)
        return {"closed": closing, "open_project": c.project_name()}
    if action == "rename":
        return {"renamed": c.put(c.project, "Project.SetName", name)}
    if action in ("export", "archive"):
        missing(file_path=path)
        target = name or need(c.project_name(), "NO_PROJECT", "No project is open in Resolve.")
        if action == "export":
            c.api(pm, "ProjectManager.ExportProject", target, path, include_stills_and_luts)
        else:
            c.api(pm, "ProjectManager.ArchiveProject", target, path, include_media, include_render_cache, include_proxies)
        return {"project": target, "file": path, "exists": Path(path).exists()}
    if action in ("import", "restore"):
        missing(file_path=path)
        need(Path(path).exists(), "NOT_FOUND", f"There is no file {path}.")
        if action == "import":
            c.api(pm, "ProjectManager.ImportProject", path, name)
        else:
            c.api(pm, "ProjectManager.RestoreProject", path, name)
        return {"imported_as": name, "listed": name in (c.api(pm, "ProjectManager.GetProjectListInCurrentFolder") or [])}
    if action == "delete":
        need(c.project_name() != name, "BAD_ARGUMENTS", "The open project cannot be deleted.", "Open another project first.")
        c.ask(f"delete project '{name}' for good", project_to_delete=name)
        c.api(pm, "ProjectManager.DeleteProject", name)
        return {"deleted": name, "still_listed": name in (c.api(pm, "ProjectManager.GetProjectListInCurrentFolder") or [])}
    if action == "create_folder":
        missing(name=name)
        return {"created": c.api(pm, "ProjectManager.CreateFolder", name)}
    if action == "delete_folder":
        missing(name=name)
        c.ask(f"delete project folder '{name}' and every project in it")
        c.api(pm, "ProjectManager.OpenFolder", name)
        inside = c.api(pm, "ProjectManager.GetProjectListInCurrentFolder") or []
        deeper = c.api(pm, "ProjectManager.GetFolderListInCurrentFolder") or []
        c.api(pm, "ProjectManager.GotoParentFolder")
        need(not deeper, "BAD_ARGUMENTS", f"Folder '{name}' contains other folders.", "Delete the inner folders first.")
        for project in inside:
            safety.check_project(project)
        return {"deleted": c.api(pm, "ProjectManager.DeleteFolder", name), "projects_in_it": inside}
    if action == "set_database":
        missing(database=database)
        use_library = c.supported(pm, "ProjectManager", "SetCurrentProjectLibrary") and c.supported(pm, "ProjectManager", "GetCurrentProjectLibrary")
        if use_library:
            kind, db_name = database.get("DbType"), database.get("DbName")
            need(
                kind in ("Disk", "PostgreSQL") and isinstance(db_name, str) and db_name.strip(),
                "BAD_ARGUMENTS",
                "Use DbType Disk or PostgreSQL and a nonempty DbName. Cloud library switching is not supported by this tool.",
            )
            library = {"ProjectLibraryType": _DATABASE_TO_LIBRARY[kind], "ProjectLibraryName": db_name}
            if "IpAddress" in database:
                need(isinstance(database["IpAddress"], str), "BAD_ARGUMENTS", "IpAddress must be a string.")
                library["IpAddress"] = database["IpAddress"]
        leave_project(c, "switch the project database")
        c.ask("switch the project database (this closes the open project)", database=database)
        if use_library:
            c.api(pm, "ProjectManager.SetCurrentProjectLibrary", library)
            return {"database": _database_view(c.api(pm, "ProjectManager.GetCurrentProjectLibrary"))}
        c.api(pm, "ProjectManager.SetCurrentDatabase", database)
        return {"database": c.api(pm, "ProjectManager.GetCurrentDatabase")}
    if action == "open_folder":
        missing(name=name)
        c.api(pm, "ProjectManager.OpenFolder", name)
    elif action == "parent_folder":
        c.api(pm, "ProjectManager.GotoParentFolder")
    else:
        c.api(pm, "ProjectManager.GotoRootFolder")
    return {"folder": c.api(pm, "ProjectManager.GetCurrentFolder")}


@tool("core", write=True)
def project_backup(c: Ctx) -> dict[str, Any]:
    """Save the open project and keep a .drp copy in the backup folder, so there is always a point to go back to.
    Restore a copy with project_manager action=import and a new name."""
    c.rt.safety.check_readonly()
    c.rt.safety.check_project(need(c.project_name(), "NO_PROJECT", "No project is open in Resolve."))
    path = c.make_backup("project_backup")
    c.rt.backed_up.setdefault(c.api(c.project, "Project.GetUniqueId"), path)
    return {"saved": c.project_name(), "backup": path}


@tool("core")
def get_project_settings(
    c: Ctx, contains: Annotated[str, Field(description="Only settings whose name contains this, e.g. 'resolution'")] = ""
) -> dict[str, Any]:
    """Settings of the open project (resolution, frame rate, color management, render cache...)."""
    settings = c.api(c.project, "Project.GetSettings") or {}
    return {"project": c.project_name(), "settings": c.json({k: v for k, v in settings.items() if contains.lower() in k.lower()})}


@tool("core", write=True)
def set_project_settings(
    c: Ctx,
    settings: Annotated[
        dict[str, Any],
        Field(description=("{name: value}, e.g. {'timelineResolutionWidth': '1920', 'timelineFrameRate': '24'}. Names as in get_project_settings.")),
    ],
) -> dict[str, Any]:
    """Change project settings. Each one is written separately and read back, so the result says which ones really changed.
    The frame rate cannot change once the project has timelines with clips."""
    return {"results": settings_write(c, c.project, "Project", settings)}


MODES = {"all": "KEYFRAME_MODE_ALL", "color": "KEYFRAME_MODE_COLOR", "sizing": "KEYFRAME_MODE_SIZING"}


@tool("core", write=True)
def keyframe_mode(c: Ctx, mode: Literal["", "all", "color", "sizing"] = "") -> dict[str, Any]:
    """Read (no mode) or choose what keyframes record on the Color page: everything, only color, or only sizing."""
    if mode:
        return {"mode": mode, "verify": c.put(c.app, "Resolve.SetKeyframeMode", c.const(MODES[mode]))}
    now = c.api(c.app, "Resolve.GetKeyframeMode")
    return {"mode": next((k for k, v in MODES.items() if getattr(c.app, v, None) == now), now)}


def call_metrics(traces: list[dict[str, Any]], top: int = 10) -> dict[str, Any]:
    """The busiest tools of this server run: calls, p50 and p95 duration (ms), failures, the last error code."""
    by: dict[str, list[dict[str, Any]]] = {}
    for t in traces:
        by.setdefault(t["tool"], []).append(t)
    rows = []
    for name, ts in sorted(by.items(), key=lambda kv: -len(kv[1]))[:top]:
        ms = sorted(t.get("ms", 0) for t in ts)
        failed = [t for t in ts if t.get("status") in ("failed", "blocked")]
        rows.append({"tool": name, "calls": len(ts), "p50_ms": ms[len(ms) // 2], "p95_ms": ms[min(len(ms) - 1, int(len(ms) * 0.95))],
                     "failed": len(failed), "last_error": failed[-1].get("code") if failed else None})  # fmt: skip
    return {"calls": len(traces), "busiest": rows}


# ------------------------------------------------------------------------------------ H.1 start here
@tool("core", offline=True, timeout=10)
async def start_here(a: AsyncCtx) -> dict[str, Any]:
    """Start here: rules, map and next step. The rules, the chat limits, a map of the toolsets, this server's certification level,
    what is remembered about the person, open jobs and approvals, and exactly ONE next call. Call it first in every chat."""
    from .. import certify, memory, starthere

    cfg, rt = a.config, a.rt
    rt.__dict__["started_here"] = True  # half of this chat's preflight (H.4)
    state: dict[str, Any] = {"stopped": (cfg.data_dir / "STOPPED").is_file() or cfg.readonly}
    state["approvals_waiting"] = sum(1 for r in rt.broker.list() if r.get("state") == "waiting")
    try:
        state["jobs_running"] = [j["id"] for j in rt.jobq.list(20) if j["state"] in ("queued", "waiting_resources", "running")]
    except Exception:  # noqa: BLE001 - no job store yet
        state["jobs_running"] = []
    state["connected"] = bool(resolve_process_running())
    project = ""
    if state["connected"]:
        try:
            project = await a.run(lambda c: c.project_name(), timeout=5) or ""
        except ResolveError:
            state["connected"] = False
    state["certified"] = certify.level(cfg.data_dir, __version__)
    state["certification_required"] = cfg.require_certification
    state["memory"] = memory.summary(cfg.data_dir, project)
    state["needs_you"] = (["the kill switch is on: the person re-arms it at the PC"] if state["stopped"] else []) + (
        [f"{state['approvals_waiting']} approval(s) wait for the person"] if state["approvals_waiting"] else []
    )
    return starthere.build(state)
