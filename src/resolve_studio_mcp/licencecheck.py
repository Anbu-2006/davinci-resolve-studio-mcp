"""The licence avoid-list (v0.5.0 Phase 5.2, R27): models and libraries this server must never import or install.

They are non-commercial or copyleft for a server that people use in their paid work. A CI test runs `scan` over the server's
source and the package catalog and fails on any hit; `python -m resolve_studio_mcp.licencecheck [paths]` does the same by hand.
"""

from __future__ import annotations

import ast
import json
import sys
from importlib import resources
from pathlib import Path
from typing import Any

# import name -> why it is avoided
AVOID: dict[str, str] = {
    "ultralytics": "Ultralytics YOLO: AGPL-3.0",
    "insightface": "InsightFace pretrained models: non-commercial",
    "dover": "DOVER video quality: non-commercial",
    "q_align": "Q-Align: non-commercial",
    "madmom": "madmom models: CC BY-NC-SA",
    "essentia": "Essentia: AGPL-3.0",
}
# names inside an otherwise allowed package (RF-DETR: only N/S/M/L are Apache-2.0)
AVOID_NAMES: dict[str, str] = {
    "RFDETRXLarge": "RF-DETR XL: PML licence",
    "RFDETR2XLarge": "RF-DETR 2XL: PML licence",
    "rf-detr-xlarge": "RF-DETR XL: PML licence",
    "rf-detr-2xlarge": "RF-DETR 2XL: PML licence",
}
BAD_CLASSES = ("non_commercial", "blocked", "unknown")


def scan_source(text: str, where: str = "<text>") -> list[dict[str, str]]:
    """Imports of an avoided module, and avoided model names, in one Python file."""
    hits: list[dict[str, str]] = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return hits
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
            hits += [{"where": f"{where}:{node.lineno}", "what": a.name, "why": AVOID_NAMES[a.name]} for a in node.names if a.name in AVOID_NAMES]
        elif isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("import_module", "__import__", "need"):
            names = [a.value for a in node.args[:1] if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        for n in names:
            top = n.split(".")[0].lower()
            if top in AVOID:
                hits.append({"where": f"{where}:{getattr(node, 'lineno', 0)}", "what": n, "why": AVOID[top]})
        if isinstance(node, (ast.Name, ast.Attribute, ast.Constant)):
            word = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else node.value
            if isinstance(word, str) and word in AVOID_NAMES:
                hits.append({"where": f"{where}:{getattr(node, 'lineno', 0)}", "what": word, "why": AVOID_NAMES[word]})
    return hits


def scan_paths(paths: list[Path]) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for root in paths:
        files = [root] if root.is_file() else sorted(root.rglob("*.py"))
        for f in files:
            if f.resolve() == Path(__file__).resolve():
                continue  # the list itself
            hits += scan_source(f.read_text(encoding="utf-8", errors="replace"), str(f))
    return hits


def scan_catalog(catalog: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Every catalog package must have a licence class that allows commercial use, and must not be on the avoid-list."""
    if catalog is None:
        catalog = json.loads(resources.files("resolve_studio_mcp").joinpath("data/catalog/packages.json").read_text(encoding="utf-8"))
    hits = []
    for pid, e in catalog.get("packages", {}).items():
        cls = (e.get("licence") or {}).get("class", "unknown")
        text = json.dumps(e).lower()
        if cls in BAD_CLASSES:
            hits.append({"where": f"catalog:{pid}", "what": cls, "why": "the licence class does not allow this server's use"})
        hits += [{"where": f"catalog:{pid}", "what": name, "why": why} for name, why in AVOID.items() if f'"{name}' in text or f"/{name}" in text]
    return hits


def main(argv: list[str]) -> int:
    from . import __file__ as pkg

    paths = [Path(a) for a in argv] or [Path(pkg).parent]
    hits = scan_paths(paths) + scan_catalog()
    for h in hits:
        print(f"{h['where']}: {h['what']} ({h['why']})")
    print(f"licence check: {'red' if hits else 'green'} ({len(hits)} problem(s))")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
