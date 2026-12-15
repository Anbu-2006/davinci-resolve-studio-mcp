"""self_test: the whole live test in one call, and project patterns such as 'RSMCP_*' on the allowed list."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp.config import Config

FAKE_RUN = """
import json, sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--out") + 1])
print("args", sys.argv[1:])
results = [{"test": "status", "tool": "status", "result": "PASS", "ms": 3, "why": ""},
           {"test": "trim a title", "tool": "timeline_edit", "result": "FAIL", "ms": 9, "why": "silent_failure"}]
facts = {"version": "DaVinci Resolve Studio 21.2.1.7", "counts": {"PASS": 1, "FAIL": 1, "ERROR": 0, "N/A": 0},
         "results": results, "not_tried": ["midi_map"], "left_out": {"cloud_watch": "uploads footage"}, "switched_off": ["menu"]}
(out / "results.json").write_text(json.dumps(facts))
(out / "LIVE_TEST_REPORT.md").write_text("# LIVE_TEST_REPORT")
"""


def test_project_patterns_open_new_scratch_projects_but_not_the_persons_own() -> None:
    cfg = Config(projects=["MCP_TEST", "RSMCP_*"])
    assert cfg.project_allowed("MCP_TEST") and cfg.project_allowed("RSMCP_selftest") and cfg.project_allowed("RSMCP_")
    assert not cfg.project_allowed("My Wedding Film") and not cfg.project_allowed("rsmcp_x") and not cfg.project_allowed(None)
    assert not cfg.project_allowed("X_RSMCP_y")
    assert Config(projects=["*"]).project_allowed("anything") and not Config(projects=[]).project_allowed("MCP_TEST")


def finish(b: Any, out: dict[str, Any]) -> dict[str, Any]:
    end = time.monotonic() + 30
    while not out.get("finished") and time.monotonic() < end:
        out = b.call("self_test", job_id=out["job_id"], wait_seconds=5)
    return out


def test_self_test_runs_the_live_test_as_one_job_and_sums_it_up(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import selftest

    script = tmp_path / "scripts" / "integration_test.py"
    script.parent.mkdir()
    script.write_text(FAKE_RUN, encoding="utf-8")
    monkeypatch.setattr(selftest, "SCRIPT", script)
    b = box()
    assert b.code("self_test") == "CONFIRMATION_REQUIRED" and not (b.config.output_dir / "selftest").exists()  # nothing runs unasked
    out = finish(b, b.call("self_test", render=True, confirm=True, wait_seconds=10))
    assert out["finished"] and out["ran"] and out["counts"]["FAIL"] == 1, out
    assert out["failed"] == [{"test": "trim a title", "tool": "timeline_edit", "result": "FAIL", "verify": "", "why": "silent_failure"}]
    assert out["not_tried"] == ["midi_map"] and out["left_out_on_purpose"] == ["cloud_watch"] and out["switched_off_by_settings"] == ["menu"]
    folder = Path(out["report"]).parent
    assert folder.parent == b.config.output_dir / "selftest" and Path(out["results"]).is_file()
    printed = b.rt.media.get(out["job_id"]).out.read_text(encoding="utf-8")
    assert "--write" in printed and "--render" in printed and "--screen" not in printed


def test_self_test_refuses_what_it_must(box: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from resolve_studio_mcp.toolsets import selftest

    b = box(projects=["Someone else"])
    assert b.code("self_test", confirm=True) == "PROJECT_NOT_ALLOWED"  # never in a project that is not on the list
    assert box(enable_ui=False).code("self_test", screen=True, confirm=True) == "BAD_ARGUMENTS"
    monkeypatch.setattr(selftest, "SCRIPT", tmp_path / "nowhere.py")
    assert box().code("self_test", confirm=True) == "NOT_SUPPORTED_IN_THIS_VERSION"  # an install without the source checkout


def test_a_run_that_did_not_start_says_what_it_printed(tmp_path: Path) -> None:
    from resolve_studio_mcp.toolsets.selftest import summary

    out = summary(tmp_path, "Open (or make) an empty project named MCP_TEST in Resolve first. Now: Wedding\n")
    assert out["ran"] is False and "MCP_TEST" in out["said"][-1]
    json.dumps(out)
