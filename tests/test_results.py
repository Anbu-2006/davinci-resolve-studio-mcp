"""Live results: nothing is called verified without a record, and the README says what the reports say."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/catalog"))

import readme  # noqa: E402
import report  # noqa: E402
import results  # noqa: E402


def entry(entry_id: str, **status: Any) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kind": entry_id.split(":")[0],
        "label": "x",
        "routes": [],
        "no_route_reason": "r",
        "workaround": "w",
        "provenance": {"source": "s"},
        "status": status,
    }


def test_results_come_from_records_only(tmp_path: Path) -> None:
    f = tmp_path / "sweep.jsonl"
    rows = [("effect:a", "started"), ("effect:a", "verified"), ("effect:b", "started"), ("effect:c", "failed"), ("effect:d", "skipped")]
    f.write_text("".join(json.dumps({"id": i, "result": r, "note": "n", "on": "2026-12-03"}) + "\n" for i, r in rows), encoding="utf-8")
    found = results.from_sweep(f)
    entries = [entry(f"effect:{x}", live_result="verified", tested_on="2020-01-01") for x in "abcde"]
    assert results.apply(entries, found, "21.2") == 4
    assert [e["status"]["live_result"] for e in entries] == [
        "verified",
        "failed",
        "failed",
        "skipped",
        "untested",
    ]  # started and never finished = failed
    assert "tested_on" not in entries[4]["status"]  # an old claim without a record is gone
    assert not [p for p in report.problems(entries) if "without a record" in p]
    assert [p for p in report.problems([entry("effect:x", live_result="verified")]) if "without a record" in p]


def test_the_log_only_counts_calls_that_worked_in_the_test_project(tmp_path: Path) -> None:
    f = tmp_path / "audit.jsonl"
    rows = [
        {"ts": "2026-12-03T10:00:00", "call": "Timeline.AddMarker", "ok": True, "project": "MCP_TEST"},
        {"ts": "2026-12-03T10:00:00", "call": "Timeline.Bad", "ok": False, "project": "MCP_TEST"},
        {"ts": "2026-12-03T10:00:00", "call": "Timeline.Other", "ok": True, "project": "Client film"},
        {"ts": "2026-12-03T10:00:00", "event": "backup"},
    ]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows) + "broken\n", encoding="utf-8")
    found = results.from_log(f)
    assert list(found) == ["api_method:Timeline.AddMarker"] and found["api_method:Timeline.AddMarker"]["result"] == "called"
    assert results.from_log(tmp_path / "none") == {} and results.from_sweep(tmp_path / "none") == {}


def test_the_readme_table_is_the_one_from_the_reports() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    block = readme.table((ROOT / "docs/COVERAGE.md").read_text(encoding="utf-8"), (ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8"))
    assert block in text, "run python tools/catalog/readme.py"


def test_the_numbers_in_the_coverage_add_up() -> None:
    import re

    rows = re.findall(
        r"^\| \**(\w+)\** \| \**(\d+)\** \| \**(\d+)\** \| \**(\d+)\** \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
        (ROOT / "docs/COVERAGE.md").read_text(encoding="utf-8"),
        re.M,
    )
    assert len(rows) > 10
    for name, total, routed, without, *live in rows:
        assert int(total) == int(routed) + int(without) == sum(map(int, live)), name


@pytest.mark.parametrize("name", ["effect", "fusion_tool", "title", "transition"])
def test_these_families_were_really_tried(name: str) -> None:
    import re

    m = re.search(
        rf"^\| {name} \| (\d+) \| \d+ \| \d+ \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
        (ROOT / "docs/COVERAGE.md").read_text(encoding="utf-8"),
        re.M,
    )
    assert m and int(m[2]) > 0 and int(m[6]) == 0  # nothing of it is untested


def test_the_eval_report_says_what_the_scores_say() -> None:
    from .evals import report as eval_report

    assert (ROOT / "docs/EVAL_REPORT.md").read_text(encoding="utf-8") == eval_report.text(), "run python -m tests.evals.report"
    jobs = (ROOT / "docs/EVAL_TASKS.md").read_text(encoding="utf-8")
    assert len([x for x in jobs.splitlines() if x.startswith("| ") and x[2].isdigit()]) == 30


def test_the_thirty_jobs_are_there_and_their_report_is_not_private() -> None:
    """The thirty jobs are really there, and each says what it does."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import live_tasks

    assert len(live_tasks.TASKS) == 30 and len({w for _, w, _ in live_tasks.TASKS}) == 30
    assert "Anbu" not in live_tasks.report([], "x") and "~" in live_tasks.report(
        [{"n": 1, "area": "a", "wish": "w", "result": "FAIL", "safe": True, "calls": 1, "errors": 0, "seconds": 1, "why": str(Path.home())}], "x"
    )
