"""build_catalog: the catalog builder ships with the server, so any install can build the catalog of its own Resolve."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

FAKE_BUILD = """
import json, sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--out") + 1])
print("building", sys.argv[1:])
out.write_text(json.dumps({"built": True, "resolve": "21.2.1.7", "live": True, "file": "21.2.1.7-abc.sqlite", "entries": 3,
                           "counts": {"effect": 2, "keyboard_command": 1}, "problems": 0, "skipped": ["menus: no menu walk"]}))
"""


def finish(b: Any, out: dict[str, Any]) -> dict[str, Any]:
    end = time.monotonic() + 30
    while not out.get("finished") and time.monotonic() < end:
        out = b.call("build_catalog", job_id=out["job_id"], wait_seconds=5)
    return out


def test_status_names_the_catalog_and_what_is_in_it(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import indexer
    from resolve_studio_mcp.catalogkit import base

    b = box()
    monkeypatch.setattr(indexer, "stub_sha", lambda: "abcdef1234567890")
    b.rt.index.catalog_dir = tmp_path / "catalog"
    out = b.call("build_catalog")
    assert out["catalog"] is None and "build_catalog action=build" in out["next"]
    cat = base.Catalog(tmp_path / "catalog" / "21.2.1.7-abcdef123456.sqlite")
    cat.put("live", [base.entry("effect", "Box Blur"), base.entry("effect", "Glow")])
    cat.put("keyboard", [base.entry("keyboard_command", "Play")])
    cat.close()
    out = b.call("build_catalog", action="status")
    assert out["catalog"] == "21.2.1.7-abcdef123456.sqlite" and out["made_for"] == "21.2.1.7" and out["entries"] == 3
    assert out["by_kind"] == {"effect": 2, "keyboard_command": 1} and set(out["built"]) == {"live", "keyboard"}
    assert "note" not in out and "menu walk" in out["menus"]  # this catalog has no menus yet, and says why


def test_build_runs_the_builder_as_a_job_and_the_search_sees_the_new_catalog(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import catalogtool

    script = tmp_path / "fake_build.py"
    script.write_text(FAKE_BUILD, encoding="utf-8")
    monkeypatch.setattr(catalogtool, "command", lambda project, out: [sys.executable, str(script), "--project", project, "--out", str(out)])
    b = box()
    plan = b.envelope("build_catalog", action="build", dry_run=True)
    assert plan["ok"] and plan.get("confirm_token") and not b.rt.media.all  # the plan starts nothing
    reloaded: list[bool] = []
    monkeypatch.setattr(b.rt.index, "reload_catalog", lambda: reloaded.append(True))
    out = finish(b, b.call("build_catalog", action="build", wait_seconds=10))
    assert out["finished"] and out["built"] and out["counts"] == {"effect": 2, "keyboard_command": 1} and reloaded == [True], out
    assert out["skipped"] == ["menus: no menu walk"] and "capabilities" in out["next"]
    printed = b.rt.media.get(out["job_id"]).out.read_text(encoding="utf-8")
    assert "'--project', 'MCP_TEST'" in printed


def test_build_refuses_a_project_that_is_not_allowed_and_a_foreign_job(box: Any) -> None:
    assert box(projects=["Someone else"]).code("build_catalog", action="build") == "PROJECT_NOT_ALLOWED"
    b = box()
    job = b.rt.media.start("ffmpeg", [sys.executable, "-c", "print(1)"], lambda printed: {"said": printed})
    assert b.code("build_catalog", job_id=job.id) == "BAD_ARGUMENTS"


def test_the_builder_says_why_it_built_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.catalogkit import build

    def wrong_project(*_: Any) -> dict[str, Any]:
        raise SystemExit("Open the project MCP_TEST first.")

    monkeypatch.setattr(build, "build", wrong_project)
    out = tmp_path / "facts.json"
    assert build.main(["--live", "--out", str(out)]) == 2
    assert json.loads(out.read_text(encoding="utf-8")) == {"built": False, "why": "Open the project MCP_TEST first."}


def test_the_builder_is_in_the_package_and_the_old_script_names_are_the_same_modules() -> None:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools" / "catalog"))
    import base as old_base
    import more as old_more

    from resolve_studio_mcp.catalogkit import base, more

    assert old_base is base and old_more is more  # a test that changes the old name changes the shipped module
    assert root == base.ROOT and base.inventory_dir() == root / ".inventory"  # a source checkout keeps its raw lists where they were
    assert base.inventory_dir(None).name == ".inventory"


def test_status_answers_while_resolve_is_closed_and_build_says_why_not(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Found on the installed server (2026-12-16): status read only files but answered RESOLVE_NOT_RUNNING.
    from resolve_studio_mcp import indexer

    b = box()
    monkeypatch.setattr(indexer, "stub_sha", lambda: "abcdef1234567890")
    b.rt.index.catalog_dir = tmp_path / "catalog"
    b.app = None  # Resolve is closed
    out = b.call("build_catalog", timeline="")
    assert out["ok"] and out["catalog"] is None and "build_catalog action=build" in out["next"]
    assert b.code("build_catalog", action="build", timeline="") in ("RESOLVE_NOT_RUNNING", "SCRIPTING_UNAVAILABLE")
    assert not [j for j in b.rt.media.all.values() if j.kind == "catalog"]
