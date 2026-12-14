"""Test media factory (build step 1.0): seeded media made with ffmpeg recipes, with the ground truth written next to it.

The builder and chat Claude's course test the server ONLY on this (R33: the user's footage is never used). Every file is named
RSMCP_*, and manifest.json lists each file with its sha256 and what is known about it: cut points, words, BPM, loudness, licence.

    from resolve_studio_mcp import testmedia
    manifest = testmedia.make("walkthrough", out_dir)          # or python -m resolve_studio_mcp.testmedia walkthrough <folder>
"""

from __future__ import annotations

import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

from . import recipes

# Which recipes make a set. "walkthrough" is what the evals, find_moments and the course need most.
SETS: dict[str, list[str]] = {
    "bars": ["bars"],
    "injection": ["injection"],
    "walkthrough": ["walkthrough", "vertical_hlg", "speech", "music_bed", "song", "captions", "bad_timeline"],
    "long": ["walkthrough", "long_set", "speech", "music_bed"],
    "all": ["bars", "walkthrough", "vertical_hlg", "speech", "music_bed", "song", "captions", "bad_timeline"],
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def make(set_name: str = "walkthrough", out_dir: Path | str | None = None, seed: int = 1, short: bool = False) -> dict[str, Any]:
    """Make every file of a set (short=True: tiny versions for tests). Returns the manifest, also written as manifest.json."""
    if set_name not in SETS:
        raise ValueError(f"Unknown set {set_name!r}; sets: {', '.join(SETS)}")
    out = Path(out_dir or Path.home() / "Documents" / "resolve-studio-mcp" / "work" / "testmedia" / set_name)  # = work:testmedia/<set>
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    files: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    made: dict[str, Any] = {}
    for name in SETS[set_name]:
        try:
            rows = getattr(recipes, name)(out, rng=rng, short=short, made=made)
        except recipes.Skip as why:
            skipped.append({"recipe": name, "why": str(why)})
            continue
        for row in rows:
            p = out / row["file"]
            if p.is_file():
                row["sha256"] = sha256(p)
                row["bytes"] = p.stat().st_size
            files.append(row)
            made[row["kind"]] = row
    manifest = {
        "set": set_name,
        "seed": seed,
        "short": short,
        "made": time.strftime("%Y-%m-%d %H:%M:%S"),
        "folder": str(out),
        "files": files,
        "skipped": skipped,
        "note": "Generated test media (resolve-studio-mcp). Not the user's footage; safe to delete.",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    return manifest
