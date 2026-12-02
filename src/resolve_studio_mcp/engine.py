"""The engine under every tool.

``Ctx.api`` is the only place that calls Resolve on behalf of a tool. It checks, in this order: does the method exist in
this Resolve, may it be called (read-only mode, project allow-list, confirmation, write paths, known crashers), do the
arguments fit; then it makes the session backup if this is the first change, calls, and writes the audit log.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from . import serialize
from .config import Config
from .connection import AppFactory, Connection
from .errors import NeedsConfirmation, ResolveError, need
from .handles import HandleTable, is_remote_object, photo_albums, timelines, track_items, uid, walk_folders
from .index import CapabilityIndex
from .indexer import classify_risk
from .safety import Safety, crash_guard
from .validation import check_call

log = logging.getLogger(__name__)
UNTITLED = "Untitled Project"
# methods of Resolve, ProjectManager and MediaStorage that change the open project
PROJECT_LEVEL = {"AddItemListToMediaPool", "AddClipMattesToMediaPool", "AddTimelineMattesToMediaPool", "SaveProject", "SetKeyframeMode"}


def norm(v: Any) -> Any:
    """Normalise for comparing what was written with what Resolve reads back ('1' == 1 == 1.0)."""
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return v.strip()
    if isinstance(v, (list, tuple)):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): norm(x) for k, x in v.items()}
    return uid(v) or id(v) if is_remote_object(v) else v


def same(expected: Any, actual: Any) -> bool:
    e, a = norm(expected), norm(actual)
    if isinstance(e, dict) and isinstance(a, dict):
        return all(k in a and same(v, a[k]) for k, v in e.items())
    if isinstance(e, float) and isinstance(a, float):
        return abs(e - a) <= max(1e-4, abs(e) * 1e-4)
    return e == a


class Runtime:
    def __init__(self, config: Config, index: CapabilityIndex | None = None, app_factory: AppFactory | None = None) -> None:
        self.config = config
        self._index = index
        self.conn = Connection(config, app_factory)
        self.handles = HandleTable()
        self.safety = Safety(config)
        self.backed_up: dict[str, str] = {}  # project id -> .drp made before this session's first change
        self.support: dict[tuple[str, str], bool] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self._generation = 0

    @property
    def index(self) -> CapabilityIndex:
        if self._index is None:
            self._index = CapabilityIndex.load(self.config.data_dir / "index")
        return self._index

    def enter(self) -> None:
        """Forget what was learned about a previous Resolve after a reconnect."""
        if self._generation != self.conn.generation:
            self._generation = self.conn.generation
            self.support.clear()
            self.handles.clear()


class Ctx:
    """One tool call, on the worker thread. Everything a tool needs from Resolve goes through here."""

    def __init__(self, rt: Runtime, app: Any, *, write: bool = False, confirm: bool = False) -> None:
        self.rt, self.app, self.write, self.confirm = rt, app, write, confirm
        self.warnings: list[str] = []
        self.backup: str | None = None
        rt.enter()

    # ------------------------------------------------------------------ the one call path
    def api(self, target: Any, name: str, *args: Any, kind: str | None = None, allow_false: bool = False, approved: bool = False) -> Any:
        """Call Resolve. name is 'Class.Method' or 'ClassA|ClassB.Method' when several classes share the method.

        approved=True is for tools that already applied their own rule for a destructive method (for example saving
        before loading another project).
        """
        classes, method = name.rsplit(".", 1)
        options = classes.split("|")
        cls = kind or options[0]
        if cls not in options:
            raise ResolveError("BAD_ARGUMENTS", f"{method} works on {', '.join(options)}, not on {cls}.")
        fn = self._method(target, cls, method)
        args_list = list(args)
        while args_list and args_list[-1] is None:  # leave out trailing optional arguments
            args_list.pop()
        check_call(self.rt.index, cls, method, args_list)
        risk = classify_risk(method)
        self._gate(cls, method, risk, args_list, approved)
        self.warnings += crash_guard(cls, method, args_list)
        t0 = time.perf_counter()
        try:
            result = fn(*args_list)
        except ResolveError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ResolveError("CALL_FAILED", f"{cls}.{method} failed: {type(exc).__name__}: {exc}") from exc
        ms = round((time.perf_counter() - t0) * 1000)
        log.info("%s.%s %s ms risk=%s", cls, method, ms, risk)
        if risk not in ("safe", "nav"):
            self.rt.safety.audit(
                call=f"{cls}.{method}", risk=risk, project=self.project_name(), ok=result is not False, ms=ms, confirmed=self.confirm
            )
            if result is False and not allow_false:
                raise ResolveError(
                    "CALL_FAILED",
                    f"Resolve refused {cls}.{method} (it returned False).",
                    "Check the arguments, the open page, and that the track or clip is not locked.",
                )
        return result

    def supported(self, target: Any, cls: str, method: str) -> bool:
        """True if this Resolve has the method. Asks the object itself (callable), then Resolve's API file if it is available."""
        key = (cls, method)
        if key not in self.rt.support:
            index = self.rt.index
            listed = index.method(cls, method) is not None or not index.has_class(cls)
            try:
                has = hasattr(target, method) and callable(getattr(target, method))
            except Exception:  # noqa: BLE001
                has = False
            self.rt.support[key] = has and (listed or not index.available)
        return self.rt.support[key]

    def _method(self, target: Any, cls: str, method: str) -> Callable[..., Any]:
        if target is None:
            raise ResolveError("NOT_FOUND", f"There is no {cls} here.")
        if not self.supported(target, cls, method):
            raise ResolveError("NOT_SUPPORTED_IN_THIS_VERSION", f"{cls}.{method} does not exist in Resolve {self.rt.conn.version}.")
        return getattr(target, method)

    def _gate(self, cls: str, method: str, risk: str, args: list[Any], approved: bool) -> None:
        rt = self.rt
        if risk in ("safe", "nav"):
            if method in ("ExportFrame", "ExportThumbnails", "ExportCurrentFrameAsStill"):
                self._check_outputs(cls, method, args, ask_overwrite=False)
            return
        if not self.write:
            raise ResolveError("INTERNAL", f"A read-only tool tried to call {cls}.{method}.")
        rt.safety.check_readonly()
        self._check_outputs(cls, method, args, ask_overwrite=True)
        if risk == "export":
            return
        if cls not in ("Resolve", "ProjectManager", "MediaStorage") or method in PROJECT_LEVEL:
            self.require_project()
        elif not rt.config.projects and not approved:
            rt.safety.check_project(self.project_name())  # an empty allow-list allows no change of any kind
        if risk == "destructive" and not (self.confirm or approved):
            raise NeedsConfirmation(
                {"action": f"{cls}.{method}", "arguments": serialize.to_json(args, None, rt.handles), "project": self.project_name()}
            )

    def _check_outputs(self, cls: str, method: str, args: list[Any], ask_overwrite: bool) -> None:
        info = self.rt.index.method(cls, method)
        params = (info or {}).get("params") or [{"name": "filePath"} for _ in args]
        if not (
            ask_overwrite
            and method.startswith(("Export", "Archive", "Encrypt"))
            or method
            in (
                "ExportFrame",
                "ExportThumbnails",
                "ExportCurrentFrameAsStill",
                "SetRenderSettings",
                "SetPhotoRenderSettings",
                "RenderWithQuickExport",
                "RenderPhotosWithQuickExport",
                "StartCloneMedia",
            )
        ):
            return
        for path in self.rt.safety.output_paths(params, args):
            resolved = self.rt.safety.check_write_path(path)
            if ask_overwrite and resolved.is_file() and not self.confirm:
                raise NeedsConfirmation({"action": "overwrite file", "path": str(resolved), "bytes": resolved.stat().st_size})

    # ------------------------------------------------------------------ allow-list and backup
    def project_name(self) -> str | None:
        try:
            proj = self.app.GetProjectManager().GetCurrentProject()
            return proj.GetName() if proj else None
        except Exception:  # noqa: BLE001
            return None

    def require_project(self) -> None:
        """The open project must be on the allow-list, and is saved and backed up before its first change in this session."""
        self.rt.safety.check_project(need(self.project_name(), "NO_PROJECT", "No project is open in Resolve."))
        self.session_backup()

    def session_backup(self) -> None:
        proj = self.project
        key = uid(proj) or proj.GetName()
        if key not in self.rt.backed_up:
            self.backup = self.make_backup("before first change")
            self.rt.backed_up[key] = self.backup

    def make_backup(self, reason: str) -> str:
        """Save the project and export a .drp copy. Any failure stops the change."""
        pm, proj = self.app.GetProjectManager(), self.project
        name = proj.GetName()
        if name == UNTITLED:  # saving it fails, and hangs when Resolve runs without a window
            raise ResolveError("BACKUP_FAILED", "The open project has never been saved under a name.")
        if pm.SaveProject() is False:
            raise ResolveError("BACKUP_FAILED", f"Resolve could not save '{name}'.")
        safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in name)
        path = self.rt.config.data_subdir("backups") / f"{safe}_{time.strftime('%Y%m%d-%H%M%S')}.drp"
        n = 1
        while path.exists():
            n += 1
            path = path.with_name(f"{safe}_{time.strftime('%Y%m%d-%H%M%S')}-{n}.drp")
        if not pm.ExportProject(name, str(path), False) or not path.is_file():
            raise ResolveError("BACKUP_FAILED", f"Resolve could not write the backup {path}.")
        self.rt.safety.audit(event="backup", project=name, path=str(path), reason=reason)
        return str(path)

    def ask(self, action: str, **preview: Any) -> None:
        """Stop here with a preview unless confirm=true was given. Call it BEFORE the first change of a destructive tool."""
        self.rt.safety.check_readonly()
        if not self.confirm:
            raise NeedsConfirmation({"action": action, **preview, "project": self.project_name()})

    # ------------------------------------------------------------------ common objects
    @property
    def pm(self) -> Any:
        return self.api(self.app, "Resolve.GetProjectManager")

    @property
    def project(self) -> Any:
        return need(self.api(self.pm, "ProjectManager.GetCurrentProject"), "NO_PROJECT", "No project is open in Resolve.")

    @property
    def pool(self) -> Any:
        return self.api(self.project, "Project.GetMediaPool")

    @property
    def gallery(self) -> Any:
        return need(self.api(self.project, "Project.GetGallery"), "NOT_FOUND", "This project has no gallery.")

    @property
    def storage(self) -> Any:
        return self.api(self.app, "Resolve.GetMediaStorage")

    def const(self, name: str) -> Any:
        value = getattr(self.app, name, None)
        if value is None:
            raise ResolveError("NOT_SUPPORTED_IN_THIS_VERSION", f"This Resolve has no option '{name}'.")
        return value

    def consts(self, value: Any) -> Any:
        """Replace {'$const': 'NAME'} and {'$handle': 'ti:…'} anywhere in a value."""
        if isinstance(value, dict):
            if set(value) == {"$const"}:
                return self.const(str(value["$const"]))
            if set(value) == {"$handle"}:
                return self.rt.handles.get(str(value["$handle"]), self.project)
            return {k: self.consts(v) for k, v in value.items()}
        return [self.consts(v) for v in value] if isinstance(value, list) else value

    def enum(self, value: str, prefix: str) -> Any:
        """'screen' + 'COMPOSITE_' -> resolve.COMPOSITE_SCREEN (accepts the full name too)."""
        name = value.strip().upper().replace(" ", "_").replace("-", "_")
        return self.const(name if name.startswith(prefix) else prefix + name)

    # ------------------------------------------------------------------ finding objects from what the AI typed
    def timeline(self, which: str | None = None) -> Any:
        proj = self.project
        if which in (None, "", "current"):
            return need(self.api(proj, "Project.GetCurrentTimeline"), "NO_TIMELINE", "No timeline is open.")
        if self.rt.handles.kind_of(which) == "Timeline":
            return self.rt.handles.get(which, proj)
        return self._one([t for t in timelines(proj) if t.GetName() == which], f"timeline '{which}'")

    def items(self, which: Any, kinds: tuple[str, ...] = ("TimelineItem",)) -> list[Any]:
        """Timeline items from handles, 'current' (under the playhead) or 'selected'."""
        out: list[Any] = []
        for w in which if isinstance(which, list) else [which]:
            if w == "selected":
                out += need(self.api(self.timeline(), "Timeline.GetSelectedClips"), "NOT_FOUND", "Nothing is selected on the timeline.")
            else:
                out.append(self.item(w, kinds))
        return out

    def item(self, which: str, kinds: tuple[str, ...] = ("TimelineItem",)) -> Any:
        if which in (None, "", "current"):
            return need(self.api(self.timeline(), "Timeline.GetCurrentVideoItem"), "NOT_FOUND", "There is no clip under the playhead.")
        kind = self.rt.handles.kind_of(which)
        if kind in kinds:
            return self.rt.handles.get(which, self.project)
        if kind is None and "TimelineItem" in kinds:
            return self._one([i for _, _, i in track_items(self.timeline()) if i.GetName() == which], f"timeline clip '{which}'")
        raise ResolveError("BAD_ARGUMENTS", f"'{which}' is not a {' or '.join(kinds)} handle.")

    def clip(self, which: str) -> Any:
        """A media pool clip from a handle, an exact name, or 'selected'."""
        if which == "selected":
            return self._one(self.api(self.pool, "MediaPool.GetSelectedClips") or [], "selected clip")
        if self.rt.handles.kind_of(which) == "MediaPoolItem":
            return self.rt.handles.get(which, self.project)
        return self._one([c for f in self.all_folders() for c in f.GetClipList() or [] if c.GetName() == which], f"media pool clip '{which}'")

    def clips(self, which: list[str] | str) -> list[Any]:
        if which == "selected" or which == ["selected"]:
            return need(self.api(self.pool, "MediaPool.GetSelectedClips"), "NOT_FOUND", "Nothing is selected in the media pool.")
        return [self.clip(w) for w in ([which] if isinstance(which, str) else which)]

    def folder(self, which: str | None) -> Any:
        """A bin from a handle, 'root', 'current', a path such as 'Master/Day 1', or an exact name."""
        root = self.api(self.pool, "MediaPool.GetRootFolder")
        if which in (None, "", "current"):
            return self.api(self.pool, "MediaPool.GetCurrentFolder") or root
        if which in ("root", root.GetName()):
            return root
        if self.rt.handles.kind_of(which) == "Folder":
            return self.rt.handles.get(which, self.project)
        if "/" in which:
            parts = [p for p in which.split("/") if p]
            cur = root
            for part in parts[1:] if parts[0] == root.GetName() else parts:
                cur = self._one([f for f in cur.GetSubFolderList() or [] if f.GetName() == part], f"bin '{part}' in '{which}'")
            return cur
        return self._one([f for f in self.all_folders() if f.GetName() == which], f"bin '{which}'")

    def all_folders(self) -> list[Any]:
        return list(walk_folders(self.api(self.pool, "MediaPool.GetRootFolder")))

    def album(self, which: str | None) -> Any:
        proj = self.project
        if which in (None, "", "current"):
            return need(self.api(proj, "Project.GetCurrentPhotoAlbum"), "NOT_FOUND", "No photo album is open.")
        if self.rt.handles.kind_of(which) == "PhotoAlbum":
            return self.rt.handles.get(which, proj)
        return self._one([a for a in photo_albums(proj) if a.GetName() == which], f"photo album '{which}'")

    def any(self, which: str, kinds: tuple[str, ...]) -> tuple[Any, str]:
        """(object, class) from a handle, or 'timeline' / 'current' / 'project' words."""
        if which == "project":
            return self.project, "Project"
        if which in ("timeline", "current") and "Timeline" in kinds:
            return self.timeline(), "Timeline"
        kind = self.rt.handles.kind_of(which)
        if kind is None:
            if "MediaPoolItem" in kinds and "TimelineItem" not in kinds:
                return self.clip(which), "MediaPoolItem"
            if "TimelineItem" in kinds:
                return self.item(which), "TimelineItem"
        if kind not in kinds:
            raise ResolveError("BAD_ARGUMENTS", f"'{which}' must be a handle of: {', '.join(kinds)}.")
        return self.rt.handles.get(which, self.project), kind

    @staticmethod
    def _one(found: list[Any], what: str) -> Any:
        need(found, "NOT_FOUND", f"There is no {what}.")
        need(len(found) == 1, "AMBIGUOUS", f"{len(found)} objects match {what}.")
        return found[0]

    # ------------------------------------------------------------------ output helpers
    def ref(self, obj: Any, kind: str) -> dict[str, Any] | None:
        return None if obj is None else serialize.ref(obj, kind, self.rt.handles)

    def refs(self, objs: Any, kind: str) -> list[dict[str, Any]]:
        return [serialize.ref(o, kind, self.rt.handles) for o in objs or []]

    def json(self, value: Any, kind: str | None = None) -> Any:
        return serialize.to_json(value, kind, self.rt.handles)

    def put(
        self,
        target: Any,
        setter: str,
        *args: Any,
        getter: str | None = None,
        kind: str | None = None,
        expect: Any = None,
        getter_args: tuple[Any, ...] | None = None,
    ) -> dict[str, Any]:
        """Set a value and read it back. Result status: verified | silent_failure | mismatch | unverifiable."""
        classes, method = setter.rsplit(".", 1)
        cls = kind or classes.split("|")[0]
        read = getter or "Get" + method[3:]
        gargs = getter_args if getter_args is not None else args[:-1]
        want = args[-1] if expect is None else expect
        can = self.supported(target, cls, read)

        def get() -> Any:
            return getattr(target, read)(*gargs)

        before = None
        if can:
            try:
                before = get()
            except Exception:  # noqa: BLE001
                can = False
        self.api(target, setter, *args, kind=kind)
        if not can:
            return {"status": "unverifiable"}
        try:
            after = get()
        except Exception as exc:  # noqa: BLE001
            return {"status": "unverifiable", "reason": str(exc)[:120]}
        if same(want, after):
            return {"status": "verified"}
        shown = {k: after.get(k) for k in want} if isinstance(want, dict) and isinstance(after, dict) else after
        return {"status": "silent_failure" if same(before, after) else "mismatch", "now": self.json(shown)}
