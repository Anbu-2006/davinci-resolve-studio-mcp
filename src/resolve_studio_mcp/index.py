"""Runtime view of the capability index (built locally by ``indexer.py`` from the user's own Resolve install)."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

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
        self.constants = {n for c in self.classes.values() for n in c.get("constants", [])}
        self.literals: dict[str, list[str]] = {}
        for name, expr in self.aliases.items():
            if expr and expr.startswith("Literal["):
                self.literals[name] = re.findall(r"'([^']*)'", expr)

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, cache_dir: Path) -> CapabilityIndex:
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
    def search(self, query: str, limit: int = 20, kinds: tuple[str, ...] = ("feature", "method", "fusion_tool", "doc")) -> list[dict[str, Any]]:
        q = _tokens(query)
        ql = query.lower().strip()
        if not q:
            return []
        hits: list[tuple[float, dict[str, Any]]] = []

        from .coverage import tools_by_method

        covered = tools_by_method()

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
                    hits.append(
                        (
                            s + 0.3,
                            {
                                "type": "feature",
                                "page": f["page"],
                                "feature": f["feature"],
                                "edition": f["edition"],
                                "routes": routes,
                                "best_route": best_route(routes),
                                "how": route_how(f["routes"]),
                                "tested": f.get("tested", False),
                            },
                        )
                    )
        if "method" in kinds:
            for (cls, name), m in self._methods.items():
                s = score(f"{cls} {name} {m.get('doc', '')[:160]}", name)
                if s > 0:
                    hits.append(
                        (
                            s,
                            {
                                "type": "method",
                                "method": f"{cls}.{name}",
                                "signature": m["signature"],
                                "risk": m["risk"],
                                "studio_only": m["studio_only"],
                                "added_in": m["added_in"],
                                "tools": list(covered.get(f"{cls}.{name}", ())[:4]) or ["call"],
                            },
                        )
                    )
        if "fusion_tool" in kinds:
            for tid, t in self.fusion_tools.items():
                s = score(f"{tid} {t['name']} {t.get('category') or ''} {t.get('summary', '')[:120]}", t["name"])
                if s > 0:
                    hits.append(
                        (
                            s * 0.9,
                            {
                                "type": "fusion_tool",
                                "id": tid,
                                "name": t["name"],
                                "category": t.get("category"),
                                "controls": len(t.get("controls", [])),
                                "tools": ["edit_fusion", "fusion_tools"],
                            },
                        )
                    )
        if "doc" in kinds:
            for s in self._doc_by_id.values():
                sc = score(f"{s['title']} {s['title']} {s['text'][:600]}", s["title"])
                if sc > 0:
                    hits.append((sc * 0.8, {"type": "doc", "id": s["id"], "title": s["title"], "how": f"guide(topic='{s['id']}')"}))
        hits.sort(key=lambda h: -h[0])
        return [h[1] | {"score": round(h[0], 2)} for h in hits[:limit]]

    def stats(self) -> dict[str, Any]:
        base = dict(self.data.get("stats", {}))
        base["capability_map"] = self.map.get("summary", {})
        return base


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
