"""Build the catalog of this computer's Resolve: keys, menus, effects, Fusion tools, manual headings, each with its route.

python -m resolve_studio_mcp.catalogkit.build            # from the API file only
python -m resolve_studio_mcp.catalogkit.build --live     # also ask the running Resolve (reads only, in an allowed project)

The tool build_catalog runs the second line as a background job. tools/catalog/build.py is the same, for the source checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .. import indexer
from ..config import Config
from ..connection import Connection
from ..errors import ResolveError
from ..index import CapabilityIndex
from . import base, fusion, live, manual, more, report, results, stub
from .base import open_catalog, raw, stub_sha
from .native import NATIVE_IN_OUR_WORDS

PROJECT = os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST")
ROOT = base.ROOT  # the source checkout, or None in an installed server


def factory_keys(app: Any) -> str:
    """The built-in shortcut list as text. The preset in use stays the same."""
    before = app.GetCurrentKeyboardPreset()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "factory.txt"
        app.ExportKeyboardPreset("DaVinci Resolve", str(path))
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    if app.GetCurrentKeyboardPreset() != before:
        raise SystemExit("The keyboard preset changed, which must never happen.")
    return text


def inventory(version: str, name: str) -> tuple[Path | None, str]:
    """A raw list of this build, or else of the newest older build of the same major version (21.2.1.7 -> 21.2.0.6), with the build
    it was really made on: a menu walk or a live sweep of 21.2.0.6 never reads as made on 21.2.1.7."""
    folder = base.inventory_dir(ROOT)
    exact = folder / version / name
    if exact.is_file():
        return exact, version

    def key(v: str) -> tuple[int, ...]:
        return tuple(int(x) for x in v.split(".") if x.isdigit())

    older = [
        d.name
        for d in folder.iterdir()
        if d.is_dir() and d.name.split(".")[0] == version.split(".")[0] and key(d.name) < key(version) and (d / name).is_file()
    ] if folder.is_dir() else []  # fmt: skip
    best = max(older, key=key, default="")
    return (folder / best / name, best) if best else (None, "")


def sweep_results(version: str) -> dict[str, dict[str, str]]:
    path, build = inventory(version, "sweep.jsonl")
    return results.from_sweep(path, "" if build == version else build) if path else {}


def has_pypdf() -> bool:
    try:
        import pypdf  # noqa: F401 - the manual and the New Features Guide are read with it
    except ImportError:
        return False
    return True


def build(use_live: bool, project: str = PROJECT, say: Any = print) -> dict[str, Any]:
    """Build or refresh the catalog; returns what was done. Each source replaces only its own entries, so a source that cannot be read
    now (no pypdf, no menu walk) keeps what an earlier build found."""
    index = CapabilityIndex.load(Path(tempfile.mkdtemp()))
    if not index.available:
        return {"built": False, "why": "Resolve's API file was not found, so there is nothing to build from."}
    data, reg, keys, acts = None, {}, "", []
    skipped: list[str] = []
    if use_live:
        conn = Connection(Config.from_env())
        try:
            data = conn.call(lambda app: live.collect(app, project, lambda c, m: index.method(c, m) is not None), "catalog", 180)
            reg = conn.call(fusion.registry, "Fusion registry", 180)
            keys = conn.call(factory_keys, "keyboard export", 60)
            acts = conn.call(manual.action_list, "Fusion actions", 120)
        finally:
            conn.shutdown()
    version = data["version"] if data else index.data["source"]["scripting_changelog_latest"] or "unknown"
    catalog = open_catalog(version)
    try:
        catalog.fact("version", version)
        catalog.fact("pyi_sha256", stub_sha())
        say("methods:", catalog.put("stub methods", stub.methods(index)))
        say("option keys:", catalog.put("stub options", stub.option_keys(index)))
        if data:
            raw(version, "live", data)
            raw(version, "dir_diff", live.compare(data, index))
            say("live entries:", catalog.put("live", live.entries(data)))
            raw(version, "fusion_registry", reg)
            diff = fusion.compare(reg, index.fusion_tools)
            raw(version, "fusion_diff", diff)
            say("Fusion entries:", catalog.put("fusion", fusion.entries(reg, index.fusion_tools, version)))
            inputs, inputs_build = inventory(version, "fusion_inputs.json")
            if inputs:
                found = fusion.live_inputs(json.loads(inputs.read_text(encoding="utf-8")), inputs_build)
                say(f"Fusion inputs read live on {inputs_build}:", catalog.put("fusion inputs", found))
            say("Fusion:", {k: v if isinstance(v, int) else len(v) for k, v in diff.items()})
            say("keyboard:", catalog.put("keyboard", more.keyboard(keys, version)))
            bundle = indexer.default_paths()["app"] / "Fusion" / "Templates" / "Templates.drfx"
            if bundle.is_file():
                say("templates:", catalog.put("templates", more.templates(more.template_names(bundle), version)))
            raw(version, "fusion_actions", acts)
            say("Fusion actions:", catalog.put("fusion actions", manual.actions(acts, version)))
            book = indexer.default_paths()["app"] / "Documents" / "DaVinci Resolve.pdf"
            if not has_pypdf():
                # never put an empty list: that would drop the manual entries an earlier build found (4446 on 2026-12-05)
                skipped.append("manual and New Features Guide: the package pypdf is not installed (pip install resolve-studio-mcp[catalog])")
            elif book.is_file():
                rows = manual.headings(book)
                say("manual headings:", len(rows), "entries:", catalog.put("manual", manual.features(rows, index, version)))
                guide, _ = inventory(version, "docs/new_features_21.pdf")
                if guide:
                    say("new features:", catalog.put("new features", manual.features(manual.headings(guide), index, version, "new21", 1)))
            else:
                skipped.append("manual: Resolve's PDF manual is not in its Documents folder")
            seen, seen_build = inventory(version, "menus.json")
            if seen:
                menus = more.menus(json.loads(seen.read_text(encoding="utf-8")), keys, seen_build)
                say(f"menu items seen on {seen_build}:", catalog.put("menus", menus))
            else:
                skipped.append("menus: no menu walk on this computer yet (it needs Resolve in front, with the person's approval)")
            say("native tools:", catalog.put("native", more.native(NATIVE_IN_OUR_WORDS, version)))
            say("  lists that did not answer:", [k for k, v in data["lists"].items() if not live.good(v)])
        heads = [e for e in catalog.all() if e["kind"] in ("feature", "ai_feature") and (":manual/" in e["id"] or ":new21/" in e["id"])]
        if heads:
            say("headings with the exact name of a tool or effect:", manual.link(heads, catalog.all()))
            catalog.change(heads)  # each keeps its source (manual, new features)
        everything = catalog.all()
        found = {**results.from_log(Config.from_env().data_dir / "logs" / "audit.jsonl"), **sweep_results(version)}
        say("live results:", results.apply(everything, found, version))
        catalog.change(everything)
        wrong = report.problems(everything)
        say("problems:", len(wrong), wrong[:6])
        if data and ROOT is not None:
            (ROOT / "docs" / "COVERAGE.md").write_text(report.markdown(everything, catalog.facts()), encoding="utf-8", newline="\n")
        counts = catalog.counts()
        say("counts:", counts, "all:", len(everything))
        say("file:", catalog.path.name)
        return {
            "built": True,
            "resolve": version,
            "live": bool(data),
            "file": catalog.path.name,
            "entries": len(everything),
            "counts": counts,
            "problems": len(wrong),
            "skipped": skipped,
        }
    finally:
        catalog.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--live", action="store_true", help="also ask the running Resolve")
    ap.add_argument("--project", default=PROJECT, help="the open project, which the live part only reads (default MCP_TEST)")
    ap.add_argument("--out", default="", help="also write the summary as JSON to this file")
    args = ap.parse_args(argv)
    try:
        facts = build(args.live, args.project)
    except (SystemExit, ResolveError) as exc:  # the wrong project is open, Resolve does not answer: nothing was changed
        facts = {"built": False, "why": str(getattr(exc, "message", "") or exc)}
    if args.out:
        Path(args.out).write_text(json.dumps(facts, indent=1), encoding="utf-8")
    if not facts["built"]:
        print(facts["why"])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
