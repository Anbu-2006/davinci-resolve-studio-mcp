"""advanced: the raw API (switched off by default), presets, Extras, cloud projects, card cloning, keyboard commands."""

from __future__ import annotations

import platform
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import knowledge
from ..engine import Ctx
from ..errors import ResolveError, need
from ..indexer import classify_risk
from ..registry import tool
from ..serialize import page as paginate
from .common import AsyncCtx, Confirm, missing

NEVER = {"Quit", "DisableBackgroundTasksForCurrentResolveSession"}  # not through call: they disturb the user's whole session
ROOTS = {
    "resolve": "Resolve",
    "project_manager": "ProjectManager",
    "project": "Project",
    "media_pool": "MediaPool",
    "media_storage": "MediaStorage",
    "timeline": "Timeline",
    "gallery": "Gallery",
    "item": "TimelineItem",
}


def walk_path(c: Ctx, path: str) -> tuple[Any, str]:
    """'timeline', 'ti:...', or a chain of getters without arguments such as 'project.GetMediaPool.GetRootFolder' or 'item.GetEffects(ofx)[0]'."""
    first, *rest = path.split(".") if path.split(":")[0] not in ("ti", "tl", "mpi", "fld", "pal", "pai") else [path]
    if first in ROOTS:
        kind = ROOTS[first]
        obj = {
            "resolve": lambda: c.app,
            "project_manager": lambda: c.pm,
            "project": lambda: c.project,
            "media_pool": lambda: c.pool,
            "media_storage": lambda: c.storage,
            "timeline": c.timeline,
            "gallery": lambda: c.gallery,
            "item": lambda: c.item("current"),
        }[first]()
    else:
        kinds = ("Timeline", "TimelineItem", "MediaPoolItem", "Folder", "PhotoAlbum", "PhotoAlbumItem")
        obj, kind = c.any(first, kinds)
    for step in rest:
        idx = None
        if step.endswith("]"):
            step, _, num = step[:-1].partition("[")
            idx = int(num)
        arg: list[Any] = []
        if step.endswith(")"):
            step, _, text = step[:-1].partition("(")
            arg = [int(t) if t.lstrip("-").isdigit() else t for t in (x.strip() for x in text.split(","))] if text else []
        need(classify_risk(step) == "safe" and step.startswith("Get"), "BAD_ARGUMENTS", f"'{step}' is not a getter.")
        info = c.rt.index.method(kind, step)
        obj = getter(c, obj, kind, step, arg)
        if idx is not None:
            need(isinstance(obj, (list, tuple)) and 0 <= idx < len(obj), "NOT_FOUND", f"There is no element {idx} in {step}.")
            obj = obj[idx]
        kind = c.rt.index.kind_from_annotation((info or {}).get("returns")) or "Object"
    return need(obj, "NOT_FOUND", f"'{path}' leads to nothing."), kind


def getter(c: Ctx, obj: Any, kind: str, method: str, args: list[Any]) -> Any:
    return c.api(obj, kind + "." + method, *args)


@tool("advanced")
async def api_describe(
    a: AsyncCtx,
    object: Annotated[
        str, Field(description=("A class ('Timeline'), a method ('Timeline.AddMarker'), or a type ('RenderSettings'); empty lists the classes"))
    ] = "",
) -> dict[str, Any]:
    """Resolve's API as this PC has it: the methods of a class, or the exact parameters, types, limits and known problems of a method.
    Works without Resolve running."""
    index = a.rt.index
    need(index.available, "INDEX_MISSING", "Resolve's API file was not found on this PC.")
    if not object:
        return {"classes": {n: len(i.get("methods", [])) for n, i in index.classes.items() if i.get("methods")}, "types": sorted(index.typed_dicts)}
    if object in index.classes:
        return {
            "class": object,
            "methods": [f"{m['signature']} -> {m['returns']}" for m in index.methods_of(object)],
            **{k: v for k, v in (index.describe_class(object) or {}).items() if k in ("doc", "obtained_from")},
        }
    return knowledge.lookup(index, object)


def guard_raw(c: Ctx, kind: str, method: str, args: list[Any]) -> None:
    """Extra rules for calls the AI composed itself."""
    risk = classify_risk(method)
    if risk in ("safe", "nav", "export"):
        return
    if kind == "ProjectManager":  # these name their project in the arguments
        names = [x for x in args if isinstance(x, str) and "\\" not in x and "/" not in x]
        for n in names[:1] or [c.project_name()]:
            c.rt.safety.check_project(n)
    if kind in ("Resolve", "ProjectManager"):
        c.ask(f"call {kind}.{method}", arguments=c.json(args))
    if kind in ("Timeline", "TimelineItem", "Graph", "Effect") and c.pinned is None:
        raise ResolveError("TIMELINE_REQUIRED", f"{kind}.{method} changes a timeline, so its handle is needed.")


@tool("advanced", destructive=True, timeout=300)
def call(
    c: Ctx,
    object_path: Annotated[
        str,
        Field(
            description="resolve, project_manager, project, media_pool, media_storage, timeline, gallery, item, a handle, or a chain such as 'project.GetMediaPool.GetRootFolder'"
        ),
    ],
    method: str,
    args: Annotated[list[Any], Field(description="Arguments in order. Objects: {'$handle': 'ti:...'}; options: {'$const': 'EXPORT_OTIO'}")] = [],  # noqa: B006
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Call any documented Resolve method. The arguments are checked against Resolve's API file, and all safety rules apply: allow-list,
    backup, named timeline, dry run and token. Prefer a tool made for the job."""
    need(
        method not in NEVER and not method.startswith("_"), "FEATURE_DISABLED", f"{method} cannot be called from here.", "Do this by hand in Resolve."
    )
    obj, kind = walk_path(c, object_path)
    need(
        c.rt.index.method(kind, method) is not None,
        "NOT_SUPPORTED_IN_THIS_VERSION",
        f"{kind} has no documented method {method}.",
        "Look it up with api_describe.",
    )
    real = c.consts(args)
    guard_raw(c, kind, method, real)
    info = c.rt.index.method(kind, method) or {}
    result = c.api(obj, kind + "." + method, *real, allow_false=True)
    return {"call": f"{kind}.{method}", "result": c.json(result, c.rt.index.kind_from_annotation(info.get("returns")))}


PRESETS: dict[str, dict[str, str]] = {
    "layout": {
        "list": "Resolve.GetLayoutPresetList",
        "load": "Resolve.LoadLayoutPreset",
        "save": "Resolve.SaveLayoutPreset",
        "update": "Resolve.UpdateLayoutPreset",
        "delete": "Resolve.DeleteLayoutPreset",
        "import": "Resolve.ImportLayoutPreset",
        "export": "Resolve.ExportLayoutPreset",
    },
    "keyboard": {
        "list": "Resolve.GetKeyboardPresetList",
        "load": "Resolve.LoadKeyboardPreset",
        "delete": "Resolve.DeleteKeyboardPreset",
        "import": "Resolve.ImportKeyboardPreset",
        "export": "Resolve.ExportKeyboardPreset",
    },
    "preferences": {
        "list": "Resolve.GetUserPreferencesPresetList",
        "load": "Resolve.LoadUserPreferencesPreset",
        "save": "Resolve.SaveUserPreferencesPreset",
        "delete": "Resolve.DeleteUserPreferencesPreset",
        "import": "Resolve.ImportUserPreferencesPreset",
        "export": "Resolve.ExportUserPreferencesPreset",
    },
    "burn_in": {
        "list": "Resolve.GetBurnInPresetList",
        "delete": "Resolve.DeleteBurnInPreset",
        "import": "Resolve.ImportBurnInPreset",
        "export": "Resolve.ExportBurnInPreset",
        "load": "Project.LoadBurnInPreset",
    },
    "render": {
        "list": "Project.GetRenderPresetList",
        "load": "Project.LoadRenderPreset",
        "save": "Project.SaveAsNewRenderPreset",
        "update": "Project.UpdateRenderPreset",
        "delete": "Project.DeleteRenderPreset",
        "import": "Resolve.ImportRenderPreset",
        "export": "Resolve.ExportRenderPreset",
    },
    "project_settings": {
        "list": "Project.GetProjectSettingsPresetList",
        "load": "Project.SetProjectSettingsPreset",
        "save": "Project.SaveCurrentProjectSettingsAsNewPreset",
        "update": "Project.UpdateProjectSettingsPreset",
        "delete": "Project.DeleteProjectSettingsPreset",
        "import": "Project.ImportProjectSettingsPreset",
        "export": "Project.ExportProjectSettingsPreset",
    },
}
PRESET_METHODS = {f"{k}.{a}": m for k, v in PRESETS.items() for a, m in v.items()}


@tool("advanced", destructive=True)
def presets(
    c: Ctx,
    kind: Literal["layout", "keyboard", "preferences", "burn_in", "render", "project_settings"],
    action: Literal["list", "load", "save", "update", "delete", "import", "export", "quick_export_on", "quick_export_off"] = "list",
    name: str = "",
    file_path: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Saved presets of Resolve: window layouts, keyboard, preferences, burn-ins, render presets and project settings. List, load, save,
    update, delete, import or export; or show a render preset in Quick Export. Everything that changes your Resolve setup needs the user's agreement."""
    table = PRESET_METHODS
    if action.startswith("quick_export"):
        need(kind == "render", "BAD_ARGUMENTS", "Only render presets can be shown in Quick Export.")
        missing(name=name)
        return {"set": c.api(c.project, "Project.SetQuickExportEnabledForRenderPreset", name, action.endswith("on"))}
    method = need(table.get(f"{kind}.{action}"), "BAD_ARGUMENTS", f"{kind} presets have no '{action}'.")
    owner = c.app if method.startswith("Resolve.") else c.project
    if action == "list":
        out: dict[str, Any] = {"presets": c.json(c.api(owner, method))}
        if kind == "keyboard":
            out["current"] = c.api(c.app, "Resolve.GetCurrentKeyboardPreset")
        return out
    missing(**({"file_path": file_path} if action == "import" else {"name": name}))
    if action == "export":
        missing(file_path=file_path)
        c.api(owner, method, name, file_path)
        return {"file": file_path, "exists": Path(file_path).exists()}
    if not (kind == "render" and action in ("load", "save")):
        c.ask(f"{action} {kind.replace('_', ' ')} preset", preset=name, file=file_path)
    if action == "import":
        need(Path(file_path).exists(), "NOT_FOUND", f"There is no file {file_path}.")
        args = [file_path] if kind in ("render", "burn_in") or not name else [file_path, name]
        c.api(owner, method, *args)
    else:
        c.api(owner, method, name)
    return {"action": action, "presets": c.json(c.api(c.app if kind not in ("render", "project_settings") else c.project, table[f"{kind}.list"]))}


@tool("advanced", destructive=True)
def extras_packages(c: Ctx, action: Literal["list", "install", "uninstall"] = "list", name: str = "", confirm: Confirm = False) -> dict[str, Any]:
    """AI packages of Resolve's Extras (21.2+): list with status, install (a download) or uninstall. Changing them needs the user's agreement."""
    if action != "list":
        missing(name=name)
        c.ask(f"{action} Extras package '{name}'")
        if action == "install":
            c.api(c.app, "Resolve.InstallExtrasPackage", name)
        else:
            c.api(c.app, "Resolve.UninstallExtrasPackage", name)
    return {"packages": c.json(c.api(c.app, "Resolve.GetExtrasPackages"))}


@tool("advanced", destructive=True, timeout=300)
def cloud_projects(
    c: Ctx,
    action: Literal["load", "create", "import", "restore"],
    settings: Annotated[
        dict[str, Any], Field(description=("{projectName, projectMediaPath, isCollab, syncMode: none|proxy_only|proxy_and_orig, isCameraAccess}"))
    ],
    path: Annotated[str, Field(description="import: .drp file; restore: folder")] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Blackmagic Cloud projects: open, create, import or restore. Always needs the user's agreement, because the open project is closed."""
    opts = dict(settings)
    if isinstance(opts.get("syncMode"), str):
        opts["syncMode"] = c.enum(opts["syncMode"], "CLOUD_SYNC_")
    if opts.get("projectName"):
        c.rt.safety.check_project(opts["projectName"])
    c.ask(f"{action} a cloud project (the open project is closed)", settings=settings)
    if action == "load":
        res = c.api(c.pm, "ProjectManager.LoadCloudProject", opts)
    elif action == "create":
        res = c.api(c.pm, "ProjectManager.CreateCloudProject", opts)
    else:
        missing(path=path)
        res = (
            c.api(c.pm, "ProjectManager.ImportCloudProject", path, opts)
            if action == "import"
            else c.api(c.pm, "ProjectManager.RestoreCloudProject", path, opts)
        )
    return {"done": bool(res), "open_project": c.project_name()}


@tool("advanced", destructive=True)
def clone_media(
    c: Ctx,
    action: Literal["start", "status", "stop"],
    source: Annotated[str, Field(description="Card or folder to copy")] = "",
    targets: Annotated[list[str], Field(description="Folders to copy to (must be allowed folders)")] = [],  # noqa: B006
    checksum: Literal["none", "filesize", "crc32", "md5", "sha256", "sha512", "xxh_64"] = "md5",
    keep_folder_name: bool = True,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Copy camera cards with checksums (Resolve's Clone Tool). Starting needs the user's agreement."""
    st = c.storage
    if action == "start":
        missing(source=source, targets=targets)
        for t in targets:
            c.rt.safety.check_write_path(t)
        c.ask("copy media", source=source, targets=targets, checksum=checksum)
        c.api(
            st,
            "MediaStorage.SetCloneToolSettings",
            {"PreserveFolderName": keep_folder_name, "ChecksumType": c.enum(checksum, "CLONE_CHECKSUM_TYPE_")},
        )
        c.api(st, "MediaStorage.StartCloneMedia", source, targets)
    elif action == "stop":
        c.api(st, "MediaStorage.StopCloneMedia")
    return {"status": c.json(c.api(st, "MediaStorage.GetCloneStatus"))}


@tool("advanced", write=True)
def resolve_system(
    c: Ctx,
    action: Literal["version", "high_priority_on", "high_priority_off", "reveal", "reset_intellisearch"] = "version",
    path: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Resolve details (exact version, Studio or not), process priority, show a file in the Media page, or forget all IntelliSearch analysis."""
    if action.startswith("high"):
        return {"set": c.api(c.app, "Resolve.SetHighPriority", action.endswith("on"))}
    if action == "reveal":
        missing(path=path)
        return {"shown": c.api(c.storage, "MediaStorage.RevealInStorage", path)}
    if action == "reset_intellisearch":
        c.ask("delete all IntelliSearch analysis of the project")
        return {"reset": c.api(c.project, "Project.ResetIntellisearchAnalysis")}
    out = {
        "version": c.api(c.app, "Resolve.GetVersion"),
        "studio": c.api(c.app, "Resolve.IsStudio"),
        "keyboard_preset": c.api(c.app, "Resolve.GetCurrentKeyboardPreset"),
    }
    proj = c.api(c.pm, "ProjectManager.GetCurrentProject")
    if proj:
        out["project_id"], out["media_pool_id"] = c.api(proj, "Project.GetUniqueId"), c.api(c.pool, "MediaPool.GetUniqueId")
    return out


# ---------------------------------------------------------------------------------- keyboard (switched off by default)
_VK = {
    **{chr(x): x for x in range(0x30, 0x3A)},
    **{chr(x): x for x in range(0x41, 0x5B)},
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    "SPACE": 0x20,
    "TAB": 0x09,
    "ESC": 0x1B,
    "ENTER": 0x0D,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "HOME": 0x24,
    "END": 0x23,
    "DELETE": 0x2E,
    "BACKSPACE": 0x08,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    ";": 0xBA,
    "'": 0xDE,
    "[": 0xDB,
    "]": 0xDD,
    "-": 0xBD,
    "=": 0xBB,
    "`": 0xC0,
    "\\": 0xDC,
}
_MODS = {"CTRL": 0x11, "CONTROL": 0x11, "SHIFT": 0x10, "ALT": 0x12}


def parse_shortcut(combo: str) -> tuple[list[int], int]:
    parts = [x.strip().upper() for x in combo.split("+") if x.strip()]
    need(parts, "BAD_ARGUMENTS", "The shortcut is empty.")
    *mods, key = parts
    need(
        all(m in _MODS for m in mods) and key in _VK, "BAD_ARGUMENTS", f"'{combo}' is not a shortcut I can press.", "Use a form such as Ctrl+Shift+B."
    )
    return [_MODS[m] for m in mods], _VK[key]


def resolve_in_front() -> bool:
    if platform.system() != "Windows":
        return False
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return False
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return bool(kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))) and Path(buf.value).name.lower() == "resolve.exe"
    finally:
        kernel32.CloseHandle(handle)


def press(combo: str) -> None:
    import ctypes

    mods, key = parse_shortcut(combo)
    down = ctypes.windll.user32.keybd_event
    for vk in mods:
        down(vk, 0, 0, 0)
    down(key, 0, 0, 0)
    down(key, 0, 2, 0)
    for vk in reversed(mods):
        down(vk, 0, 2, 0)


def parse_keyboard_file(text: str) -> list[dict[str, Any]]:
    """The file format is not documented: accept XML with command/shortcut attributes, or tab-separated lines."""
    rows: list[dict[str, Any]] = []
    if text.lstrip().startswith("<"):
        try:
            root = ET.fromstring(text.lstrip())
        except ET.ParseError:
            return rows
        for el in root.iter():
            at = {k.lower(): v for k, v in el.attrib.items()}
            cmd, key = at.get("command") or at.get("action") or at.get("name"), at.get("shortcut") or at.get("key") or at.get("sequence")
            if cmd and key:
                rows.append({"command": cmd, "shortcut": key})
        return rows
    for line in text.splitlines():
        parts = [x.strip() for x in line.split("\t") if x.strip()]
        if len(parts) >= 2:
            rows.append({"command": parts[0], "shortcut": parts[-1]})
    return rows


_last_press = [0.0]


@tool("advanced", destructive=True, gate="enable_ui")
def keyboard_command(
    c: Ctx,
    action: Literal["list", "press"],
    query: str = "",
    shortcut: Annotated[str, Field(description="press: e.g. Ctrl+B")] = "",
    page: Literal["", "media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo"] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Last resort for things without script access, such as the razor: list the keyboard commands of Resolve, or press one shortcut.
    Only offered when RESOLVE_STUDIO_MCP_ENABLE_UI=1 (Windows). Pressing needs the user's agreement and Resolve in front; look at the result afterwards."""
    if not c.rt.config.enable_ui:
        raise ResolveError("FEATURE_DISABLED", "Keyboard commands are turned off.", "Set RESOLVE_STUDIO_MCP_ENABLE_UI=1 and restart the server.")
    if action == "list":
        target = Path(tempfile.gettempdir()) / f"rsmcp_keys_{uuid.uuid4().hex[:8]}.txt"
        c.api(c.app, "Resolve.ExportKeyboardPreset", c.api(c.app, "Resolve.GetCurrentKeyboardPreset"), str(target))
        made = next((f for f in target.parent.glob(target.stem + "*") if f.is_file()), None)
        need(made, "CALL_FAILED", "Resolve wrote no keyboard file.")
        rows = parse_keyboard_file(made.read_text(encoding="utf-8", errors="replace"))
        made.unlink(missing_ok=True)
        return paginate([r for r in rows if query.lower() in r["command"].lower()], 100)
    missing(shortcut=shortcut)
    parse_shortcut(shortcut)
    c.ask("press a keyboard shortcut in Resolve", shortcut=shortcut, page=page or c.api(c.app, "Resolve.GetCurrentPage"))
    if page:
        c.api(c.app, "Resolve.OpenPage", page)
        time.sleep(0.4)
    c.changing("press a keyboard shortcut", shortcut=shortcut)
    need(resolve_in_front(), "UI_NOT_FOREGROUND", "Resolve is not the window in front.")
    wait = 1.0 / max(c.rt.config.ui_rate_per_sec, 0.1) - (time.monotonic() - _last_press[0])
    if wait > 0:
        time.sleep(wait)
    press(shortcut)
    _last_press[0] = time.monotonic()
    c.rt.safety.audit(event="keyboard", shortcut=shortcut, project=c.project_name())
    return {"pressed": shortcut, "verify": "unverifiable", "next": "Check with get_timeline or export_current_frame."}


@tool("advanced", gate="allow_launch")
async def start_resolve(a: AsyncCtx) -> dict[str, Any]:
    """Start DaVinci Resolve. Only offered when RESOLVE_STUDIO_MCP_ALLOW_LAUNCH=1. Only use it when the user asked for it."""
    return a.rt.conn.launch()
