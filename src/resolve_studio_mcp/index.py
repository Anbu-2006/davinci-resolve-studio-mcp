"""Runtime view of the capability index (built locally by ``indexer.py`` from the user's own Resolve install)."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

from . import examples, indexer, motion_intent
from .catalog import catalog_entries
from .search import Entry, Search, task_entries, tool_entries

API_ROOT_CLASSES = ("Resolve", "ProjectManager", "Project", "MediaPool", "MediaStorage", "Gallery")
KINDS = ("task", "tool", "feature", "method", "fusion_tool", "doc", "catalog")


def load_capability_map() -> dict[str, Any]:
    try:
        text = resources.files("resolve_studio_mcp.data").joinpath("capability_map.json").read_text(encoding="utf-8")
        return json.loads(text)
    except (FileNotFoundError, ModuleNotFoundError, json.JSONDecodeError):
        return {"features": [], "routes": {}}


class CapabilityIndex:
    def __init__(self, data: dict[str, Any], capability_map: dict[str, Any] | None = None) -> None:
        self.data = data
        self.classes: dict[str, Any] = data.get("api", {}).get("classes", {})
        self.typed_dicts: dict[str, Any] = data.get("api", {}).get("typed_dicts", {})
        self.aliases: dict[str, str] = data.get("api", {}).get("aliases", {})
        self.fusion_tools: dict[str, Any] = data.get("fusion", {}).get("tools", {})
        self.docs: dict[str, list[dict[str, Any]]] = data.get("docs", {})
        self._doc_by_id = {s["id"]: s for secs in self.docs.values() for s in secs}
        self.map = capability_map if capability_map is not None else load_capability_map()
        self._search: Search | None = None
        self._more: Search | None = None
        self.meaning: Any = None  # embed.Meaning, if the small model is installed
        self.skip = ""  # an example question to leave out: only for the measurement of the search
        self._examples: examples.Examples | None = None
        self._at: dict[str, Entry] = {}
        self.catalog_dir: Path | None = None
        self._methods: dict[tuple[str, str], dict[str, Any]] = {}
        for cls, info in self.classes.items():
            for m in info.get("methods", []):
                self._methods[(cls, m["name"])] = m
        self.constants = {n for c in self.classes.values() for n in c.get("constants", [])}
        self.literals: dict[str, list[str]] = {}
        for name, expr in self.aliases.items():
            if expr and expr.startswith("Literal["):
                self.literals[name] = re.findall(r"'([^']*)'", expr)

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, cache_dir: Path) -> CapabilityIndex:
        out = cls._load(cache_dir)
        out.catalog_dir = cache_dir.parent / "catalog"
        return out

    @classmethod
    def _load(cls, cache_dir: Path) -> CapabilityIndex:
        """Cached index if it matches this Resolve; otherwise rebuild. Without Resolve's docs: an empty, still usable index."""
        path = cache_dir / "capabilities.json"
        stamp = indexer.source_stamp()
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("format") == indexer.INDEX_FORMAT and data.get("source", {}).get("stamp") == stamp:
                    return cls(data)
            except (OSError, json.JSONDecodeError):
                pass
        try:
            data = indexer.build_index()
        except (FileNotFoundError, OSError, SyntaxError) as exc:
            return cls({"missing": f"{type(exc).__name__}: {exc}"})
        try:
            indexer.write_index(data, cache_dir)
        except OSError:
            pass
        return cls(data)

    @property
    def available(self) -> bool:
        return bool(self._methods)

    @property
    def api_version(self) -> str:
        """The newest version in the API file's changelog, e.g. '21.2.1'; '' without one."""
        return str((self.data.get("source") or {}).get("scripting_changelog_latest") or "")

    # ------------------------------------------------------------------ API lookups
    def method(self, cls: str, name: str) -> dict[str, Any] | None:
        return self._methods.get((cls, name))

    def has_class(self, cls: str) -> bool:
        return cls in self.classes

    def methods_of(self, cls: str) -> list[dict[str, Any]]:
        return list(self.classes.get(cls, {}).get("methods", []))

    def kind_from_annotation(self, annotation: str | None) -> str | None:
        """'Timeline | None' -> 'Timeline'; 'list[TimelineItem]' -> 'TimelineItem'; 'dict[int, X]' -> 'X'."""
        if not annotation:
            return None
        names = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", annotation)
        for n in reversed(names):  # element types come last in list[...] / dict[k, v]
            if n in self.classes:
                return n
        return None

    def doc_section(self, section_id: str) -> dict[str, Any] | None:
        return self._doc_by_id.get(section_id)

    def doc_topics(self) -> dict[str, list[dict[str, str]]]:
        return {src: [{"id": s["id"], "title": s["title"]} for s in secs] for src, secs in self.docs.items()}

    def feature(self, name: str) -> dict[str, Any] | None:
        n = name.lower().strip()
        feats = self.map.get("features", [])
        return next((f for f in feats if f["feature"].lower() == n), None) or next((f for f in feats if n in f["feature"].lower()), None)

    def describe_class(self, cls: str) -> dict[str, Any] | None:
        info = self.classes.get(cls)
        if info is None:
            return None
        groups: dict[str, list[str]] = {}
        for m in info.get("methods", []):
            groups.setdefault(m["risk"], []).append(m["name"])
        return {
            "class": cls,
            "doc": info.get("doc", ""),
            "constants": info.get("constants", [])[:80],
            "methods": len(info.get("methods", [])),
            "by_risk": groups,
            "obtained_from": sorted(
                {
                    f"{c}.{m['name']}"
                    for c, ci in self.classes.items()
                    for m in ci.get("methods", [])
                    if self.kind_from_annotation(m.get("returns")) == cls
                }
            )[:20],
        }

    def risk(self, cls: str, name: str) -> str:
        m = self.method(cls, name)
        return m["risk"] if m else indexer.classify_risk(name)

    # ------------------------------------------------------------------ search
    def _searcher(self) -> Search:
        if self._search is None:
            self._search = Search(self._entries())
        return self._search

    def _entries(self) -> list[Entry]:
        from . import registry
        from .config import DEFAULT_TOOLSETS
        from .coverage import tools_by_method

        specs, covered = registry.load_all(), tools_by_method()
        out = [*task_entries(specs, DEFAULT_TOOLSETS), *tool_entries(specs, DEFAULT_TOOLSETS)]
        for f in self.map.get("features", []):
            routes = sorted(f["routes"])
            hit = {
                "type": "feature",
                "id": f"map_feature:{f['feature']}",
                "page": f["page"],
                "feature": f["feature"],
                "edition": f["edition"],
                "routes": routes,
                "best_route": best_route(routes),
                "how": route_how(f["routes"]),
                "tested": f.get("tested", False),
            }
            out.append(Entry("feature", f["feature"], hit, f["feature"], (), f["page"]))
        for (cls, name), m in self._methods.items():
            hit = {
                "type": "method",
                "id": f"api_method:{cls}.{name}",
                "method": f"{cls}.{name}",
                "signature": m["signature"],
                "risk": m["risk"],
                "studio_only": m["studio_only"],
                "added_in": m["added_in"],
                "tools": list(covered.get(f"{cls}.{name}", ())[:4]) or ["call"],
            }
            out.append(Entry("method", f"{cls}.{name}", hit, f"{cls} {name}", (), m.get("doc", "")[:160]))
        for tid, tool in self.fusion_tools.items():
            hit = {
                "type": "fusion_tool",
                "id": f"fusion_tool:{tid}",
                "tool_id": tid,
                "name": tool["name"],
                "category": tool.get("category"),
                "controls": len(tool.get("controls", [])),
                "tools": ["edit_fusion", "fusion_tools"],
            }
            out.append(Entry("fusion_tool", tid, hit, f"{tid} {tool['name']}", (tool.get("category") or "",), tool.get("summary", "")[:120]))
        for s in self._doc_by_id.values():
            hit = {"type": "doc", "id": f"doc:{s['id']}", "title": s["title"], "how": f"guide(topic='{s['id']}')"}
            out.append(Entry("doc", s["id"], hit, s["title"], (), s["text"][:600]))
        if self.catalog_dir is not None:
            out += catalog_entries(self.catalog_dir, indexer.stub_sha(), api_version=self.api_version)
        return out

    def search(self, query: str, limit: int = 20, kinds: tuple[str, ...] = KINDS) -> list[dict[str, Any]]:
        hits = [e.hit | {"score": round(points, 2)} for points, e in self._found(query, limit, kinds)]
        if "tool" not in kinds and "task" not in kinds:
            return hits
        tools = {e.hit.get("tool"): e for e in self._searcher().entries if e.kind == "tool"}
        return motion_intent.rerank(query, hits, lambda name: (tools[name].hit | {"score": 0.0}) if name in tools else None)[:limit]

    def _found(self, query: str, limit: int, kinds: tuple[str, ...] = KINDS) -> list[tuple[float, Entry]]:
        """Words of the entry (BM25), and the nearest example questions: by meaning if the small model is there, otherwise by words."""
        by_words = self._searcher().find(query, max(limit, 50), kinds)
        if self._examples is None:
            self._examples = examples.Examples()
            self._at = {}
            for e in self._searcher().entries:
                for name in examples.names(e):
                    self._at.setdefault(name, e)
        near: list[tuple[int, float]] = []
        if self.meaning is not None:
            if self.meaning.proc is None and not self.meaning.dead:
                self.meaning.start([q for q, _ in self._examples.pairs])
            near = self.meaning.near(query, 200)
        if near:
            answers, how = self._examples.answers(near, 6, self.skip), examples.BY_MEANING
        else:
            answers, how = self._examples.answers(self._examples.by_words(query), 4, self.skip), examples.BY_WORDS
        return examples.mix(by_words, answers, how, self._at, kinds, limit)

    def reload_catalog(self) -> None:
        """A new catalog was built: search it from the next call on."""
        self._search, self._more, self._examples, self._at = None, None, None, {}

    def more(self) -> Search:
        """Kinds that are only searched when asked for: every Fusion input, setting key, codec, ..."""
        if self._more is None:
            from .catalog import MORE_KINDS

            self._more = Search(
                catalog_entries(self.catalog_dir, indexer.stub_sha(), MORE_KINDS, self.api_version) if self.catalog_dir is not None else []
            )
        return self._more

    def browse(self, query: str, kinds: list[str], page: str, route: str, status: str) -> list[dict[str, Any]]:
        """All hits that fit the filters, best first; without a query in the order of their ids."""
        from .catalog import MORE_KINDS

        sources = [self._searcher(), *([self.more()] if set(kinds) & set(MORE_KINDS) else [])]
        if query.strip():
            found = [h for src in sources for h in (self._found(query, 2000) if src is sources[0] else src.find(query, 2000, KINDS))]
            entries = [e for _, e in (sorted(found, key=lambda x: -x[0]) if len(sources) > 1 else found)]
        else:
            entries = sorted((e for src in sources for e in src.entries), key=lambda e: e.hit["id"])
        out, seen = [], set()
        for e in entries:
            h = e.hit
            if h["id"] in seen or kinds and kind_of(h) not in kinds and h["type"] not in kinds:
                continue
            pages = h.get("page") or []
            if page and page not in ([pages.lower()] if isinstance(pages, str) else pages):
                continue
            if route and route != way_of(h) or status and status not in status_of(h):
                continue
            seen.add(h["id"])
            out.append(h)
        return out

    def stats(self) -> dict[str, Any]:
        base = dict(self.data.get("stats", {}))
        base["capability_map"] = self.map.get("summary", {})
        return base


def kind_of(h: dict[str, Any]) -> str:
    return str(h.get("kind") or h["id"].split(":", 1)[0])


def way_of(h: dict[str, Any]) -> str:
    """api, fusion, keyboard, uia, ... or none."""
    if h["type"] == "catalog":
        return str(h["route"])
    if h["type"] == "task":
        return "none" if h["possible"] == "no" else "tool"
    return {"tool": "tool", "method": "api", "fusion_tool": "fusion", "doc": "guide"}.get(h["type"], "tool")


def status_of(h: dict[str, Any]) -> str:
    from .docpages import live_of

    return live_of(h["tool"]) if h.get("tool") else str(h.get("live_result", "untested"))


def example_call(tool: str) -> str:
    """A real call of a tool, from its help page: tool(arg=value, ...)."""
    from .docpages import notes

    examples = (notes("tools").get(tool) or {}).get("examples") or []
    if not examples:
        return ""
    args = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in examples[0].items())
    return f"{tool}({args})"


def summary(h: dict[str, Any]) -> dict[str, Any]:
    """One hit in short: id, what it is, the best way, how to call it, and whether it was tried live."""
    call = h.get("call") or h.get("how") or (f"{h['tool']}(...)" if h.get("tool") else "")
    if h["type"] == "method":
        call = f"call(method=...) {h['signature']}" if h["tools"] == ["call"] else f"{h['tools'][0]}, or call: {h['signature']}"
    if h["type"] == "fusion_tool":
        call = f"fusion_build(comp='fc:...', spec={{'nodes': [{{'name': 'my_node', 'type': '{h['tool_id']}'}}]}})"
    if h["type"] == "tool" and h.get("tool"):
        call = example_call(str(h["tool"])) or call
    return {
        "id": h["id"],
        "kind": kind_of(h),
        "what": h.get("task") or h.get("what") or h.get("name") or h.get("feature") or h.get("title") or h.get("method"),
        "route": way_of(h),
        "call": call[0] if isinstance(call, list) else call,
        "live": status_of(h),
        **{k: h[k] for k in ("type", "possible", "tool", "tools", "task", "how", "needs", "why", "instead", "load_first", "actions") if h.get(k)},
    }


_ROUTE_PREFERENCE = ["A", "C", "D", "E", "F", "G", "H", "I", "B", "J", "K", "L"]
_ROUTE_TOOL = {
    "A": "a tool of the matching toolset (see capabilities)",
    "B": "undocumented: not offered",
    "C": "edit_fusion, fusion_comps",
    "D": "clip_effects",
    "E": "apply_grade action=drx, gallery",
    "F": "luts action=install, then set_grade lut",
    "G": "install_fusion_template, then insert_element",
    "H": "interchange, import_media",
    "I": "the same as A",
    "J": "keyboard_command (off by default)",
    "K": "by hand in Resolve",
    "L": "not possible from outside Resolve",
}


def best_route(routes: list[str]) -> str:
    for r in _ROUTE_PREFERENCE:
        if r in routes:
            return r
    return "L"


def route_how(routes: dict[str, Any]) -> list[str]:
    return [f"{r}: {_ROUTE_TOOL.get(r, '')} ({', '.join(v.get('evidence', [])[:2])})" for r, v in sorted(routes.items())]
