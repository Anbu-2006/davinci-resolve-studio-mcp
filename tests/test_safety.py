"""Nothing may change without permission. These tests run every tool and look at what was really called."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import errors
from resolve_studio_mcp.config import DEFAULT_TOOLSETS, TOOLSETS, Config, parse_toolsets
from resolve_studio_mcp.indexer import classify_risk
from resolve_studio_mcp.toolsets import color, fusion

from .fake_resolve import App
from .test_every_tool import CASES, fill


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    for f in ("media.mov", "look.cube", "title.setting"):
        (tmp_path / f).write_text("x")
    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")
    monkeypatch.setattr(fusion, "template_folder", lambda: tmp_path / "Templates")
    return {
        "<file>": str(tmp_path / "media.mov"),
        "<cube>": str(tmp_path / "look.cube"),
        "<setting>": str(tmp_path / "title.setting"),
        "<tmp>": str(tmp_path),
    }


@pytest.mark.parametrize("method", ["SetCurrentProjectLibrary", "SetRenderJobRemoteWorkstation", "DecomposeInPlace", "SetStart", "SetEnd"])
def test_new_resolve_edit_and_routing_methods_require_confirmation(method: str) -> None:
    assert classify_risk(method) == "destructive"


def risks(b: Any) -> set[str]:
    return {classify_risk(n.split(".")[1]) for n, _ in b.app.log}


def short_wait(args: dict[str, Any]) -> dict[str, Any]:
    return {**args, "wait_seconds": 0.05} if "wait_seconds" in args else args


def test_readonly_mode_changes_nothing(box: Any, files: dict[str, str], index: Any) -> None:
    b = box(projects=["*"], readonly=True)
    for name, args in CASES:
        if not index.available and name in ("fusion_tools", "api_describe"):
            continue
        b.app.log.clear()
        real = short_wait(fill(args, b, files))
        b.app.log.clear()
        data = b.call(name, **real)
        assert risks(b) <= {"safe", "nav"}, (name, args, [n for n, _ in b.app.log])
        if not data["ok"]:
            assert data["error"]["code"] == "READONLY", (name, data)
    assert b.rt.backed_up == {} and not (b.tmp / "LUT").exists()


def test_forbidden_project_is_never_changed(box: Any, files: dict[str, str]) -> None:
    """'Client film' is open, only MCP_TEST is allowed."""
    for name, args in CASES:
        b = box(App("Client film"), projects=["MCP_TEST"])
        real = short_wait(fill(args, b, files))
        b.app.log.clear()
        b.call(name, **real)
        for call, _ in b.app.log:
            cls, method = call.split(".")
            if cls not in ("Resolve", "ProjectManager", "MediaStorage"):
                assert classify_risk(method) in ("safe", "nav", "export"), (name, args, call)
            assert call not in (
                "ProjectManager.SaveProject",
                "ProjectManager.DeleteProject",
                "MediaStorage.AddItemListToMediaPool",
                "Resolve.SetKeyframeMode",
            ), (name, args)


def test_empty_allow_list_allows_no_change_at_all(box: Any, files: dict[str, str]) -> None:
    b = box(projects=[])
    for name, args in CASES:
        real = short_wait(fill(args, b, files))
        b.app.log.clear()
        b.call(name, **real)
        bad = [n for n, _ in b.app.log if classify_risk(n.split(".")[1]) in ("write", "destructive")]
        assert not set(bad) - {"ProjectManager.LoadProject", "ProjectManager.CloseProject"}, (name, args, bad)  # leaving a project, confirmed
        if b.app.project is None or b.app.project.name != "MCP_TEST":
            b = box(projects=[])


def test_without_confirm_nothing_is_destroyed(box: Any, files: dict[str, str]) -> None:
    asked = 0
    for name, args in CASES:
        if not args.get("confirm"):
            continue
        b = box(projects=["*"])
        real = short_wait(fill({k: v for k, v in args.items() if k != "confirm"}, b, files))
        before = {p: p.stat().st_mtime_ns for p in b.tmp.rglob("*") if p.is_file() and "data" not in p.parts}
        b.app.log.clear()
        data = b.call(name, **real)
        destroyed = {n for n, _ in b.app.log if classify_risk(n.split(".")[1]) == "destructive"}
        assert destroyed <= {"ProjectManager.LoadProject", "ProjectManager.CloseProject"}, (name, args, destroyed)  # these save first
        if data.get("needs_confirm"):
            asked += 1
            assert data["error"]["code"] == "CONFIRMATION_REQUIRED" and data["error"]["preview"]["action"]
            assert b.changes() == [], (name, args, b.changes())
            after = {p: p.stat().st_mtime_ns for p in b.tmp.rglob("*") if p.is_file() and "data" not in p.parts}
            assert before == after, (name, args)
    assert asked > 40


def test_backup_comes_before_the_first_change_and_only_once(box: Any) -> None:
    b = box()
    b.app.log.clear()
    first = b.call("manage_timeline", action="rename", name="X")
    calls = [n for n, _ in b.app.log]
    assert calls.index("ProjectManager.SaveProject") < calls.index("ProjectManager.ExportProject") < calls.index("Timeline.SetName")
    backup = Path(first["backup_made"])
    assert backup.is_file() and backup.parent == b.config.data_dir / "backups"
    assert "backup_made" not in b.call("manage_timeline", action="rename", name="Y")
    assert b.call("status")["backups_this_session"] == [str(backup)]


@pytest.mark.parametrize("what", ["ProjectManager.SaveProject", "ProjectManager.ExportProject"])
def test_no_backup_no_change(box: Any, what: str) -> None:
    b = box()
    b.app.broken[what] = "refuse"
    assert b.code("manage_timeline", action="rename", name="X") == "BACKUP_FAILED"
    assert b.app.project.current.name == "Main"
    b.app.broken[what] = "lie" if what.endswith("ExportProject") else "refuse"
    assert b.code("manage_timeline", action="rename", name="X") == "BACKUP_FAILED"


def test_untitled_project_is_not_saved(box: Any) -> None:
    b = box(App("Untitled Project"), projects=["*"])
    assert b.code("manage_timeline", action="rename", name="X") == "BACKUP_FAILED"
    assert "ProjectManager.SaveProject" not in [n for n, _ in b.app.log]


def test_switching_projects_saves_or_asks(box: Any) -> None:
    b = box()
    b.app.log.clear()
    assert b.call("project_manager", action="load", name="Client film")["open_project"] == "Client film"
    assert "ProjectManager.SaveProject" in [n for n, _ in b.app.log]
    assert b.code("project_manager", action="load", name="MCP_TEST") == "CONFIRMATION_REQUIRED"  # Client film may not be saved
    assert b.app.project.name == "Client film"
    assert b.call("project_manager", action="load", name="MCP_TEST", confirm=True)["open_project"] == "MCP_TEST"


def test_other_projects_cannot_be_deleted_or_overwritten(box: Any, files: dict[str, str]) -> None:
    b = box()
    assert b.code("project_manager", action="delete", name="Client film", confirm=True) == "PROJECT_NOT_ALLOWED"
    assert b.code("project_manager", action="import", name="Client film", file_path=files["<file>"]) == "PROJECT_NOT_ALLOWED"
    assert b.code("project_manager", action="create", name="Something") == "PROJECT_NOT_ALLOWED"
    assert b.code("project_manager", action="delete", name="MCP_TEST", confirm=True) == "BAD_ARGUMENTS"  # it is open
    assert b.code("project_manager", action="delete_folder", name="f", confirm=True) == "PROJECT_NOT_ALLOWED"  # holds Client film


def test_write_paths(box: Any, tmp_path: Path) -> None:
    b = box()
    outside = str(Path.home() / "rsmcp_forbidden" / "x.otio")
    assert b.code("interchange", action="export", path=outside) == "PATH_NOT_ALLOWED"
    assert b.code("set_render", folder=str(Path.home() / "rsmcp_forbidden")) == "PATH_NOT_ALLOWED"
    assert b.code("interchange", action="export", path=str(tmp_path / ".." / ".." / ".." / ".." / ".." / ".." / "x.otio")) == "PATH_NOT_ALLOWED"
    assert b.code("gallery", action="export", stills=[1], folder=str(Path.home() / "rsmcp_forbidden")) in ("NOT_FOUND", "PATH_NOT_ALLOWED")
    assert not (Path.home() / "rsmcp_forbidden").exists()


def test_overwriting_a_file_needs_confirm(box: Any, tmp_path: Path) -> None:
    b = box()
    target = tmp_path / "t.otio"
    target.write_text("precious")
    assert b.code("interchange", action="export", path=str(target)) == "FILE_EXISTS"  # pro upgrade M1: never without overwrite=true
    assert b.code("interchange", action="export", path=str(target), overwrite=True) == "CONFIRMATION_REQUIRED"
    assert target.read_text() == "precious"
    assert b.call("interchange", action="export", path=str(target), overwrite=True, confirm=True)["exists"]


def test_render_does_not_overwrite_and_leaves_no_job_behind(box: Any) -> None:
    b = box().yes()
    out = b.config.subdir("renders") / "a.mp4"
    out.write_text("precious")
    assert b.code("render_timeline", file_name="a", wait_seconds=1) == "CONFIRMATION_REQUIRED"
    assert out.read_text() == "precious" and b.app.project.jobs == []
    assert b.call("render_timeline", file_name="a", wait_seconds=8, confirm=True)["check"]["status"] in ("verified", "suspicious")


def test_upload_needs_confirm(box: Any) -> None:
    b = box().yes()
    assert b.code("render_timeline", quick_export="YouTube", upload=True, wait_seconds=1) == "CONFIRMATION_REQUIRED"
    assert "Project.RenderWithQuickExport" not in [n for n, _ in b.app.log]


def test_gates(box: Any) -> None:
    b = box(enable_script=False, enable_ui=False)
    for name in ("run_fusion_script", "run_inside", "keyboard_command", "menu", "ui_screen", "start_resolve"):
        assert name not in b.server.specs
        assert b.code(name) == "FEATURE_DISABLED"
    h = b.item()
    b.call("edit_fusion", op="add_tool", item=h, tool_id="TextPlus", new_name="T")
    assert b.code("edit_fusion", op="set_inputs", item=h, tool_name="T", inputs={"FrameRenderScript": "os.execute()"}) == "FEATURE_DISABLED"


def test_api_call_follows_the_same_rules(box: Any, index: Any) -> None:
    if not index.available:
        pytest.skip("needs Resolve's own documentation")
    b = box()
    assert b.code("call", object_path="resolve", method="Quit", confirm=True) == "FEATURE_DISABLED"
    assert b.code("call", object_path="timeline", method="NoSuchMethod") == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert b.code("call", object_path="timeline", method="__class__") == "FEATURE_DISABLED"
    assert b.code("call", object_path="project_manager", method="DeleteProject", args=["Client film"], confirm=True) == "PROJECT_NOT_ALLOWED"
    assert b.code("call", object_path="project", method="DeleteAllRenderJobs") == "CONFIRMATION_REQUIRED"
    assert b.code("call", object_path="project.SetName(x)", method="GetName") == "BAD_ARGUMENTS"
    assert b.code("call", object_path="project.DeleteAllRenderJobs", method="GetName") == "BAD_ARGUMENTS"
    assert b.code("call", object_path="timeline", method="SetName", args=[5]) == "BAD_ARGUMENTS"
    other = box(App("Client film"))
    assert other.code("call", object_path="timeline", method="SetName", args=["x"]) == "PROJECT_NOT_ALLOWED"


def test_known_crash_is_refused(box: Any) -> None:
    b = box()
    assert b.code("append_clips", clips=[{"clip": "words.srt"}]) == "KNOWN_CRASH"
    assert "MediaPool.AppendToTimeline" not in [n for n, _ in b.app.log]


def test_missing_method_gives_a_clear_code(box: Any) -> None:
    app = App()
    app.missing |= {"Timeline.DetectSceneCuts", "TimelineItem.GetCDL", "TimelineItem.SetSpeed"}
    b = box(app)
    assert b.code("analyze_timeline", op="scene_cuts", wait_seconds=0) == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert b.code("set_item", items=[b.item()], speed_percent=50) == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert b.call("get_grade", item=b.item())["ok"]  # works without the missing part
    assert b.call("set_grade", item=b.item(), slope=[1, 1, 1])["results"]["cdl"]["status"] == "unverifiable"


def test_silent_failures_are_seen(box: Any) -> None:
    b = box()
    b.app.broken["Timeline.SetName"] = "lie"
    assert b.call("manage_timeline", action="rename", name="X")["verify"]["status"] == "silent_failure"
    b.app.broken["TimelineItem.SetProperties"] = "refuse"
    assert b.code("set_item", items=[b.item()], properties={"ZoomX": 2.0}) == "CALL_FAILED"
    b.app.broken["Timeline.DuplicateTimeline"] = RuntimeError("boom")
    assert b.code("manage_timeline", action="duplicate", name="D") == "CALL_FAILED"
    b.app.broken["drop_appends"] = "yes"
    assert b.call("append_clips", clips=[{"clip": "A.mov", "in_frame": 0, "out_frame": 50}], new_timeline="RC")["verify"] == "mismatch"


def test_locked_frame_rate_is_reported(box: Any) -> None:
    res = box().call("set_project_settings", settings={"timelineFrameRate": "25", "timelineResolutionWidth": "1280"})["results"]
    assert res["timelineFrameRate"]["status"] == "refused" and res["timelineResolutionWidth"]["status"] == "verified"


def test_missing_extras_text_is_an_error(box: Any) -> None:
    b = box()
    b.app.project.pool.root.clips[0].answer = "Package not installed"
    assert b.code("analyze_media", op="transcribe", clip="A.mov", wait_seconds=0) == "CALL_FAILED"
    assert b.rt.jobs.get("transcribe", {}).get("running") is None


def test_one_job_of_a_kind(box: Any) -> None:
    b = box()
    b.app.broken["Project.GetTranscribeAudioStatus"] = lambda: {"JobStatus": "Läuft", "CompletionPercentage": 30, "Error": ""}
    assert not b.call("analyze_media", op="transcribe", clip="A.mov", wait_seconds=0)["finished"]
    assert b.code("analyze_media", op="transcribe", clip="B.mov", wait_seconds=0) == "RESOLVE_BUSY"
    b.app.broken["Project.GetTranscribeAudioStatus"] = lambda: {"JobStatus": "Fertig", "CompletionPercentage": 100, "Error": ""}
    assert b.call("async_jobs", job="transcribe")["finished"]
    b.app.broken["Project.GetTranscribeAudioStatus"] = lambda: {"JobStatus": "x", "CompletionPercentage": 10, "Error": "no audio"}
    assert b.code("analyze_media", op="transcribe", clip="A.mov", wait_seconds=0) == "CALL_FAILED"


def test_long_render_comes_back_and_can_be_continued(box: Any) -> None:
    b = box().yes()
    b.app.render_steps = 10_000
    first = b.call("render_timeline", file_name="long", wait_seconds=0)
    assert not first["finished"] and first["job_id"]
    assert b.code("render_timeline", file_name="other", wait_seconds=0) == "RESOLVE_BUSY"
    b.app.project.rendering = 0
    assert b.call("render_timeline", job_id=first["job_id"], wait_seconds=8)["finished"]


def test_handles_survive_and_expire(box: Any) -> None:
    b = box()
    h = b.item()
    b.rt.handles.clear()
    assert b.call("get_item", item=h)["handle"] == h
    b.call("arrange_items", action="delete", items=[h], confirm=True)
    assert b.code("get_item", item=h) == "HANDLE_STALE"
    assert b.code("get_item", item="nothing like this") == "NOT_FOUND"
    assert b.code("get_clip", clip="ti:x") in ("NOT_FOUND", "BAD_ARGUMENTS")


def test_same_name_is_ambiguous(box: Any) -> None:
    b = box()
    b.app.project.pool.root.clips[1].name = "A.mov"
    assert b.code("get_clip", clip="A.mov") == "AMBIGUOUS"


def test_resolve_closed_free_and_restarted(box: Any) -> None:
    b = box()
    assert b.call("status")["connected"]
    old, b.app = b.app, App()
    old.broken["Resolve.GetVersionString"] = RuntimeError("gone")
    b.rt.conn._last_probe = 0
    assert b.call("status")["connected"] and b.rt.conn.generation == 2  # found the new Resolve by itself
    b2 = box(App(product="DaVinci Resolve"))
    assert b2.call("status")["problem"]["code"] == "NOT_STUDIO"
    b3 = box()
    b3.rt.conn._factory = lambda: None
    b3.rt.conn.reset()
    assert b3.code("get_page") in ("RESOLVE_NOT_RUNNING", "SCRIPTING_UNAVAILABLE")
    assert b3.call("guide")["ok"] and b3.call("status")["connected"] is False


def test_no_project_and_no_timeline(box: Any) -> None:
    b = box()
    b.app.project.current = None
    assert b.code("get_timeline") == "NO_TIMELINE"
    b.app.project = None
    assert b.code("list_timelines") == "NO_PROJECT"
    assert b.call("status")["connected"]


def test_stuck_call_times_out_and_recovers(box: Any) -> None:
    b = box(call_timeout=0.3)
    b.app.broken["Resolve.GetCurrentPage"] = lambda: time.sleep(1) or "edit"
    assert b.code("get_page") == "TIMEOUT"
    assert b.code("get_page") == "RESOLVE_BUSY"
    b.app.broken.clear()
    time.sleep(1)
    assert b.call("get_page")["page"] == "edit"


def test_toolset_names() -> None:
    assert parse_toolsets("") == DEFAULT_TOOLSETS == ("core", "edit")
    assert parse_toolsets("all") == TOOLSETS
    assert parse_toolsets("vision, Render,nonsense") == ("core", "edit", "render", "vision")


def test_settings_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for k, v in {"PROJECTS": "A, B ", "TOOLSETS": "${user_config.toolsets}", "READONLY": "true", "CALL_TIMEOUT": "abc"}.items():
        monkeypatch.setenv("RESOLVE_STUDIO_MCP_" + k, v)
    cfg = Config.from_env()
    assert cfg.projects == ["A", "B"] and cfg.toolsets == DEFAULT_TOOLSETS and cfg.readonly and cfg.call_timeout == 30
    assert cfg.project_allowed("A") and not cfg.project_allowed("a") and not cfg.project_allowed(None)


def test_every_error_code_has_a_one_sentence_fix() -> None:
    for code, fix in errors.FIXES.items():
        assert fix.endswith(".") and "\n" not in fix and code.isupper(), code


def test_every_exporting_method_has_its_path_checked(index: Any) -> None:
    """A new exporting method in a future Resolve must be added to the table."""
    from resolve_studio_mcp.safety import OUTPUT_ARG, PATH_KEYS

    from .fake_resolve import SHAPE

    for cls, methods in SHAPE.items():
        if cls.startswith("_"):
            continue
        for m in methods:
            if classify_risk(m) == "export" and m != "EncryptDCTL":
                assert m in OUTPUT_ARG, f"{cls}.{m}"
                info = index.method(cls, m)
                if info:
                    assert "ath" in info["params"][OUTPUT_ARG[m]]["name"] or "ile" in info["params"][OUTPUT_ARG[m]]["name"], f"{cls}.{m}"
    assert "OutputFolder" in PATH_KEYS


def test_a_job_that_initializes_is_not_finished(box: Any) -> None:
    """Live 21.2.0.6: Tamil subtitles said 'Initializing' with no percentage for a minute; the job was taken as finished with 0 subtitles."""
    import time as clock

    b = box()
    b.app.broken["Project.GetCreateSubtitlesFromAudioStatus"] = lambda: {"JobStatus": "Initializing", "Error": ""}
    first = b.call("analyze_timeline", op="subtitles", language="french", extended_languages=True, wait_seconds=0)
    assert first["finished"] is False
    b.rt.jobs["subtitles"]["t0"] = clock.monotonic() - 10  # older than the old 4 s rule
    assert b.call("async_jobs", job="subtitles")["finished"] is False
    b.app.broken["Project.GetCreateSubtitlesFromAudioStatus"] = lambda: {"JobStatus": "Complete", "CompletionPercentage": 100, "Error": ""}
    assert b.call("async_jobs", job="subtitles")["finished"] is True


def test_a_retry_with_the_same_idempotency_key_acts_only_once(box: Any) -> None:
    """R35: after a client cut a call off, the AI retries with the same key: the first answer comes back, nothing happens twice."""
    b = box()
    tl = b.tl()
    first = b.envelope("manage_timeline", action="create", name="RSMCP key test", dry_run=True)
    token = first.get("confirm_token") or first.get("result", {}).get("confirm_token")
    args = {"action": "create", "name": "RSMCP key test", "dry_run": False, "confirm_token": token, "idempotency_key": "chat-7"}
    made = b.envelope("manage_timeline", **args)
    assert made["ok"], made
    count = len([n for n, _ in b.app.log if n == "MediaPool.CreateEmptyTimeline"])
    again = b.envelope("manage_timeline", **{**args, "confirm_token": "used-already"})
    assert again["ok"] and again["replayed"] is True
    assert len([n for n, _ in b.app.log if n == "MediaPool.CreateEmptyTimeline"]) == count  # not made twice
    other = b.envelope("manage_timeline", action="create", name="RSMCP other", dry_run=False, confirm_token="x", idempotency_key="chat-7")
    assert other["error"]["code"] == "BAD_ARGUMENTS" and "already used" in other["error"]["message"]
    assert tl


def test_resolve_dying_in_the_middle_of_a_change_never_kills_the_server(box: Any) -> None:
    """2.3: Resolve crashes during a change: the call fails with a short error, nothing claims success, and the server answers on."""
    b = box()
    plan = b.envelope("manage_timeline", action="create", name="RSMCP crash test", dry_run=True)
    token = plan.get("confirm_token") or plan.get("result", {}).get("confirm_token")
    b.app.broken["MediaPool.CreateEmptyTimeline"] = RuntimeError("Resolve went away")
    out = b.envelope("manage_timeline", action="create", name="RSMCP crash test", dry_run=False, confirm_token=token)
    assert out["ok"] is False and out["status"] in ("failed", "blocked")
    assert len(__import__("json").dumps(out["error"])) < 2000 and "Traceback" not in __import__("json").dumps(out)
    b.app.broken.clear()
    assert b.call("status")["connected"]  # the server is still there
