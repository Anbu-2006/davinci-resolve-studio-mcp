"""Which tool covers which Resolve API method. Writes docs/API_COVERAGE.md; every number is counted here, never by hand.

python -m resolve_studio_mcp.coverage docs/API_COVERAGE.md
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import engine, registry
from .index import CapabilityIndex
from .indexer import classify_risk, default_paths, parse_readme_deprecated

WHY_NOT = {
    **{
        f"Resolve.{m}": "a short cut; the tools use the same method of the project"
        for m in ("GetCurrentProject", "GetCurrentTimeline", "GetMediaPool", "GetGallery")
    },
    "Resolve.Quit": "left out on purpose: the AI must not close Resolve",
    "Resolve.DisableBackgroundTasksForCurrentResolveSession": "left out on purpose: cannot be undone without a restart",
}


@lru_cache(maxsize=1)
def tools_by_method() -> dict[str, tuple[str, ...]]:
    out: dict[str, set[str]] = {}
    for spec in registry.load_all().values():
        for m in spec.methods:
            out.setdefault(m, set()).add(spec.name)
    return {m: tuple(sorted(t)) for m, t in out.items()}


@lru_cache(maxsize=1)
def engine_methods() -> frozenset[str]:
    """Called by the engine itself, for every tool."""
    found: set[str] = set()
    for name in (
        "pm",
        "project",
        "pool",
        "gallery",
        "storage",
        "timeline",
        "items",
        "item",
        "clips",
        "folder",
        "all_folders",
        "album",
        "make_backup",
    ):
        member = getattr(engine.Ctx, name)
        found |= registry.api_methods(member.fget if isinstance(member, property) else member)
    return frozenset(found | {"ProjectManager.SaveProject", "ProjectManager.ExportProject", "Project.GetName"})


def rows(index: CapabilityIndex) -> list[dict[str, Any]]:
    covered, out = tools_by_method(), []
    for cls, info in index.classes.items():
        for m in info.get("methods", []):
            name = f"{cls}.{m['name']}"
            tools = covered.get(name, ())
            if not tools and name in engine_methods():
                tools = ("(used by every tool)",)
            elif not tools and m["name"] in ("GetName", "GetUniqueId"):
                tools = ("(names and handles in every answer)",)
            out.append(
                {
                    "class": cls,
                    "method": m["name"],
                    "tools": tools,
                    "risk": classify_risk(m["name"]),
                    "added": m.get("added_in", ""),
                    "status": "covered" if tools else "not covered",
                    "note": WHY_NOT.get(name, "" if tools else "reachable with api_call"),
                }
            )
    return out


def removed_methods(index: CapabilityIndex) -> list[str]:
    """Methods Resolve's README lists as old that are no longer in the API file."""
    readme = default_paths()["scripting"] / "README.md"
    if not readme.is_file():
        return []
    present = {m["name"] for i in index.classes.values() for m in i.get("methods", [])}
    return sorted(parse_readme_deprecated(readme.read_text(encoding="utf-8", errors="replace")) - present)


def summary(index: CapabilityIndex) -> dict[str, int]:
    data = rows(index)
    return {
        "methods": len(data),
        "covered": sum(r["status"] == "covered" for r in data),
        "not covered": sum(r["status"] != "covered" for r in data),
        "not supported": len(removed_methods(index)),
        "tools": len(registry.load_all()),
    }


def short(tools: tuple[str, ...]) -> str:
    return ", ".join(tools[:3]) + (f" and {len(tools) - 3} more" if len(tools) > 3 else "")


def markdown(index: CapabilityIndex, version: str = "21.2") -> str:
    data, s = rows(index), summary(index)
    lines = [
        "# API coverage",
        "",
        f"Every method of the DaVinci Resolve Studio {version} scripting API, and the tool that uses it.",
        "Made by `python -m resolve_studio_mcp.coverage`; do not edit by hand. 'Covered' means a tool can call it. It does not mean it was tested on a live Resolve.",
        "",
        "| | Count |",
        "|---|---|",
        f"| Methods in the API file | {s['methods']} |",
        f"| Covered by a tool | {s['covered']} |",
        f"| Not covered | {s['not covered']} |",
        f"| Not supported (old methods no longer in the API file) | {s['not supported']} |",
        f"| Tools | {s['tools']} |",
        "",
    ]
    for cls in dict.fromkeys(r["class"] for r in data):
        group = [r for r in data if r["class"] == cls]
        lines += [
            f"## {cls} ({sum(r['status'] == 'covered' for r in group)} of {len(group)})",
            "",
            "| Method | Status | Tool | Kind | Since |",
            "|---|---|---|---|---|",
        ]
        lines += [f"| {r['method']} | {r['status']} | {short(r['tools']) or r['note']} | {r['risk']} | {r['added']} |" for r in group] + [""]
    gone = removed_methods(index)
    if gone:
        lines += [
            "## Not supported in this version",
            "",
            "Old methods that Resolve's README lists as replaced and that are not in the API file any more:",
            "",
            ", ".join(gone),
            "",
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from .config import Config

    index = CapabilityIndex.load(Config.from_env().data_dir / "index")
    args = argv if argv is not None else sys.argv[1:]
    if not index.available:
        print("Resolve's API file was not found.", file=sys.stderr)
        return 1
    if args:
        Path(args[0]).write_text(markdown(index), encoding="utf-8", newline="\n")
    print(summary(index))
    for r in rows(index):
        if r["status"] != "covered":
            print("not covered:", r["class"] + "." + r["method"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
