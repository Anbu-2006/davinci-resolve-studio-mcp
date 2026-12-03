"""C4, human-assisted: what does a setting do? Read all settings, let a person change one thing in Resolve, read again, and keep the difference.

    python tools/catalog/discover.py before
    (change ONE setting in Resolve)
    python tools/catalog/discover.py after "Timeline frame rate to 25"
    python tools/catalog/discover.py show
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from base import ROOT  # noqa: E402


def read(app: Any) -> dict[str, Any]:
    p = app.GetProjectManager().GetCurrentProject()
    tl = p.GetCurrentTimeline()
    items = (tl.GetItemListInTrack("video", 1) or []) if tl else []
    out = {"version": app.GetVersionString(), "project": dict(p.GetSettings() or {})}
    if tl:
        out["timeline"] = dict(tl.GetSettings() or {})
    if items:
        out["clip"] = dict(items[0].GetProperties() or {})
    return out


def difference(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for part in ("project", "timeline", "clip"):
        a, b = before.get(part, {}), after.get(part, {})
        out += [{"where": part, "key": k, "before": a.get(k), "after": b.get(k)} for k in sorted({*a, *b}) if a.get(k) != b.get(k)]
    return out


def main() -> int:
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.connection import Connection

    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in ("before", "after", "show"):
        print(__doc__)
        return 2
    folder = ROOT / ".inventory"
    known, snap = folder / "discovered.json", folder / "discover_before.json"
    rows = json.loads(known.read_text(encoding="utf-8")) if known.is_file() else []
    if step == "show":
        print(json.dumps(rows, indent=1))
        return 0
    conn = Connection(Config.from_env())
    try:
        now = conn.call(read, "settings", 60)
    finally:
        conn.shutdown()
    if step == "before":
        snap.write_text(json.dumps(now, default=str), encoding="utf-8")
        print("Read. Now change ONE setting in Resolve, then run: after \"what you changed\"")
        return 0
    if not snap.is_file():
        print("Run 'before' first.")
        return 2
    diff = difference(json.loads(snap.read_text(encoding="utf-8")), json.loads(json.dumps(now, default=str)))
    rows.append({"what": " ".join(sys.argv[2:]), "version": now["version"], "changes": diff})
    known.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(json.dumps(diff, indent=1) if diff else "No setting that scripts can read has changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
