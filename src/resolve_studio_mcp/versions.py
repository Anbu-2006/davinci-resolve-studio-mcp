"""Timeline snapshots: what a timeline looks like, what changed, and a .drt copy to go back to."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import Config
from .handles import track_items, uid

KEEP = 60  # snapshots per timeline


def fingerprint(tl: Any) -> dict[str, Any]:
    """Small, cheap description; if it differs, the timeline changed since the dry run."""
    items = [(tt, i, uid(it), it.GetStart(), it.GetEnd()) for tt, i, it in track_items(tl)]
    return {"uid": uid(tl), "name": tl.GetName(), "end": tl.GetEndFrame(), "items": items, "markers": sorted(str(k) for k in tl.GetMarkers() or {})}


def structure(tl: Any) -> dict[str, Any]:
    """Readable state, with frames counted from the start of the timeline."""
    start = int(tl.GetStartFrame())
    return {
        "name": tl.GetName(),
        "uid": uid(tl),
        "start_frame": start,
        "length": int(tl.GetEndFrame()) - start,
        "items": [
            {
                "uid": uid(it),
                "name": it.GetName(),
                "track": f"{tt}{i}",
                "start": round(it.GetStart() - start, 3),
                "end": round(it.GetEnd() - start, 3),
            }
            for tt, i, it in track_items(tl)
        ],
        "tracks": {tt: int(tl.GetTrackCount(tt) or 0) for tt in ("video", "audio", "subtitle")},
        "markers": {str(k): v for k, v in (tl.GetMarkers() or {}).items()},
    }


def diff(a: dict[str, Any], b: dict[str, Any], limit: int = 60) -> list[str]:
    """What changed from a to b, in short sentences."""
    out: list[str] = []
    if a["name"] != b["name"]:
        out.append(f"renamed '{a['name']}' to '{b['name']}'")
    old, new = {i["uid"]: i for i in a["items"]}, {i["uid"]: i for i in b["items"]}
    out += [f"added '{i['name']}' on {i['track']} at {i['start']}-{i['end']}" for u, i in new.items() if u not in old]
    out += [f"removed '{i['name']}' from {i['track']} at {i['start']}-{i['end']}" for u, i in old.items() if u not in new]
    for u, i in new.items():
        was = old.get(u)
        if was and (was["track"], was["start"], was["end"]) != (i["track"], i["start"], i["end"]):
            out.append(f"moved or trimmed '{i['name']}': {was['track']} {was['start']}-{was['end']} to {i['track']} {i['start']}-{i['end']}")
        if was and was["name"] != i["name"]:
            out.append(f"renamed clip '{was['name']}' to '{i['name']}'")
    for tt, n in b["tracks"].items():
        if n != a["tracks"].get(tt):
            out.append(f"{tt} tracks: {a['tracks'].get(tt)} to {n}")
    plus, minus = set(b["markers"]) - set(a["markers"]), set(a["markers"]) - set(b["markers"])
    if plus:
        out.append(f"{len(plus)} marker(s) added")
    if minus:
        out.append(f"{len(minus)} marker(s) removed")
    if a["length"] != b["length"]:
        out.append(f"length: {a['length']} to {b['length']} frames")
    return out if len(out) <= limit else [*out[:limit], f"and {len(out) - limit} more changes"]


class Store:
    def __init__(self, config: Config) -> None:
        self.root = config.data_dir / "snapshots"
        self.last: dict[str, str] = {}  # timeline -> text of the last snapshot's state

    def folder(self, timeline_uid: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in timeline_uid)
        path = self.root / safe
        path.mkdir(parents=True, exist_ok=True)
        return path

    def take(self, tl: Any, reason: str, export_type: Any = None, none_type: Any = None, force: bool = False) -> tuple[str, str | None]:
        """(snapshot id, warning). Skipped if nothing changed since the last one, unless it is forced (changes inside Fusion are not in the layout)."""
        state = structure(tl)
        text = json.dumps(state, ensure_ascii=False, sort_keys=True)
        key = state["uid"] or state["name"]
        folder = self.folder(key)
        if not force and self.last.get(key, "|").split("|", 1)[1] == text:
            return self.last[key].split("|", 1)[0], None
        stamp = time.strftime("%Y%m%d-%H%M%S")
        snap, n = stamp, 1
        while (folder / f"{snap}.json").exists():
            n += 1
            snap = f"{stamp}-{n}"
        warning = None
        drt = folder / f"{snap}.drt"
        if export_type is not None:
            try:
                ok = tl.Export(str(drt), export_type, none_type)
                if not ok or not drt.is_file():
                    warning = "Resolve wrote no .drt copy of the timeline; only its layout was recorded."
            except Exception as exc:  # noqa: BLE001
                warning = f"No .drt copy of the timeline: {exc}"
        (folder / f"{snap}.json").write_text(json.dumps({"reason": reason, "state": state}, ensure_ascii=False, indent=1), encoding="utf-8")
        self.last[key] = f"{snap}|{text}"
        for old in sorted(folder.glob("*.json"))[:-KEEP]:
            old.unlink(missing_ok=True)
            old.with_suffix(".drt").unlink(missing_ok=True)
        return snap, warning

    def list(self, timeline_uid: str) -> list[dict[str, Any]]:
        out = []
        for f in sorted(self.folder(timeline_uid).glob("*.json"), reverse=True):
            data = json.loads(f.read_text(encoding="utf-8"))
            out.append(
                {"snapshot": f.stem, "reason": data["reason"], "items": len(data["state"]["items"]), "can_restore": f.with_suffix(".drt").is_file()}
            )
        return out

    def load(self, timeline_uid: str, snap: str) -> tuple[dict[str, Any], Path] | None:
        safe = "".join(c for c in snap if c.isalnum() or c == "-")
        f = self.folder(timeline_uid) / f"{safe}.json"
        return (json.loads(f.read_text(encoding="utf-8"))["state"], f.with_suffix(".drt")) if f.is_file() else None
