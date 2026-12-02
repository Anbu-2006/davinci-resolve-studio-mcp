"""Turn Resolve values into compact JSON."""

from __future__ import annotations

import base64
from typing import Any

from .handles import HandleTable, is_remote_object

MAX_STR = 8000
NAMED = {"Project", "Timeline", "TimelineItem", "MediaPoolItem", "Folder", "PhotoAlbum", "PhotoAlbumItem", "ColorGroup"}


def ref(obj: Any, kind: str, table: HandleTable, name: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {}
    handle = table.register(obj, kind)
    if handle:
        out["handle"] = handle
    if name and kind in NAMED:
        try:
            out["name"] = obj.GetName()
        except Exception:  # noqa: BLE001
            pass
    return out or {"object": type(obj).__name__}


def to_json(value: Any, kind: str | None, table: HandleTable, depth: int = 0) -> Any:
    if depth > 12:
        return "<too deep>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + f"... <{len(value) - MAX_STR} more characters>"
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (list, tuple)):
        return [to_json(v, kind, table, depth + 1) for v in value]
    if isinstance(value, dict):
        return {str(k): to_json(v, kind, table, depth + 1) for k, v in value.items()}
    if is_remote_object(value):
        return ref(value, kind or "Object", table)
    return str(value)


def page(items: list[Any], limit: int = 100, cursor: int = 0) -> dict[str, Any]:
    limit, cursor = max(1, min(int(limit or 100), 500)), max(0, int(cursor or 0))
    out: dict[str, Any] = {"items": items[cursor : cursor + limit], "total": len(items)}
    if cursor + limit < len(items):
        out["next_cursor"] = cursor + limit
    return out
