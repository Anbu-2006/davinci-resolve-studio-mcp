"""Validate method calls against the capability index before they reach Resolve."""

from __future__ import annotations

import re
from typing import Any

from . import errors as E
from .index import CapabilityIndex

_NUMERIC_ALIASES_HINT = "float"


def split_union(annotation: str) -> list[str]:
    """Split 'A | list[B | C] | None' at top level."""
    parts, depth, cur = [], 0, ""
    for ch in annotation:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "|" and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def check_value(value: Any, annotation: str | None, index: CapabilityIndex, path: str,
                warnings: list[str]) -> str | None:
    """Return an error string if value clearly does not match annotation, else None. Unknown types pass."""
    if not annotation:
        return None
    if isinstance(value, dict) and set(value) == {"$const"}:
        return None  # resolved to resolve.<NAME> on the live object
    alternatives = split_union(annotation)
    problems = []
    for alt in alternatives:
        err = _check_one(value, alt, index, path, warnings)
        if err is None:
            return None
        problems.append(err)
    return problems[0] if len(problems) == 1 else f"{path}: expected {annotation}, got {type(value).__name__}"


def _check_one(value: Any, alt: str, index: CapabilityIndex, path: str, warnings: list[str]) -> str | None:
    base = alt.split("[", 1)[0].strip()
    if alt in ("Any", "object") or not alt:
        return None
    if alt == "None":
        return None if value is None else f"{path}: expected None"
    if alt == "str":
        return None if isinstance(value, str) else f"{path}: expected str"
    if alt == "bool":
        return None if isinstance(value, bool) else f"{path}: expected bool"
    if alt == "int":
        return None if isinstance(value, int) and not isinstance(value, bool) else f"{path}: expected int"
    if alt == "float":
        return None if isinstance(value, (int, float)) and not isinstance(value, bool) else f"{path}: expected number"
    if base in ("list", "tuple"):
        if not isinstance(value, (list, tuple)):
            return f"{path}: expected list"
        inner = alt[len(base) + 1:-1] if "[" in alt else None
        if inner:
            for i, v in enumerate(value[:200]):
                err = check_value(v, inner, index, f"{path}[{i}]", warnings)
                if err:
                    return err
        return None
    if base == "dict":
        return None if isinstance(value, dict) else f"{path}: expected dict"
    if alt in index.literals:
        allowed = index.literals[alt]
        return None if value in allowed else f"{path}: expected one of {allowed}"
    if alt in index.typed_dicts:
        if not isinstance(value, dict):
            # Resolve often accepts simpler forms too (e.g. ImportMedia takes plain path strings per its README)
            warnings.append(f"{path}: {alt} is usually a dict; passing {type(value).__name__} through")
            return None
        fields = {f["name"] for f in index.typed_dicts[alt].get("fields", [])}
        unknown = [k for k in value if k not in fields]
        if unknown and fields:
            warnings.append(f"{path}: keys not in {alt}: {unknown[:8]} (passed through)")
        return None
    if index.has_class(alt):
        return None if _is_object(value) else f"{path}: expected a {alt} handle ({{'$handle': '...'}})"
    if alt in index.aliases:  # e.g. KeyframeMode: TypeAlias = float
        target = index.aliases[alt]
        if target in ("float", "int"):
            return None if isinstance(value, (int, float)) and not isinstance(value, bool) else f"{path}: expected number"
        return None
    return None  # unknown annotation: accept


def _is_object(value: Any) -> bool:
    if isinstance(value, dict) and set(value) == {"$handle"}:
        return True
    return not isinstance(value, (str, int, float, bool, type(None), list, tuple, dict))


def bind_arguments(method: dict[str, Any], args: list[Any] | None, kwargs: dict[str, Any] | None) -> list[Any]:
    """Map positional + named arguments onto the stub's parameter order (the bridge is positional only)."""
    params = method.get("params", [])
    out = list(args or [])
    if kwargs:
        names = [p["name"].lstrip("*") for p in params]
        for name, value in kwargs.items():
            if name not in names:
                raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"{method['qualified']} has no parameter '{name}'.",
                                           fix=f"Parameters: {names}")
            pos = names.index(name)
            while len(out) < pos:
                p = params[len(out)]
                if not p.get("optional"):
                    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Missing positional argument '{p['name']}' before '{name}'.")
                out.append(_default_value(p))
            if pos < len(out):
                out[pos] = value
            else:
                out.append(value)
    return out


def _default_value(param: dict[str, Any]) -> Any:
    raw = param.get("default")
    if raw in (None, "None"):
        return None
    if raw in ("True", "False"):
        return raw == "True"
    try:
        return int(raw)
    except (TypeError, ValueError):
        pass
    try:
        return float(raw)
    except (TypeError, ValueError):
        return re.sub(r"^['\"]|['\"]$", "", str(raw))


def validate_call(index: CapabilityIndex, kind: str, name: str, args: list[Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Return (method_info, warnings). Raises on unknown method or clear argument mismatch."""
    method = index.method(kind, name)
    warnings: list[str] = []
    if method is None:
        return None, warnings
    params = method.get("params", [])
    has_var = any(p["name"].startswith("*") for p in params)
    required = sum(1 for p in params if not p.get("optional") and not p["name"].startswith("*"))
    if len(args) < required:
        raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"{kind}.{name} needs {required} argument(s), got {len(args)}.",
                                   fix=f"Signature: {method['signature']}")
    if not has_var and len(args) > len(params):
        raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"{kind}.{name} takes at most {len(params)} argument(s), got {len(args)}.",
                                   fix=f"Signature: {method['signature']}")
    for i, value in enumerate(args):
        if i >= len(params):
            break
        p = params[i]
        if p["name"].startswith("*"):
            break
        err = check_value(value, p.get("type"), index, p["name"], warnings)
        if err:
            raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"{kind}.{name}: {err}", fix=f"Signature: {method['signature']}")
    return method, warnings
