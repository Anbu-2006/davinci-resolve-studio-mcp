"""Convert Resolve return values into compact JSON. Runs on the worker thread (it may call GetName)."""

from __future__ import annotations

import base64
from typing import Any

from .handles import HandleTable, is_remote_object

MAX_STR = 20000
NAME_LIMIT = 200  # include names for object lists up to this size


def to_json(value: Any, kind: str | None, table: HandleTable, locator_base: tuple | None = None,
            index: Any = None, _depth: int = 0) -> Any:
    if _depth > 12:
        return "<max depth>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + f"... <truncated {len(value) - MAX_STR} chars>"
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii"), "bytes": len(value)}
    if isinstance(value, (list, tuple)):
        named = len(value) <= NAME_LIMIT
        return [to_json(v, kind, table, locator_base, i, _depth + 1) if not is_remote_object(v)
                else object_ref(v, kind, table, _loc(locator_base, i), with_name=named) for i, v in enumerate(value)]
    if isinstance(value, dict):
        named = len(value) <= NAME_LIMIT
        return {str(k): (to_json(v, kind, table, locator_base, k, _depth + 1) if not is_remote_object(v)
                         else object_ref(v, kind, table, _loc(locator_base, k), with_name=named))
                for k, v in value.items()}
    return object_ref(value, kind, table, _loc(locator_base, index), with_name=True)


def _loc(base: tuple | None, key: Any) -> tuple | None:
    if base is None:
        return None
    parent, method, args, _ = base
    return (parent, method, args, key)


def object_ref(obj: Any, kind: str | None, table: HandleTable, locator: tuple | None, with_name: bool = True) -> dict:
    handle = table.register(obj, kind, locator)
    ref: dict[str, Any] = {"handle": handle, "kind": kind or "Object"}
    if with_name:
        for getter in ("GetName",):
            fn = getattr(obj, getter, None)
            if callable(fn):
                try:
                    name = fn()
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(name, str) and name:
                    ref["name"] = name
                    break
    return ref


def paginate(items: list[Any], limit: int, cursor: int) -> dict[str, Any]:
    limit = max(1, min(int(limit or 100), 1000))
    cursor = max(0, int(cursor or 0))
    page = items[cursor:cursor + limit]
    nxt = cursor + limit if cursor + limit < len(items) else None
    return {"items": page, "total": len(items), "cursor": cursor, "next_cursor": nxt}
