"""C1: Resolve's API file on this computer: every method, and every key of its option tables."""

from __future__ import annotations

import re
from typing import Any

from .base import entry

PAGES = {
    "Timeline": ["edit"],
    "TimelineItem": ["edit"],
    "MediaPool": ["media"],
    "MediaPoolItem": ["media"],
    "MediaStorage": ["media"],
    "Folder": ["media"],
    "Graph": ["color"],
    "ColorGroup": ["color"],
    "Gallery": ["color"],
    "GalleryStillAlbum": ["color"],
    "Effect": ["edit"],
    "PhotoAlbum": ["photo"],
    "PhotoAlbumItem": ["photo"],
}
VERIFIER = {"safe": "the answer itself", "nav": "read the page or playhead", "export": "the file is there"}
LEFT_OUT = {
    "Resolve.Quit": ("The AI must not close Resolve.", "Ask the user to close it."),
    "Resolve.DisableBackgroundTasksForCurrentResolveSession": ("Cannot be undone without a restart.", "Ask the user."),
}


def methods(index: Any) -> list[dict[str, Any]]:
    from resolve_studio_mcp.coverage import tools_by_method

    tools, out = tools_by_method(), []
    for cls, info in index.classes.items():
        for m in info["methods"]:
            name = f"{cls}.{m['name']}"
            reason, instead = LEFT_OUT.get(name, ("", ""))
            routes = []
            if not reason:
                for tool in tools.get(name, ())[:4] or ("call",):
                    routes.append(
                        {
                            "tier": 1,
                            "via": "api",
                            "executor": tool,
                            "call_template": m["signature"],
                            "risk": m["risk"],
                            "verifier": VERIFIER.get(m["risk"], "read back, or say unverifiable"),
                        }
                    )
            out.append(
                entry(
                    "api_method",
                    name,
                    page=PAGES.get(cls, []),
                    what=m["doc"],
                    params=m.get("params", []),
                    routes=routes,
                    requirements={"studio_only": m["studio_only"], "min_version": m["added_in"], "extras": m["needs_extras"]},
                    pitfalls=["Named as deprecated in the README."] if m["deprecated_in_readme"] else [],
                    no_route_reason=reason,
                    workaround=instead,
                    status={"documented": True, "live_result": "untested"},
                    provenance={"source": "DaVinciResolveScript.pyi"},
                )
            )
    return out


def named(text: str, tables: Any) -> set[str]:
    """The option tables named in a type, as whole words: 'list[AppendClipInfo]' -> {'AppendClipInfo'}."""
    return {w for w in re.findall(r"[A-Za-z_]+[A-Za-z0-9_]*", text or "") if w in tables}


def table_users(index: Any) -> dict[str, list[str]]:
    """{table: methods that take it or answer with it}, also through tables inside tables."""
    tables = index.typed_dicts
    inside = {t: {n for f in i.get("fields", []) for n in named(str(f.get("type")), tables)} for t, i in tables.items()}
    out: dict[str, list[str]] = {}
    for cls, info in index.classes.items():
        for m in info["methods"]:
            todo = set(named(m.get("returns") or "", tables))
            for p in m.get("params", []):
                todo |= named(str(p.get("type")), tables)
            seen: set[str] = set()
            while todo:
                table = todo.pop()
                if table not in seen:
                    seen.add(table)
                    todo |= inside.get(table, set())
            for table in sorted(seen):
                out.setdefault(table, []).append(f"{cls}.{m['name']}")
    return out


def option_keys(index: Any) -> list[dict[str, Any]]:
    """The keys of every option table in the API file, and the methods that use the table."""
    users = table_users(index)
    out = []
    for table, info in index.typed_dicts.items():
        for f in info.get("fields", []):
            used = users.get(table, [])
            out.append(
                entry(
                    "setting_key",
                    f"{table}.{f['name']}",
                    label=f["name"],
                    what=f.get("doc", ""),
                    params=[{"name": f["name"], "type": f.get("type") or f.get("annotation", "")}],
                    routes=[{"tier": 1, "via": "api", "executor": "call", "call_template": u, "risk": "", "verifier": "read back"} for u in used[:4]],
                    no_route_reason="" if used else "No method in the API file names this table directly; it is part of another table or an answer.",
                    workaround="" if used else "Use it inside the table that holds it; see api_describe.",
                    status={"documented": True, "live_result": "untested"},
                    provenance={"source": "DaVinciResolveScript.pyi", "table": table},
                )
            )
    return out
