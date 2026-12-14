"""Which newer Resolve API methods this server may use with the Resolve that is connected (pro upgrade M1).

The truth is Resolve's own API file on this PC (R1), read into the capability index, plus the version of the running Resolve: a
method that the file lists as added in a newer version than the running one counts as missing. Nothing is probed with hasattr (R2):
the scripting bridge answers yes to every name. When a method is missing the tools use the fallback named here.
"""

from __future__ import annotations

import re
from typing import Any

# method -> what the server does when it is not there
WATCHED: dict[str, str] = {
    "Timeline.ExportFrame": "Project.ExportCurrentFrameAsStill at the playhead (moves the playhead, then puts it back)",
    "TimelineItem.ExportFrame": "the timeline frame under the clip",
    "Timeline.ExportThumbnails": "one ExportFrame per frame, stitched into a grid",
    "Project.GetTimelineFromUniqueId": "walk every timeline of the project",
    "Timeline.GetItemsByUniqueIds": "walk every clip of the timeline",
    "TimelineItem.SetStart": "no direct trim of the start: edit plans rebuild the clip",
    "TimelineItem.SetEnd": "no direct trim of the end: edit plans rebuild the clip",
    "TimelineItem.GetCDL": "read back with GetNodeLabel/GetLUT only (no CDL numbers)",
    "Graph.GetNodeEnabled": "the node is assumed on (unverifiable)",
    "TimelineItem.AddEffect": "Open FX by Fusion or the effects library by hand",
    "Graph.ApplyGradeFromDRX": "TimelineItem.SetLUT or a hand-off",
    "Project.ExportCurrentFrameAsStill": "no picture: say unverifiable",
}


def version_key(version: str | None) -> tuple[int, ...]:
    """'21.2.1.7' -> (21, 2, 1, 7); '<=20.x' and unknown -> (0,) (old enough for everything)."""
    if not version or str(version).startswith("<="):
        return (0,)
    return tuple(int(x) for x in re.findall(r"\d+", str(version))[:4]) or (0,)


def available(index: Any, version: str | None, qualified: str) -> bool:
    """True when the API file lists Class.Method and the running Resolve is at least the version that added it."""
    cls, method = qualified.split(".", 1)
    h = index.method(cls, method) if index is not None else None
    if h is None:
        return False
    added = str(h.get("added_in") or "")
    return not version or version_key(version) >= version_key(added)


def flags(index: Any, version: str | None) -> dict[str, dict[str, Any]]:
    """Every watched method: available, whether the API file lists it, the version that added it, and the fallback when missing."""
    out: dict[str, dict[str, Any]] = {}
    for q, fallback in WATCHED.items():
        cls, method = q.split(".", 1)
        h = index.method(cls, method) if index is not None else None
        ok = available(index, version, q)
        row: dict[str, Any] = {"available": ok, "in_api_file": h is not None, "added_in": h.get("added_in") if h else None}
        if not ok:
            row["fallback"] = fallback
        out[q] = row
    return out


def summary(index: Any, version: str | None) -> dict[str, Any]:
    """Compact form for status and capabilities: {method: 'yes' | 'no: <fallback>'} plus the version it was checked against."""
    rows = flags(index, version)
    return {
        "resolve_version": version or "not connected (checked against the API file only)",
        "methods": {q: "yes" if r["available"] else f"no: {r['fallback']}" for q, r in rows.items()},
    }
