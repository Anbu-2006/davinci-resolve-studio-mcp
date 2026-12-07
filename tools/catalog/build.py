"""Build the catalog.

python tools/catalog/build.py            # from the API file only
python tools/catalog/build.py --live     # also ask the running Resolve (project MCP_TEST, reads only)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import fusion  # noqa: E402
import live  # noqa: E402
import manual  # noqa: E402
import more  # noqa: E402
import report  # noqa: E402
import results  # noqa: E402
import stub  # noqa: E402
from base import ROOT, open_catalog, raw, stub_sha  # noqa: E402

from resolve_studio_mcp import indexer  # noqa: E402
from resolve_studio_mcp.config import Config  # noqa: E402
from resolve_studio_mcp.connection import Connection  # noqa: E402
from resolve_studio_mcp.index import CapabilityIndex  # noqa: E402

PROJECT = os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST")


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


def native_words() -> dict[str, str]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import inventory

    return inventory.NATIVE_IN_OUR_WORDS


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--live", action="store_true", help="also ask the running Resolve")
    args = ap.parse_args()
    index = CapabilityIndex.load(Path(tempfile.mkdtemp()))
    if not index.available:
        print("Resolve's API file was not found, so there is nothing to build from.")
        return 2
    data, reg, keys, acts = None, {}, "", []
    if args.live:
        try:
            import pypdf  # noqa: F401 - the manual and the New Features Guide are read with it
        except ImportError:
            # without it the headings came back empty and 4446 manual entries were dropped (2026-12-05)
            raise SystemExit("pypdf is missing, so the manual cannot be read: pip install -e .[catalog]. Nothing was changed.") from None
        conn = Connection(Config.from_env())
        try:
            data = conn.call(lambda app: live.collect(app, PROJECT, lambda c, m: index.method(c, m) is not None), "catalog", 180)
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
        print("methods:", catalog.put("stub methods", stub.methods(index)))
        print("option keys:", catalog.put("stub options", stub.option_keys(index)))
        if data:
            raw(version, "live", data)
            raw(version, "dir_diff", live.compare(data, index))
            print("live entries:", catalog.put("live", live.entries(data)))
            raw(version, "fusion_registry", reg)
            diff = fusion.compare(reg, index.fusion_tools)
            raw(version, "fusion_diff", diff)
            print("Fusion entries:", catalog.put("fusion", fusion.entries(reg, index.fusion_tools, version)))
            inputs = ROOT / ".inventory" / version / "fusion_inputs.json"
            if inputs.is_file():
                print(
                    "Fusion inputs read live:",
                    catalog.put("fusion inputs", fusion.live_inputs(json.loads(inputs.read_text(encoding="utf-8")), version)),
                )
            print("Fusion:", {k: v if isinstance(v, int) else len(v) for k, v in diff.items()})
            print("  only in Resolve:", diff["only_in_resolve"][:12])
            print("  only in the reference:", diff["only_in_reference"][:12])
            print("keyboard:", catalog.put("keyboard", more.keyboard(keys, version)))
            bundle = indexer.default_paths()["app"] / "Fusion" / "Templates" / "Templates.drfx"
            if bundle.is_file():
                print("templates:", catalog.put("templates", more.templates(more.template_names(bundle), version)))
            raw(version, "fusion_actions", acts)
            print("Fusion actions:", catalog.put("fusion actions", manual.actions(acts, version)))
            book = indexer.default_paths()["app"] / "Documents" / "DaVinci Resolve.pdf"
            rows = manual.headings(book) if book.is_file() else []
            print("manual headings:", len(rows), "entries:", catalog.put("manual", manual.features(rows, index, version)))
            guide = ROOT / ".inventory" / version / "docs" / "new_features_21.pdf"
            if guide.is_file():
                print("new features:", catalog.put("new features", manual.features(manual.headings(guide), index, version, "new21", 1)))
            seen = ROOT / ".inventory" / version / "menus.json"
            if seen.is_file():
                print("menu items:", catalog.put("menus", more.menus(json.loads(seen.read_text(encoding="utf-8")), keys, version)))
            print("native tools:", catalog.put("native", more.native(native_words(), version)))
            for cls, d in live.compare(data, index).items():
                print(f"  {cls}: only in file {d['only_in_file'][:6]}, only on object {d['only_on_object'][:8]}")
            print("  lists that did not answer:", [k for k, v in data["lists"].items() if not live.good(v)])
        heads = [e for e in catalog.all() if e["kind"] in ("feature", "ai_feature") and ":manual/" in e["id"]]
        if heads:
            print("headings with the exact name of a tool or effect:", manual.link(heads, catalog.all()))
            catalog.put("manual", heads)
        everything = catalog.all()
        found = {
            **results.from_log(Config.from_env().data_dir / "logs" / "audit.jsonl"),
            **results.from_sweep(ROOT / ".inventory" / version / "sweep.jsonl"),
        }
        print("live results:", results.apply(everything, found, version))
        catalog.change(everything)
        wrong = report.problems(everything)
        print("problems:", len(wrong), wrong[:6])
        if data:
            (ROOT / "docs" / "COVERAGE.md").write_text(report.markdown(everything, catalog.facts()), encoding="utf-8", newline="\n")
        print("counts:", catalog.counts(), "all:", len(everything))
        print("file:", catalog.path.name)
    finally:
        catalog.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
