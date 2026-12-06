"""Own program for long measurements: python -m resolve_studio_mcp.qa_run spec.json. Prints one JSON line."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import qa
from .errors import ResolveError
from .mediacheck import measure


def levels(spec: dict[str, Any]) -> dict[str, Any]:
    path = Path(spec["path"])
    m = measure(path, -50.0, 0.7, 0.1) if spec["has_audio"] or spec["has_video"] else {}
    facts = qa.picture_facts(path, qa.LIMITS, False) if spec["has_video"] else {"scenes": [], "black": [], "freeze": []}
    return {
        **{k: m.get(k) for k in ("seconds", "lufs", "true_peak", "silence")},
        "scenes": facts["scenes"],
        "black": facts["black"],
        "freeze": [[a, min(b, 1e9)] for a, b in facts["freeze"]],
    }


def main() -> int:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        if spec["do"] == "levels":
            out = levels(spec)
        else:
            keys = ("deliverable", "proxy", "transcripts", "heard", "heard_why", "boxes", "scenes")
            out = {"checks": qa.all_checks(Path(spec["path"]), spec["plan"], spec["brief"], **{k: spec[k] for k in keys})}
    except ResolveError as exc:
        print(exc.message, file=sys.stderr)
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
