"""The eval briefs (v0.5.0 1.1): valid, unique, 12-16 of them with 4 held out, and every named file is one the test media factory makes."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

yaml = pytest.importorskip("yaml")

EVALS = Path(__file__).parent.parent / "evals"
BRIEFS = sorted((EVALS / "briefs").glob("*.yaml"))


def test_there_are_12_to_16_briefs_and_4_are_held_out() -> None:
    briefs = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in BRIEFS]
    assert 12 <= len(briefs) <= 16
    assert sum(b["held_out"] for b in briefs) == 4
    assert len({b["id"] for b in briefs}) == len(briefs)


@pytest.mark.parametrize("path", BRIEFS, ids=[p.stem for p in BRIEFS])
def test_a_brief_is_valid(path: Path) -> None:
    from resolve_studio_mcp.testmedia import recipes

    schema = json.loads((EVALS / "brief.schema.json").read_text(encoding="utf-8"))
    b = yaml.safe_load(path.read_text(encoding="utf-8"))
    jsonschema.validate(b, schema)
    assert path.stem == b["id"]
    source = Path(recipes.__file__).read_text(encoding="utf-8")
    for f in b["media"].get("files", []):
        assert f in source, f"{f} is not made by the test media factory"  # R33: generated media only
    if "song_rule" in b["gates"]:
        assert len(b.get("deliverables", [])) >= 2  # with and without the song
    lo, hi = b["pacing"]["cuts_per_10s"]
    assert lo <= hi
