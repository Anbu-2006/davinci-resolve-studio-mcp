"""Check a call's arguments against Resolve's own API file before the call is made. Unknown types are let through."""

from __future__ import annotations

from typing import Any

from .errors import ResolveError
from .handles import is_remote_object
from .index import CapabilityIndex


def split_union(annotation: str) -> list[str]:
    """Split 'A | list[B | C] | None' at the top level."""
    parts, depth, cur = [], 0, ""
    for ch in annotation:
        depth += (ch == "[") - (ch == "]")
        if ch == "|" and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return parts + ([cur.strip()] if cur.strip() else [])


def check_value(value: Any, annotation: str | None, index: CapabilityIndex, path: str) -> str | None:
    """None if the value fits, otherwise a short error text."""
    if not annotation:
        return None
    problems = []
    for alt in split_union(annotation):
        err = _check_one(value, alt, index, path)
        if err is None:
            return None
        problems.append(err)
    real = [p for p in problems if not p.endswith("expected None, got " + type(value).__name__)]
    return real[0] if len(real) == 1 else f"{path}: expected {annotation}, got {type(value).__name__}"


def _check_one(value: Any, alt: str, index: CapabilityIndex, path: str) -> str | None:
    base = alt.split("[", 1)[0].strip()
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    simple = {
        "str": isinstance(value, str),
        "bool": isinstance(value, bool),
        "None": value is None,
        "int": isinstance(value, int) and not isinstance(value, bool),
        "float": number,
    }
    if alt in simple:
        return None if simple[alt] else f"{path}: expected {alt}, got {type(value).__name__}"
    if base in ("list", "tuple"):
        if not isinstance(value, (list, tuple)):
            return f"{path}: expected a list, got {type(value).__name__}"
        inner = alt[len(base) + 1 : -1] if "[" in alt else None
        for i, v in enumerate(value[:200]) if inner else ():
            err = check_value(v, inner, index, f"{path}[{i}]")
            if err:
                return err
        return None
    if base == "dict":
        return None if isinstance(value, dict) else f"{path}: expected an object"
    if base == "Literal":
        allowed = [p.strip().strip("'\"") for p in alt[alt.index("[") + 1 : -1].split(",")]
        return None if value in allowed else f"{path}: expected one of {allowed}"
    if alt in index.literals:
        return None if value in index.literals[alt] else f"{path}: expected one of {index.literals[alt]}"
    if alt in index.typed_dicts:
        if not isinstance(value, dict):
            return f"{path}: expected an object ({alt})"
        fields = {f["name"] for f in index.typed_dicts[alt].get("fields", [])}
        unknown = [k for k in value if k not in fields]
        return f"{path}: unknown key(s) {unknown[:6]}; allowed: {sorted(fields)[:60]}" if unknown and fields else None
    if index.has_class(alt):
        return None if is_remote_object(value) else f"{path}: expected a {alt}"
    if index.aliases.get(alt) in ("float", "int"):
        return None if number else f"{path}: expected a resolve constant ({alt})"
    return None


def check_call(index: CapabilityIndex, cls: str, method: str, args: list[Any]) -> None:
    """Raise BAD_ARGUMENTS if the arguments clearly do not fit. Does nothing for methods the index does not know."""
    info = index.method(cls, method)
    if info is None:
        return
    params = info.get("params", [])
    required = sum(1 for p in params if not p.get("optional"))
    variadic = any(p["name"].startswith("*") for p in params)
    if len(args) < required or (len(args) > len(params) and not variadic):
        raise ResolveError("BAD_ARGUMENTS", f"{cls}.{method} takes {required} to {len(params)} argument(s), got {len(args)}: {info['signature']}")
    for p, value in zip(params, args):
        if value is None and p.get("optional"):
            continue
        err = check_value(value, p.get("type"), index, p["name"])
        if err:
            raise ResolveError("BAD_ARGUMENTS", f"{cls}.{method}: {err}", f"Use the form {info['signature']}.")
