"""Build the catalog.

    python tools/catalog/build.py            # from the API file only
    python tools/catalog/build.py --live     # also ask the running Resolve (project MCP_TEST, reads only)
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import live  # noqa: E402
import stub  # noqa: E402
from base import open_catalog, raw  # noqa: E402

from resolve_studio_mcp.config import Config  # noqa: E402
from resolve_studio_mcp.connection import Connection  # noqa: E402
from resolve_studio_mcp.index import CapabilityIndex  # noqa: E402

PROJECT = os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST")


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--live", action="store_true", help="also ask the running Resolve")
    args = ap.parse_args()
    index = CapabilityIndex.load(Path(tempfile.mkdtemp()))
    if not index.available:
        print("Resolve's API file was not found, so there is nothing to build from.")
        return 2
    data = None
    if args.live:
        conn = Connection(Config.from_env())
        try:
            data = conn.call(lambda app: live.collect(app, PROJECT, lambda c, m: index.method(c, m) is not None), "catalog", 180)
        finally:
            conn.shutdown()
    version = data["version"] if data else index.data["source"]["scripting_changelog_latest"] or "unknown"
    catalog = open_catalog(version)
    try:
        catalog.fact("version", version)
        catalog.fact("pyi_sha256", index.data["source"]["pyi_sha256"])
        print("methods:", catalog.put("stub methods", stub.methods(index)))
        print("option keys:", catalog.put("stub options", stub.option_keys(index)))
        if data:
            raw(version, "live", data)
            raw(version, "dir_diff", live.compare(data, index))
            print("live entries:", catalog.put("live", live.entries(data)))
            for cls, d in live.compare(data, index).items():
                print(f"  {cls}: only in file {d['only_in_file'][:6]}, only on object {d['only_on_object'][:8]}")
            print("  lists that did not answer:", [k for k, v in data["lists"].items() if not live.good(v)])
        print("counts:", catalog.counts())
        print("file:", catalog.path.name)
    finally:
        catalog.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
