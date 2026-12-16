"""The catalog: one entry for everything Resolve can do, with how to reach it or why that is not possible.

It is built on the user's computer, from the user's own Resolve, into <data folder>/catalog/. Nothing of it goes into git: only counts do.
Raw lists go to .inventory/<version>/ of the source checkout, or to <data folder>/inventory/<version>/ in an installed server (never in git).
It ships with the server (build_catalog), so every install can build the catalog of its own Resolve.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def checkout() -> Path | None:
    """The source checkout this package runs from (src/resolve_studio_mcp/catalogkit -> repo), or None in an installed server."""
    root = Path(__file__).resolve().parents[3]
    return root if (root / "pyproject.toml").is_file() and (root / "tools" / "catalog").is_dir() else None


ROOT = checkout()

KINDS = (
    "api_method",
    "setting_key",
    "fusion_tool",
    "fusion_input",
    "fusion_action",
    "effect",
    "transition",
    "title",
    "generator",
    "render_format",
    "render_codec",
    "preset",
    "keyboard_command",
    "menu_item",
    "feature",
    "ai_feature",
    "native_mcp_tool",
)
LISTS = ("page", "aliases", "params", "routes", "pitfalls", "examples")
OBJECTS = ("requirements", "status", "provenance")
TEXTS = ("label", "what", "when_to_use", "when_not", "doc_ref", "no_route_reason", "workaround")


def entry(kind: str, name: str, **fields: Any) -> dict[str, Any]:
    """One entry. A wrong field name is an error, so that no source can invent its own fields."""
    assert kind in KINDS, kind
    unknown = set(fields) - {*LISTS, *OBJECTS, *TEXTS}
    assert not unknown, f"{kind} {name}: unknown fields {sorted(unknown)}"
    out: dict[str, Any] = {"id": f"{kind}:{name}", "kind": kind, "label": name}
    out.update({k: [] for k in LISTS})
    out.update({k: {} for k in OBJECTS})
    out.update({k: "" for k in TEXTS if k != "label"})
    out.update(fields)
    return out


class Catalog:
    """SQLite file. Each source replaces only its own entries, so sources can be run again one by one."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.executescript(
            "create table if not exists entries (id text primary key, kind text, source text, data text);"
            "create table if not exists facts (key text primary key, value text);"
            "create index if not exists by_kind on entries (kind);"
        )

    def put(self, source: str, entries: Iterable[dict[str, Any]]) -> int:
        rows = {e["id"]: (e["id"], e["kind"], source, json.dumps(e, ensure_ascii=False)) for e in entries}
        with self.db:
            self.db.execute("delete from entries where source = ?", (source,))
            self.db.executemany("insert or replace into entries values (?, ?, ?, ?)", rows.values())
        self.fact(f"built:{source}", time.strftime("%Y-%m-%d %H:%M:%S"))
        return len(rows)

    def change(self, entries: Iterable[dict[str, Any]]) -> None:
        """Other contents for entries that are there; their source stays."""
        with self.db:
            self.db.executemany("update entries set data = ? where id = ?", [(json.dumps(e, ensure_ascii=False), e["id"]) for e in entries])

    def fact(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute("insert or replace into facts values (?, ?)", (key, value))

    def facts(self) -> dict[str, str]:
        return dict(self.db.execute("select key, value from facts"))

    def all(self, kind: str = "") -> list[dict[str, Any]]:
        sql, args = ("select data from entries where kind = ? order by id", (kind,)) if kind else ("select data from entries order by id", ())
        return [json.loads(r[0]) for r in self.db.execute(sql, args)]

    def counts(self) -> dict[str, int]:
        return dict(self.db.execute("select kind, count(*) from entries group by kind order by kind"))

    def close(self) -> None:
        self.db.close()


def data_dir() -> Path:
    from resolve_studio_mcp.config import Config

    return Config.from_env().data_dir / "catalog"


def key_of(version: str) -> str:
    """Resolve version and fingerprint of its API file: if either changes, the catalog is built again."""
    return f"{version}-{stub_sha()[:12]}"


def stub_sha() -> str:
    from resolve_studio_mcp import indexer

    return indexer.stub_sha()


def open_catalog(version: str) -> Catalog:
    return Catalog(data_dir() / f"{key_of(version)}.sqlite")


def inventory_dir(root: Path | None = None) -> Path:
    """Where the raw lists are: .inventory of the checkout, else the data folder."""
    root = root if root is not None else ROOT
    return root / ".inventory" if root is not None else data_dir().parent / "inventory"


def raw(version: str, name: str, data: Any) -> Path:
    """Keep the unchanged list of a source, outside git."""
    path = inventory_dir() / version / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return path
