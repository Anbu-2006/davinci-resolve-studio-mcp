"""Several tool calls as one: checked before the first one runs, with one undo group, and taken back completely if one fails."""

from __future__ import annotations

import inspect
import json
import time
import typing
from typing import Any

from pydantic import TypeAdapter, ValidationError

from .engine import Ctx
from .errors import NeedsConfirmation, ResolveError, need
from .plans import PlanStop
from .registry import CONTROL, ToolSpec, load_all
from .sessions import comp_print
from .versions import fingerprint


def checked(spec: ToolSpec, args: dict[str, Any]) -> dict[str, Any]:
    """The arguments with their real types. Unknown and missing ones are errors, as in a normal call."""
    hints = typing.get_type_hints(spec.fn, include_extras=True)
    params = list(inspect.signature(spec.fn).parameters.values())[1:]
    known = {p.name for p in params if p.name != "confirm"}
    args = {k: v for k, v in args.items() if k not in CONTROL and (k != "timeline" or k in known)}
    wrong = sorted(set(args) - known)
    need(not wrong, "BAD_ARGUMENTS", f"{spec.name} has no argument {', '.join(wrong)}.", f"It takes: {', '.join(sorted(known))}.")
    absent = [p.name for p in params if p.default is inspect.Parameter.empty and p.name not in args]
    need(not absent, "BAD_ARGUMENTS", f"{spec.name} needs {', '.join(absent)}.")
    out = {}
    for k, v in args.items():
        try:
            out[k] = TypeAdapter(hints[k]).validate_python(v)
        except ValidationError as exc:
            raise ResolveError("BAD_ARGUMENTS", f"{spec.name}: {k}: {exc.errors()[0]['msg']}") from exc
    return out


def fill(value: Any, results: list[Any]) -> Any:
    """{'$result': [0, 'item', 'handle']} is a value from the answer of an earlier step."""
    if isinstance(value, dict):
        if set(value) == {"$result"}:
            path = value["$result"] if isinstance(value["$result"], list) else [value["$result"]]
            need(path and isinstance(path[0], int) and path[0] < len(results), "BAD_ARGUMENTS", f"There is no earlier step {path[:1]}.")
            found: Any = results
            for part in path:
                try:
                    found = found[part]
                except (KeyError, IndexError, TypeError) as exc:
                    raise ResolveError("BAD_ARGUMENTS", f"Step {path[0]} has no {path[1:]} in its answer.") from exc
            return found
        return {k: fill(v, results) for k, v in value.items()}
    return [fill(v, results) for v in value] if isinstance(value, list) else value


def same_soon(check: Any, seconds: float = 3.0) -> bool:
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def take_back(c: Ctx, before: Any) -> dict[str, Any]:
    """Undo everything this call did, newest step first, and look whether the timeline and the compositions are as before."""
    steps, bad = [], []
    for comp in c.groups.values():
        comp.EndUndo(True)
        comp.DoAction("Comp_Undo", {})
    prints = {h: p for h, p in c.prints.items()}
    for label, undo in reversed(c.undo):
        try:
            undo()
            steps.append(label)
        except Exception as exc:  # noqa: BLE001 - go on with the rest, and report it
            bad.append(f"{label}: {exc}")
    for handle, comp in c.groups.items():
        if handle in c.made:  # it went away together with its clip
            continue
        if not same_soon(lambda comp=comp, handle=handle: json.dumps(comp_print(comp), default=str) == prints[handle]):
            bad.append(f"the composition {handle} is not as before")
    c.groups.clear()
    now = json.dumps(fingerprint(c.pinned), default=str) if c.pinned is not None else None
    if now != before:
        bad.append("the timeline is not as before")
    return {"undone": steps, "compositions": len(prints), "status": "verified" if not bad else "mismatch", "problems": bad}


def close_groups(c: Ctx) -> None:
    """End every undo group this batch opened (StartUndo/EndUndo: Fusion 8 Scripting Guide, Composition, pp. 70 and 92)."""
    for comp in c.groups.values():
        try:
            comp.EndUndo(True)
        except Exception:  # noqa: BLE001 - a broken composition must not hide the first error
            pass
    c.groups.clear()


def run(c: Ctx, ops: list[dict[str, Any]], atomic: bool) -> dict[str, Any]:
    specs = load_all()
    plan: list[tuple[ToolSpec, dict[str, Any]]] = []
    for n, op in enumerate(ops):  # every step is looked at before the first one runs
        need(
            isinstance(op.get("tool"), str) and isinstance(op.get("args", {}), dict) and set(op) <= {"tool", "args"},
            "BAD_ARGUMENTS",
            f"Step {n}: use {{tool, args}}.",
        )
        spec = specs.get(op["tool"])
        need(
            spec is not None and spec.session and not spec.is_async and spec.name != "batch",
            "BAD_ARGUMENTS",
            f"Step {n}: '{op['tool']}' cannot be a step of batch.",
            f"Possible: {', '.join(sorted(s.name for s in specs.values() if s.session and not s.is_async and s.name != 'batch'))}.",
        )
        if "$result" not in json.dumps(op.get("args", {})):
            checked(spec, op.get("args", {}))
        plan.append((spec, op.get("args", {})))
    if c.planning:
        raise PlanStop("run several steps", steps=[{"tool": s.name, "args": a} for s, a in plan], atomic=atomic)
    before = json.dumps(fingerprint(c.pinned), default=str) if c.pinned is not None else None
    c.atomic = atomic
    results: list[Any] = []
    rows: list[dict[str, Any]] = []
    for n, (spec, args) in enumerate(plan):
        t0 = time.perf_counter()
        try:
            out = spec.fn(c, **checked(spec, fill(args, results)))
        except (ResolveError, NeedsConfirmation, PlanStop) as exc:
            rows.append({"step": n, "tool": spec.name, "ok": False, "error": exc.to_dict()})
            if atomic:
                back = take_back(c, before)
                return {
                    "results": rows,
                    "done": 0,
                    "asked_for": len(plan),
                    "failed_calls": [n],
                    "atomic": True,
                    "taken_back": back,
                    "verify": "mismatch",
                }
            results.append(None)
            break
        except BaseException:
            close_groups(c)  # an unexpected error: Fusion's undo groups are closed, never left open
            raise
        results.append(out)
        rows.append({"step": n, "tool": spec.name, "ok": True, "ms": round((time.perf_counter() - t0) * 1000), "result": out})
    close_groups(c)
    failed = [r["step"] for r in rows if not r["ok"]]
    return {"results": rows, "done": len(rows) - len(failed), "asked_for": len(plan), "failed_calls": failed, "atomic": atomic}
