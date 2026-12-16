"""The engine under every tool.

``Ctx.api`` is the only place that calls Resolve on behalf of a tool. It checks, in this order: does the method exist in
this Resolve, may it be called (read-only mode, project allow-list, confirmation, write paths, known crashers), do the
arguments fit; then it makes the session backup if this is the first change, calls, and writes the audit log.
"""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import apiflags, approval, serialize, watchdogs
from .approvals import TTL_S, Broker
from .config import Config
from .connection import Absent, AppFactory, Connection
from .embed import Meaning
from .errors import NeedsConfirmation, ResolveError, need
from .handles import HandleTable, is_remote_object, photo_albums, timelines, track_items, uid, walk_folders
from .index import CapabilityIndex
from .indexer import classify_risk
from .journal import Journal
from .mediatools import Jobs
from .plans import PlanStop, Tokens
from .safety import Safety, crash_guard
from .selftest import Seen
from .sessions import Session, Sessions
from .traps import Ledger
from .validation import check_call
from .versions import Store, fingerprint, structure
from .worker import JobQueue

log = logging.getLogger(__name__)
UNTITLED = "Untitled Project"
SETTLE_READS, SETTLE_SECONDS = 5, 0.2  # put(): a value that is not there at once is read again for up to a second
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


def chatsim_approver() -> Callable[[str, dict[str, Any]], bool] | None:
    """The chat simulator's scratch-only test approver: only with RSMCP_CHATSIM=1 AND in a repo checkout (evals/ is not in the .mcpb)."""
    if os.environ.get("RSMCP_CHATSIM") != "1":
        return None
    f = Path(__file__).resolve().parents[2] / "evals" / "chatsim" / "approver.py"
    if not f.is_file():
        return None
    import importlib.util

    spec = importlib.util.spec_from_file_location("rsmcp_chatsim_approver", f)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    log.warning("RSMCP_CHATSIM=1: the scratch-only test approver is on")
    return mod.decide  # type: ignore[no-any-return]


class Runtime:
    def __init__(self, config: Config, index: CapabilityIndex | None = None, app_factory: AppFactory | None = None) -> None:
        self.config = config
        self._index = index
        self.conn = Connection(config, app_factory)
        self.handles = HandleTable()
        # 21.2.1 lookups by unique id when the API file and the running Resolve have them; otherwise the old walk (M1)
        self.handles.fast = lambda q: apiflags.available(self.index, self.conn.version, q)
        self.safety = Safety(config)
        self.backed_up: dict[str, str] = {}  # project id -> .drp made before this session's first change
        self.support: dict[tuple[str, str], bool] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self._generation = 0
        self.tokens = Tokens(config.token_ttl)
        self.versions = Store(config)
        self.traps = Ledger()
        self.traces: deque[dict[str, Any]] = deque(maxlen=200)
        self.media = Jobs(config)  # programs outside Resolve
        self.stock: dict[str, dict[str, Any]] = {}  # results of stock searches
        self.client_key = "unknown"  # the AI app that called last
        self.selftest = Seen(config.data_dir / "selftest.json")
        self.window: Callable[[str, str], tuple[str, str]] = approval.ask  # asks the person, if the app cannot
        self.sessions = Sessions(config.data_dir / "sessions")
        self.journal = Journal(config.data_dir)
        self.refusals: list[float] = []
        # W.7: approvals the AI cannot produce; the PC window is the same window as for work sessions (looked up at call time)
        self.broker = Broker(
            notify_target=config.approval_ntfy_topic,
            window=self._ask_window,
            audit=self._approval_event,
            test_approver=chatsim_approver(),
        )
        if (config.data_dir / "STOPPED").is_file():  # R20: the kill switch survives a restart until the person re-arms it
            config.readonly = True
        self.jobq = JobQueue(config.data_dir / "worker")  # W.2: long jobs live in the detached worker
        self.asking = False  # an approval window is open: no keys and no clicks

    def _approval_event(self, **event: Any) -> None:
        """Audit every approval step; and while one waits for the person, the agent view's frame turns blue (Phase 4.4)."""
        self.safety.audit(**event)
        from . import agentview

        if agentview.read_state(self.config.data_dir).get("run"):
            waiting = [r.created + TTL_S for r in list(self.broker.requests.values()) if r.state == "waiting" and not r.expired()]
            agentview.write_state(self.config.data_dir, waiting_until=max(waiting, default=0.0))

    def _ask_window(self, title: str, text: str) -> tuple[str, str]:
        """The broker's PC window (in a background thread): while it is open, no tool presses keys or clicks."""
        self.asking = True
        try:
            return self.window(title, text)
        finally:
            self.asking = False

    @property
    def index(self) -> CapabilityIndex:
        if self._index is None:
            self._index = CapabilityIndex.load(self.config.data_dir / "index")
            self._index.meaning = Meaning.of(self.config)
        return self._index

    def enter(self) -> None:
        """Forget what was learned about a previous Resolve after a reconnect."""
        if self._generation != self.conn.generation:
            self._generation = self.conn.generation
            self.support.clear()
            self.handles.clear()


class Ctx:
    """One tool call, on the worker thread. Everything a tool needs from Resolve goes through here."""

    def __init__(
        self,
        rt: Runtime,
        app: Any,
        *,
        write: bool = False,
        confirm: bool = False,
        plan: bool = False,
        pin: str = "",
        acknowledge: bool = False,
        session: Session | None = None,
    ) -> None:
        self.rt, self.app, self.write, self.confirm, self.planning, self.acknowledge = rt, app, write, confirm, plan, acknowledge
        self.warnings: list[str] = []
        self.limitations: dict[str, str] = {}
        self.calls: list[str] = []  # changing calls, for the execution report
        self.nav_planned: list[str] = []  # view moves a dry run skipped (open a timeline or page)
        self.backup: str | None = None
        self.before: dict[str, Any] | None = None  # the pinned timeline before the first change
        self.snapshot: str | None = None
        self.session = session
        self.comps: dict[str, Any] = {}  # fc handle -> Fusion composition that this call touched
        self.atomic = False  # batch: open an undo group in every composition that is used
        self.groups: dict[str, Any] = {}  # compositions with an open undo group
        self.prints: dict[str, str] = {}  # these compositions before the first step
        self.made: set[str] = set()  # compositions that this call itself made
        self.expected: dict[str, str] = {}  # compositions as the dry run saw them (from the token)
        self.undo: list[tuple[str, Callable[[], Any]]] = []  # how to take this call back, last step last
        self.allow_overwrite = False  # Timeline.Export may replace a file only when the tool was told overwrite=true
        self._members: set[str] | None = None
        self._ready = False
        rt.enter()
        self.pinned: Any = self._pin(pin) if pin else None

    # ------------------------------------------------------------------ the one call path
    def api(
        self, target: Any, name: str, *args: Any, kind: str | None = None, allow_false: bool = False, approved: bool = False, temporary: bool = False
    ) -> Any:
        """Call Resolve. name is 'Class.Method' or 'ClassA|ClassB.Method' when several classes share the method.

        approved=True is for tools that already applied their own rule for a destructive method (for example saving
        before loading another project). temporary=True is for an export into a temporary file that the tool reads and deletes: it
        also runs in a dry run, because it changes nothing.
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
        early = watchdogs.check(self, target, cls, method, args_list)  # M1: taken names, reused bins, overwrites, overlaps, blocks
        if early is not watchdogs.NOTHING:
            return early
        risk = classify_risk(method)
        self._gate(cls, method, risk, args_list, approved)
        self.warnings += [w for w in crash_guard(cls, method, args_list) if w not in self.warnings]
        self.limitations.update(self.rt.traps.check(cls, method, self.acknowledge))
        if self.planning and risk != "safe" and not (temporary and risk == "export"):
            if risk == "nav":  # a dry run does not even move the view; the server turns a run of only these into a plan
                self.nav_planned.append(f"{cls}.{method}")
                return True
            raise PlanStop(f"{cls}.{method}", arguments=serialize.to_json(args_list, None, self.rt.handles), destructive=risk == "destructive")
        if risk in ("write", "destructive"):
            self._prepare_timeline(cls, method)
            self.calls.append(f"{cls}.{method}")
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
        """True if Resolve's API file lists the method and the object's own dir() does not contradict it.

        hasattr() is no use here: Resolve's bridge answers yes for any name.
        """
        key = (cls, method)
        if key not in self.rt.support:
            index = self.rt.index
            names = set(dir(target))
            informative = any(n.startswith("Get") for n in names)
            listed = index.method(cls, method) is not None or (not index.has_class(cls) and informative)
            self.rt.support[key] = listed and (not informative or method in names)
        return self.rt.support[key]

    def _method(self, target: Any, cls: str, method: str) -> Callable[..., Any]:
        if target is None:
            raise ResolveError("NOT_FOUND", f"There is no {cls} here.")
        if isinstance(target, Absent):  # Resolve is closed: say that, not 'not supported' (an empty API index cannot vouch for it)
            raise target.error
        if not self.supported(target, cls, method):
            raise ResolveError("NOT_SUPPORTED_IN_THIS_VERSION", f"{cls}.{method} does not exist in Resolve {self.rt.conn.version}.")
        return getattr(target, method)

    def _gate(self, cls: str, method: str, risk: str, args: list[Any], approved: bool) -> None:
        rt = self.rt
        if risk in ("safe", "nav"):
            if method in ("ExportFrame", "ExportThumbnails", "ExportCurrentFrameAsStill"):
                self._check_outputs(method, args, ask_overwrite=False)
            return
        if not self.write:
            raise ResolveError("INTERNAL", f"A read-only tool tried to call {cls}.{method}.")
        rt.safety.check_readonly()
        self._check_outputs(method, args, ask_overwrite=True)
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

    def _check_outputs(self, method: str, args: list[Any], ask_overwrite: bool) -> None:
        for path in self.rt.safety.output_paths(method, args):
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
        if self.planning:
            return
        proj = self.project
        key = uid(proj) or proj.GetName()
        if key not in self.rt.backed_up:
            self.backup = self.make_backup("before first change")
            self.rt.backed_up[key] = self.backup

    def changing(self, what: str, **details: Any) -> None:
        """Call before a change that does not go through api() (Fusion objects, files). Stops here in a dry run."""
        self.rt.safety.check_readonly()
        self.require_project()
        if self.planning:
            raise PlanStop(what, **details)
        self._prepare_timeline("TimelineItem")
        self.calls.append(what)

    # ------------------------------------------------------------------ the one timeline this call may change
    def _pin(self, handle: str) -> Any:
        if self.rt.handles.kind_of(handle) != "Timeline":
            raise ResolveError("BAD_ARGUMENTS", f"timeline must be a handle (tl:...), not '{handle}'.", "Get it from list_timelines.")
        return self.rt.handles.get(handle, self.project)

    def state(self) -> Any:
        """What the dry run and the real run must agree on."""
        return fingerprint(self.pinned) if self.pinned is not None else None

    def _prepare_timeline(self, cls: str, method: str = "") -> None:
        """Before the first change: open the pinned timeline in Resolve, check that it really is open, and take a snapshot."""
        if self._ready or self.pinned is None or cls in ("Resolve", "ProjectManager", "MediaStorage"):
            return
        # Resolve cannot open a disabled timeline, but it can enable one that is not open (measured on 21.2.0.6)
        if f"{cls}.{method}" != "Timeline.SetIsEnabled":
            self._open_pinned()
        self.before = structure(self.pinned)
        try:
            kinds = (self.const("EXPORT_DRT"), self.const("EXPORT_NONE"))
        except ResolveError:
            kinds = (None, None)
        if self.session is not None and self.session.ops % self.session.every:  # in a work session only now and then
            self._ready = True
            return
        self.snapshot, warning = self.rt.versions.take(
            self.pinned, "work session" if self.session else "before a change", *kinds, force=self.session is not None
        )
        if warning:
            self.warnings.append(warning)
        self._ready = True

    def _open_pinned(self) -> None:
        proj = self.project
        current = proj.GetCurrentTimeline()
        if current is None or uid(current) != uid(self.pinned):
            proj.SetCurrentTimeline(self.pinned)
            current = proj.GetCurrentTimeline()
        if current is None or uid(current) != uid(self.pinned):
            name = self.pinned.GetName()
            if self.supported(self.pinned, "Timeline", "GetIsEnabled") and self.pinned.GetIsEnabled() is False:
                fix = "Enable it with manage_timeline action=enable, then repeat the call."
                raise ResolveError("WRONG_TIMELINE", f"The timeline '{name}' is disabled, so Resolve cannot open it.", fix)
            raise ResolveError("WRONG_TIMELINE", f"Resolve did not open the timeline '{name}'.")

    def open_timeline(self, tl: Any) -> Any:
        """Open a timeline in Resolve and check by its id that this one is open. DuplicateTimeline and others move the open timeline."""
        self.api(self.project, "Project.SetCurrentTimeline", tl)
        if self.planning:  # a dry run does not move the view, so there is nothing to check
            return tl
        current = self.api(self.project, "Project.GetCurrentTimeline")
        if current is None or uid(current) != uid(tl):
            raise ResolveError("WRONG_TIMELINE", f"Resolve did not open the timeline '{tl.GetName()}'.")
        return tl

    def use_timeline(self, tl: Any) -> Any:
        """A tool that just made a new timeline continues on that one."""
        self.pinned, self._members, self._ready = tl, None, True
        self.before = None
        return tl

    def after(self) -> dict[str, Any] | None:
        """The pinned timeline now, or None if it is gone."""
        try:
            return structure(self.pinned) if self.pinned is not None and uid(self.pinned) else None
        except Exception:  # noqa: BLE001
            return None

    def _member(self, item: Any) -> Any:
        """In a changing call, a clip must be on the pinned timeline."""
        if self.write and self.calls is not None:
            if self.pinned is None:
                raise ResolveError("TIMELINE_REQUIRED", "A change on a timeline needs the timeline's handle.")
            if self._members is None or uid(item) not in self._members:
                self._members = {uid(i) or "" for _, _, i in track_items(self.pinned)}
            if uid(item) not in self._members:
                raise ResolveError("WRONG_TIMELINE", f"The clip '{item.GetName()}' is not on the timeline '{self.pinned.GetName()}'.")
        return item

    def make_backup(self, reason: str) -> str:
        """Save the project and export a .drp copy. Any failure stops the change."""
        pm, proj = self.app.GetProjectManager(), self.project
        name = proj.GetName()
        if self.planning:
            raise PlanStop("save the project and write a .drp backup", project=name)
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
        """Stop here with a preview unless the user agreed to the plan. Call it BEFORE the first change of a destructive tool."""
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
        known = self.rt.index.constants
        value = getattr(self.app, name, None) if not known or name in known else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):  # the bridge makes up callables for unknown names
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
        if self.write:  # never whatever happens to be open
            if which in (None, "", "current"):
                if self.pinned is None:
                    raise ResolveError("TIMELINE_REQUIRED", "A change on a timeline needs the timeline's handle.")
                return self.pinned
            if self.rt.handles.kind_of(which) != "Timeline":
                raise ResolveError("BAD_ARGUMENTS", f"'{which}' is not a timeline handle (tl:...).", "Get the handle from list_timelines.")
            return self._pin(which)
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
                out += [
                    self._member(i)
                    for i in need(self.api(self.timeline(), "Timeline.GetSelectedClips"), "NOT_FOUND", "Nothing is selected on the timeline.")
                ]
            else:
                out.append(self.item(w, kinds))
        return out

    def item(self, which: str, kinds: tuple[str, ...] = ("TimelineItem",)) -> Any:
        if which in (None, "", "current"):
            return need(self.api(self.timeline(), "Timeline.GetCurrentVideoItem"), "NOT_FOUND", "There is no clip under the playhead.")
        kind = self.rt.handles.kind_of(which)
        if kind in kinds:
            found = self.rt.handles.get(which, self.project)
            return self._member(found) if kind == "TimelineItem" else found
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
        if kind == "TimelineItem":
            return self.item(which, kinds), kind
        if kind == "Timeline" and self.write:
            return self._pin(which), kind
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
        accepted = self.api(target, setter, *args, kind=kind, allow_false=can)
        if not can:
            return {"status": "unverifiable"}
        try:
            after = get()
        except Exception as exc:  # noqa: BLE001
            return {"status": "unverifiable", "reason": str(exc)[:120]}
        if accepted is False:
            if not same(want, after):
                raise ResolveError(
                    "CALL_FAILED", f"Resolve refused {cls}.{method}.", "Check the value, the open page, and that the track or clip is not locked."
                )
            return {"status": "verified" if same(want, before) else "contradiction", "now": self.json(after)}
        if same(want, after):
            return {"status": "verified"}
        # Some changes land a moment later (a clip's speed, live on 21.2.1.7, 2026-12-16: the first read-back still had the old
        # value and the call was reported as silent_failure although it had worked): look again before calling it a failure.
        for _ in range(SETTLE_READS):
            time.sleep(SETTLE_SECONDS)
            try:
                after = get()
            except Exception:  # noqa: BLE001
                break
            if same(want, after):
                return {"status": "verified", "settled": True}
        shown = {k: after.get(k) for k in want} if isinstance(want, dict) and isinstance(after, dict) else after
        return {"status": "silent_failure" if same(before, after) else "mismatch", "now": self.json(shown)}
