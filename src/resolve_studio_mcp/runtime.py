"""The engine behind every tool: handles -> validation -> safety -> call -> read-back -> JSON."""

from __future__ import annotations

import time
from typing import Any

from . import errors as E
from .config import Config
from .connection import AppFactory, Connection
from .handles import ALIASES, HandleTable, is_remote_object
from .index import CapabilityIndex
from .indexer import classify_risk
from .safety import Safety
from .serialize import to_json
from .validation import bind_arguments, validate_call

OPAQUE_KINDS = {"Fusion", "FusionComp", "Object", "GalleryStill"}


def _norm(v: Any) -> Any:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return float(s)
        except ValueError:
            return s
    if isinstance(v, (list, tuple)):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _norm(x) for k, x in v.items()}
    if is_remote_object(v):
        try:
            return ("uid", str(v.GetUniqueId()))
        except Exception:  # noqa: BLE001
            return ("obj", id(v))
    return v


def values_match(expected: Any, actual: Any) -> bool:
    e, a = _norm(expected), _norm(actual)
    if isinstance(e, dict) and isinstance(a, dict):
        return all(k in a and values_match(v, a[k]) for k, v in e.items())
    if isinstance(e, float) and isinstance(a, float):
        return abs(e - a) <= max(1e-6, abs(e) * 1e-6)
    return e == a


def _clip_type(obj: Any) -> str:
    try:
        return str(obj.GetClipProperty("Type") or "")
    except Exception:  # noqa: BLE001
        return ""


def crash_guard(kind: str, method: str, args: list[Any]) -> list[str]:
    """Refuse calls known to crash or hang Resolve 21.x; return warnings for calls known to misbehave.

    Sources: community measurements collected in docs/research (quirks.json ids in brackets).
    """
    if kind == "MediaPool" and method == "AppendToTimeline":
        flat = args[0] if args and isinstance(args[0], (list, tuple)) else args
        for entry in flat:
            obj = entry.get("mediaPoolItem") if isinstance(entry, dict) else entry
            if is_remote_object(obj) and "subtitle" in _clip_type(obj).lower():
                raise E.ResolveStudioError(
                    E.BAD_ARGUMENTS, "Appending a subtitle clip by script aborts Resolve 21.x [srt-append-crash].",
                    fix="Drag the subtitle clip onto a subtitle track in Resolve, or use captions(mode='auto').")
    warnings = []
    if kind == "MediaPool" and method == "AddToPhotoAlbum":
        warnings.append("AddToPhotoAlbum returned None and added nothing on Studio 21.1.2/21.2 [photo-album-add].")
    if kind == "Project" and method in ("SetPreset", "SetProjectSettingsPreset"):
        warnings.append("Changing settings presets before the project's first save corrupted projects on 21.1 "
                        "[preset-before-save]. Save the project first.")
    if kind == "Timeline" and method == "SetSettings" and args and isinstance(args[0], dict) and \
            "useCustomSettings" not in args[0]:
        warnings.append("Timeline settings only change after useCustomSettings='1' [timeline-custom-settings].")
    return warnings


class Runtime:
    def __init__(self, config: Config | None = None, index: CapabilityIndex | None = None,
                 app_factory: AppFactory | None = None) -> None:
        self.config = config or Config.from_env()
        self.index = index or CapabilityIndex.load(self.config.cache_dir)
        self.conn = Connection(self.config, app_factory)
        self.handles = HandleTable()
        self.safety = Safety(self.config)
        self.live_loaded = False
        self.timings: dict[str, list[float]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}  # async Resolve jobs (routes.job_status)

    # ------------------------------------------------------------------ helpers (worker thread)
    def resolve_args(self, value: Any, app: Any) -> Any:
        if isinstance(value, dict):
            if set(value) == {"$handle"}:
                return self.handles.get(value["$handle"], app)[0]
            if set(value) == {"$const"}:  # e.g. {"$const": "EXPORT_OTIO"} -> resolve.EXPORT_OTIO
                name = str(value["$const"])
                if not hasattr(app, name):
                    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Resolve has no constant '{name}'.",
                                               fix="See api_describe('Resolve') constants.")
                return getattr(app, name)
            return {k: self.resolve_args(v, app) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve_args(v, app) for v in value]
        return value

    @staticmethod
    def current_project_name(app: Any) -> str | None:
        try:
            proj = app.GetProjectManager().GetCurrentProject()
            return proj.GetName() if proj else None
        except Exception:  # noqa: BLE001
            return None

    def describe_target(self, handle: str, obj: Any, kind: str) -> dict[str, Any]:
        out: dict[str, Any] = {"handle": handle, "kind": kind}
        fn = getattr(obj, "GetName", None)
        if callable(fn):
            try:
                out["name"] = fn()
            except Exception:  # noqa: BLE001
                pass
        return out

    def backup_project(self, app: Any, reason: str) -> dict[str, Any]:
        pm = app.GetProjectManager()
        proj = pm.GetCurrentProject()
        if not proj:
            raise E.ResolveStudioError(E.NOT_FOUND, "No project open to back up.")
        name = proj.GetName()
        folder = self.config.subdir("backups")
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        path = folder / f"{safe}_{time.strftime('%Y%m%d-%H%M%S')}.drp"
        ok = pm.ExportProject(name, str(path), False)
        if not ok or not path.exists():
            raise E.ResolveStudioError(E.CALL_FAILED, f"Project backup failed ({path}).",
                                       fix="Save the project in Resolve and retry; destructive actions need a backup.")
        self.safety.audit({"event": "backup", "project": name, "path": str(path), "reason": reason})
        return {"path": str(path), "bytes": path.stat().st_size}

    def _getter_for(self, kind: str, name: str, args: list[Any]) -> tuple[str, list[Any], Any] | None:
        """For SetX(..., value) find GetX(...) and the expected value."""
        if not name.startswith("Set") or not args:
            return None
        getter = "Get" + name[3:]
        g = self.index.method(kind, getter)
        if g is None:
            return None
        gparams = [p for p in g.get("params", []) if not p["name"].startswith("*")]
        greq = [p for p in gparams if not p.get("optional")]
        if len(args) == 1 and isinstance(args[0], dict) and not greq:
            return getter, [], args[0]                       # SetSettings({..}) -> GetSettings()
        if len(args) >= 2 and len(greq) <= len(args) - 1 <= len(gparams):
            return getter, list(args[:-1]), args[-1]          # SetX(key, value) -> GetX(key)
        if len(args) == 1 and not greq:
            return getter, [], args[0]                        # SetX(value) -> GetX()
        return None

    # ------------------------------------------------------------------ core invoke (worker thread)
    def invoke_sync(self, app: Any, handle: str, method: str, args: list[Any] | None = None,
                    kwargs: dict[str, Any] | None = None, confirm_token: str | None = None, verify: bool = True,
                    backup: bool = True, preview_only: bool = False, _pre_confirmed: bool = False) -> dict[str, Any]:
        """_pre_confirmed is internal: only batch_sync sets it, after confirming the whole batch."""
        obj, kind = self.handles.get(handle, app)
        info = self.index.method(kind, method)
        documented = info is not None
        if not documented:
            if not self.config.allow_undocumented or not callable(getattr(obj, method, None)):
                raise E.ResolveStudioError(
                    E.UNDOCUMENTED_BLOCKED if callable(getattr(obj, method, None)) else E.METHOD_UNKNOWN,
                    f"{kind}.{method} is not in the 21.x scripting stub.",
                    fix=("Use api_describe/capabilities to find the documented method. Undocumented methods need "
                         "RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED=1.") if kind not in OPAQUE_KINDS else
                    "Use fusion_call for Fusion objects.")
            info = {"name": method, "params": [], "qualified": f"{kind}.{method}", "signature": f"{method}(...)",
                    "risk": classify_risk(method), "returns": None}
        bound = bind_arguments(info, args, kwargs) if documented else list(args or [])
        warnings: list[str] = []
        if documented:
            _, warnings = validate_call(self.index, kind, method, bound)
        risk = info["risk"]
        project = self.current_project_name(app)
        warnings += self.safety.check_project(project, risk)
        self.safety.check_call_paths(method, info, bound)
        real_args = self.resolve_args(bound, app)
        target = self.describe_target(handle, obj, kind)
        payload = {"handle": handle, "method": method, "args": bound}
        backup_info = None
        if risk == "destructive" and not _pre_confirmed and not preview_only:
            preview = {"action": f"{kind}.{method}", "target": target, "args": bound, "project": project,
                       "signature": info.get("signature"), "doc": (info.get("doc") or "")[:300],
                       "backup": "a .drp export of the current project is made first" if backup else "NO backup"}
            self.safety.require_confirmation(payload, confirm_token, preview)
            if backup:
                backup_info = self.backup_project(app, f"{kind}.{method}")
        if preview_only:
            return {"ok": True, "dry_run": True, "would_call": f"{kind}.{method}", "target": target, "args": bound,
                    "risk": risk, "warnings": warnings}
        warnings += crash_guard(kind, method, real_args)
        getter = self._getter_for(kind, method, real_args) if verify and risk != "safe" else None
        before = None
        if getter:
            try:
                before = getattr(obj, getter[0])(*getter[1])
            except Exception:  # noqa: BLE001
                getter = None
        t0 = time.perf_counter()
        try:
            result = getattr(obj, method)(*real_args)
        except E.ResolveStudioError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise E.ResolveStudioError(E.CALL_FAILED, f"{kind}.{method} raised {type(exc).__name__}: {exc}",
                                       fix=f"Check the arguments against: {info.get('signature')}") from exc
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        out: dict[str, Any] = {"ok": True, "call": f"{kind}.{method}", "risk": risk, "ms": elapsed}
        rkind = self.index.kind_from_annotation(info.get("returns"))
        out["result"] = to_json(result, rkind, self.handles, locator_base=(handle, method, tuple(bound), None)
                                if rkind else None)
        if result is False or result is None and (info.get("returns") or "").startswith("bool"):
            warnings.append(f"Resolve returned {result!r}: the call reported failure.")
        if getter:
            out["verify"] = self._verify(obj, getter, before, result)
        if backup_info:
            out["backup"] = backup_info
        if warnings:
            out["warnings"] = warnings
        if not documented:
            out["undocumented"] = True
        self.safety.audit({"tool": "call", "target": target, "method": f"{kind}.{method}", "risk": risk,
                           "project": project, "ok": result is not False,
                           "verify": out.get("verify", {}).get("status"), "token": bool(confirm_token)})
        return out

    def _verify(self, obj: Any, getter: tuple[str, list[Any], Any], before: Any, result: Any) -> dict[str, Any]:
        name, gargs, expected = getter
        try:
            after = getattr(obj, name)(*gargs)
        except Exception as exc:  # noqa: BLE001
            return {"status": "unverifiable", "getter": name, "reason": str(exc)[:200]}
        matched = values_match(expected, after)
        unchanged = values_match(before, after) if before is not None else False
        if matched:
            status = "verified"
        elif result not in (False, None) and unchanged:
            status = "silent_failure"
        elif result in (False, None):
            status = "reported_failure"
        else:
            status = "mismatch"
        safe = lambda v: v if isinstance(v, (str, int, float, bool, type(None))) else (  # noqa: E731
            v if isinstance(v, (list, dict)) and len(str(v)) < 2000 else str(v)[:200])
        return {"status": status, "getter": name, "expected": safe(expected), "after": safe(after),
                "before": safe(before)}

    # ------------------------------------------------------------------ async wrappers for tools
    async def run(self, fn, label: str, timeout: float | None = None) -> Any:
        t0 = time.perf_counter()
        try:
            return await self.conn.acall(fn, label, timeout)
        finally:
            self.timings.setdefault(label.split(":")[0], []).append((time.perf_counter() - t0) * 1000)

    async def invoke(self, handle: str, method: str, args: list[Any] | None = None, kwargs: dict[str, Any] | None = None,
                     confirm_token: str | None = None, verify: bool = True, backup: bool = True,
                     dry_run: bool = False, timeout: float | None = None) -> dict[str, Any]:
        return await self.run(lambda app: self.invoke_sync(app, handle, method, args, kwargs, confirm_token, verify,
                                                           backup, dry_run), f"call:{method}", timeout)

    # ------------------------------------------------------------------ batch (worker thread, one round trip)
    def batch_sync(self, app: Any, calls: list[dict[str, Any]], stop_on_error: bool, confirm_token: str | None,
                   dry_run: bool) -> dict[str, Any]:
        risks = []
        for c in calls:
            h = c.get("handle", "resolve")
            kind = self.handles.kind_of(h) if not isinstance(h, dict) else None
            risks.append(self.index.risk(kind, c["method"]) if kind else classify_risk(c["method"]))
        destructive = [i for i, r in enumerate(risks) if r == "destructive"]
        backup_info = None
        if destructive and not dry_run:
            payload = {"batch": [{"handle": c.get("handle"), "method": c["method"], "args": c.get("args"),
                                  "kwargs": c.get("kwargs")} for c in calls]}
            preview = {"destructive_steps": [{"step": i, "method": calls[i]["method"], "handle": calls[i].get("handle")}
                                             for i in destructive],
                       "steps": len(calls), "project": self.current_project_name(app),
                       "backup": "one .drp export before the batch"}
            self.safety.require_confirmation(payload, confirm_token, preview)
            backup_info = self.backup_project(app, "batch")
        results: list[Any] = []
        for i, c in enumerate(calls):
            try:
                handle = self._deref(c.get("handle", "resolve"), results)
                args = self._deref(c.get("args", []), results)
                kwargs = self._deref(c.get("kwargs"), results)
                res = self.invoke_sync(app, handle, c["method"], args, kwargs, verify=c.get("verify", True),
                                       backup=False, preview_only=dry_run, _pre_confirmed=bool(destructive))
                results.append(res)
            except E.ResolveStudioError as exc:
                results.append({"ok": False, "error": exc.to_dict(), "step": i})
                if stop_on_error:
                    break
        ok = all(r.get("ok") for r in results) and len(results) == len(calls)
        silent = [i for i, r in enumerate(results) if r.get("verify", {}).get("status") == "silent_failure"]
        out = {"ok": ok, "steps": len(calls), "done": len(results), "results": results}
        if silent:
            out["silent_failures"] = silent
        if backup_info:
            out["backup"] = backup_info
        return out

    def _deref(self, value: Any, results: list[Any]) -> Any:
        """Replace {"$ref": "2.result.handle"} with values from earlier batch results."""
        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                path = str(value["$ref"]).split(".")
                cur: Any = results[int(path[0])]
                for part in path[1:]:
                    cur = cur[int(part)] if isinstance(cur, list) else cur[part]
                if isinstance(cur, dict) and "handle" in cur and set(cur) <= {"handle", "kind", "name"}:
                    return {"$handle": cur["handle"]}
                return cur
            return {k: self._deref(v, results) for k, v in value.items()}
        if isinstance(value, list):
            return [self._deref(v, results) for v in value]
        if isinstance(value, str) and value.startswith("$ref:"):
            ref = self._deref({"$ref": value[5:]}, results)
            return ref["$handle"] if isinstance(ref, dict) and "$handle" in ref else ref
        return value


__all__ = ["Runtime", "values_match", "ALIASES"]
