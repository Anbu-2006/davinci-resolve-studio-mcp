"""Runtime view of the capability index (built locally by ``indexer.py`` from the user's own Resolve install)."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

from . import errors as E
from . import indexer

API_ROOT_CLASSES = ("Resolve", "ProjectManager", "Project", "MediaPool", "MediaStorage", "Gallery")
_WORD = re.compile(r"[A-Za-z][a-z0-9]*|[0-9]+")


def _tokens(text: str) -> set[str]:
    """Split CamelCase and punctuation into lowercase tokens."""
    out = set()
    for chunk in re.split(r"[^A-Za-z0-9]+", text or ""):
        for t in _WORD.findall(chunk):
            out.add(t.lower())
    return out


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
        self._methods: dict[tuple[str, str], dict[str, Any]] = {}
        for cls, info in self.classes.items():
            for m in info.get("methods", []):
                self._methods[(cls, m["name"])] = m
        self.literals: dict[str, list[str]] = {}
        for name, expr in self.aliases.items():
            if expr.startswith("Literal["):
                self.literals[name] = re.findall(r"'([^']*)'", expr)
        # live layers (filled after connecting)
        self.live_methods: dict[str, list[str]] = {}
        self.effects: dict[str, list[dict[str, Any]]] = {}
        self.fusion_registry: list[dict[str, Any]] = []
        self.keyboard_catalog: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, cache_dir: Path | None = None, rebuild_if_missing: bool = True) -> CapabilityIndex:
        cache = cache_dir or indexer.cache_dir()
        path = cache / "capabilities.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("format") == indexer.INDEX_FORMAT or not rebuild_if_missing:
                return cls(data)  # an index written by an older version is rebuilt below
        if rebuild_if_missing:
            try:
                data = indexer.build_index()
                indexer.write_index(data, cache)
                return cls(data)
            except FileNotFoundError as exc:
                raise E.ResolveStudioError(E.INDEX_MISSING, str(exc),
                                           fix="Install DaVinci Resolve Studio, then run resolve-studio-mcp-setup.") from exc
        raise E.ResolveStudioError(E.INDEX_MISSING, f"No capability index at {path}",
                                   fix="Run resolve-studio-mcp-setup to build it.")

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
        return next((f for f in feats if f["feature"].lower() == n), None) or \
            next((f for f in feats if n in f["feature"].lower()), None)

    def describe_class(self, cls: str) -> dict[str, Any] | None:
        info = self.classes.get(cls)
        if info is None:
            return None
        groups: dict[str, list[str]] = {}
        for m in info.get("methods", []):
            groups.setdefault(m["risk"], []).append(m["name"])
        return {"class": cls, "doc": info.get("doc", ""), "constants": info.get("constants", [])[:80],
                "methods": len(info.get("methods", [])), "by_risk": groups,
                "obtained_from": sorted({f"{c}.{m['name']}" for c, ci in self.classes.items() for m in ci.get("methods", [])
                                         if self.kind_from_annotation(m.get("returns")) == cls})[:20]}

    def risk(self, cls: str, name: str) -> str:
        m = self.method(cls, name)
        return m["risk"] if m else indexer.classify_risk(name)

    # ------------------------------------------------------------------ search
    def search(self, query: str, limit: int = 20, kinds: tuple[str, ...] = ("feature", "method", "fusion_tool",
                                                                              "effect", "command", "doc")) -> list[dict[str, Any]]:
        q = _tokens(query)
        ql = query.lower().strip()
        if not q:
            return []
        hits: list[tuple[float, dict[str, Any]]] = []

        def score(text: str, name: str = "") -> float:
            toks = _tokens(text)
            s = len(q & toks) / len(q)
            if ql and ql in text.lower():
                s += 1.0
            if name and ql == name.lower():
                s += 2.0
            return s

        if "feature" in kinds:
            for f in self.map.get("features", []):
                text = f"{f['page']} {f['feature']}"
                s = score(text)
                if s > 0:
                    routes = sorted(f["routes"])
                    hits.append((s + 0.3, {"type": "feature", "page": f["page"], "feature": f["feature"],
                                           "edition": f["edition"], "routes": routes, "best_route": best_route(routes),
                                           "how": route_how(f["routes"]), "tested": f.get("tested", False)}))
        if "method" in kinds:
            for (cls, name), m in self._methods.items():
                s = score(f"{cls} {name} {m.get('doc', '')[:160]}", name)
                if s > 0:
                    hits.append((s, {"type": "method", "method": f"{cls}.{name}", "signature": m["signature"],
                                     "risk": m["risk"], "studio_only": m["studio_only"], "added_in": m["added_in"],
                                     "how": f"call(handle=<{cls} handle>, method='{name}', args=[...])"}))
        if "fusion_tool" in kinds:
            for tid, t in self.fusion_tools.items():
                s = score(f"{tid} {t['name']} {t.get('category') or ''} {t.get('summary', '')[:120]}", t["name"])
                if s > 0:
                    hits.append((s * 0.9, {"type": "fusion_tool", "id": tid, "name": t["name"],
                                           "category": t.get("category"), "controls": len(t.get("controls", [])),
                                           "how": f"fusion_call(op='add_tool', tool_id='{tid}')"}))
        if "effect" in kinds:
            for media, items in self.effects.items():
                for e in items:
                    s = score(f"{e.get('name', '')} {e.get('id', '')} {e.get('category', '')}", e.get("name", ""))
                    if s > 0:
                        hits.append((s, {"type": "effect", "media": media, **e,
                                         "how": f"effects(action='add', category='{e.get('category')}', effect_id='{e.get('id')}')"}))
        if "doc" in kinds:
            for s in self._doc_by_id.values():
                sc = score(f"{s['title']} {s['title']} {s['text'][:600]}", s["title"])
                if sc > 0:
                    hits.append((sc * 0.8, {"type": "doc", "id": s["id"], "title": s["title"],
                                            "how": f"guide(topic='{s['id']}')"}))
        if "command" in kinds:
            for c in self.keyboard_catalog:
                s = score(f"{c.get('command', '')} {c.get('page', '')}")
                if s > 0:
                    hits.append((s * 0.5, {"type": "command", **c, "how": "command(action='run', ...) - needs ENABLE_UI"}))
        hits.sort(key=lambda h: -h[0])
        return [h[1] | {"score": round(h[0], 2)} for h in hits[:limit]]

    def stats(self) -> dict[str, Any]:
        base = dict(self.data.get("stats", {}))
        base["live"] = {"effects": {k: len(v) for k, v in self.effects.items()},
                        "fusion_registry": len(self.fusion_registry), "keyboard_commands": len(self.keyboard_catalog),
                        "undocumented_methods": sum(len(v) for v in self.live_methods.values())}
        base["capability_map"] = self.map.get("summary", {})
        return base


_ROUTE_PREFERENCE = ["A", "C", "D", "E", "F", "G", "H", "I", "B", "J", "K", "L"]
_ROUTE_TOOL = {
    "A": "call / batch (or a workflow tool)", "B": "call (needs RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED=1)",
    "C": "fusion_call", "D": "effects", "E": "grade(action='apply_drx') / import_assets(kind='drx')",
    "F": "import_assets(kind='lut'|'dctl') + grade(action='set_lut')", "G": "import_assets(kind='fusion_macro') / titles",
    "H": "import_assets(kind='timeline'|'subtitles')", "I": "not proxied: same public API as route A",
    "J": "command(action='run') - needs RESOLVE_STUDIO_MCP_ENABLE_UI=1", "K": "command(action='uia_*') - needs [ui] extra",
    "L": "not reachable",
}


def best_route(routes: list[str]) -> str:
    for r in _ROUTE_PREFERENCE:
        if r in routes:
            return r
    return "L"


def route_how(routes: dict[str, Any]) -> list[str]:
    return [f"{r}: {_ROUTE_TOOL.get(r, '')} ({', '.join(v.get('evidence', [])[:2])})" for r, v in sorted(routes.items())]
