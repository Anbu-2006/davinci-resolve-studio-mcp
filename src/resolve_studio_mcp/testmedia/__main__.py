"""python -m resolve_studio_mcp.testmedia [set] [folder] [--seed N] [--short]"""

from __future__ import annotations

import argparse
import json

from . import SETS, make


def main() -> None:
    p = argparse.ArgumentParser(description="Make generated test media (RSMCP_*) with its ground truth.")
    p.add_argument("set", nargs="?", default="walkthrough", choices=sorted(SETS))
    p.add_argument("folder", nargs="?", default=None)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--short", action="store_true", help="tiny versions (for tests)")
    a = p.parse_args()
    m = make(a.set, a.folder, a.seed, a.short)
    print(json.dumps({"folder": m["folder"], "files": [f["file"] for f in m["files"]], "skipped": m["skipped"]}, indent=1))


if __name__ == "__main__":
    main()
