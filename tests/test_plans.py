"""Dry run, tokens, the named timeline, snapshots, traps, reports - and known bugs of other Resolve servers as regression tests."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from resolve_studio_mcp import registry, server
from resolve_studio_mcp.plans import Tokens

ROOT = Path(__file__).parents[1]
RENAME = {"action": "rename", "name": "X"}


def add_timeline(b: Any, name: str = "Other") -> Any:
    """A second timeline with its own clip, which is then the open one."""
    tl = b.app.project.pool.CreateEmptyTimeline(name)
    b.app.project.pool.AppendToTimeline([{"mediaPoolItem": b.app.project.pool.root.clips[1]}])
    return tl


# ------------------------------------------------------------------------------------ tokens
def test_dry_run_changes_nothing_and_gives_a_token(box: Any) -> None:
    b = box()
    d = b.envelope("manage_timeline", **RENAME, timeline=b.tl())
    assert d["ok"] and d["dry_run"] and d["confirm_token"] and d["plan_checksum"] and d["result"]["plan"]["action"] == "Timeline.SetName"
    assert b.changes() == [] and b.app.project.current.name == "Main" and not (b.config.data_dir / "backups").exists()


def test_without_a_token_nothing_runs(box: Any) -> None:
    b = box()
    d = b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False)
    assert d["error"]["code"] == "CONFIRMATION_REQUIRED" and b.changes() == []


def test_token_works_once(box: Any) -> None:
    b = box()
    t = b.envelope("manage_timeline", **RENAME, timeline=b.tl())["confirm_token"]
    assert b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=t)["ok"]
    assert b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=t)["error"]["code"] == "TOKEN_INVALID"
    assert b.envelope("manage_timeline", **RENAME, timeline=b.tl(), confirm_token="x")["error"]["code"] == "BAD_ARGUMENTS"


@pytest.mark.parametrize("other", [{"name": "Y"}, {"action": "delete"}])
def test_token_is_only_for_the_same_request(box: Any, other: dict[str, str]) -> None:
    b = box()
    t = b.envelope("manage_timeline", **RENAME, timeline=b.tl())["confirm_token"]
    d = b.envelope("manage_timeline", **{**RENAME, **other}, timeline=b.tl(), dry_run=False, confirm_token=t)
    assert d["error"]["code"] == "PLAN_MISMATCH" and b.app.project.current.name == "Main"
    assert b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=t)["error"]["code"] == "TOKEN_INVALID"  # used up


def test_token_of_another_tool_or_timeline_is_refused(box: Any) -> None:
    b = box()
    first = b.tl()
    t = b.envelope("manage_timeline", **RENAME, timeline=first)["confirm_token"]
    add_timeline(b)
    assert b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=t)["error"]["code"] == "PLAN_MISMATCH"


def test_token_is_refused_if_the_timeline_changed_meanwhile(box: Any) -> None:
    b = box()
    t = b.envelope("manage_timeline", **RENAME, timeline=b.tl())["confirm_token"]
    b.app.project.current.tracks["video"][0].pop()
    d = b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=t)
    assert d["error"]["code"] == "PLAN_MISMATCH" and d["error"]["retryable"] and b.app.project.current.name == "Main"


def test_token_expires() -> None:
    tokens = Tokens(ttl=-1)
    with pytest.raises(Exception, match="older than five minutes"):
        tokens.take(tokens.issue("a", False))


def test_a_plan_that_showed_no_deletion_cannot_delete(box: Any) -> None:
    """The token of a harmless plan does not allow an overwrite that only shows up later."""
    b = box().yes()
    (b.config.subdir("renders") / "a.mp4").write_text("precious")
    args = {"file_name": "a", "wait_seconds": 1, "timeline": b.tl()}
    t = b.envelope("render_timeline", **args)["confirm_token"]
    d = b.envelope("render_timeline", **args, dry_run=False, confirm_token=t)
    assert d["error"]["code"] == "CONFIRMATION_REQUIRED" and d["confirm_token"] and (b.config.subdir("renders") / "a.mp4").read_text() == "precious"


def test_reading_actions_of_changing_tools_need_no_token(box: Any) -> None:
    b = box()
    d = b.envelope("grade_versions", action="list", item=b.item(), timeline=b.tl())
    assert d["ok"] and "versions" in d["result"] and "confirm_token" not in d


def test_every_changing_tool_has_dry_run_and_no_confirm(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    for t in asyncio.run(box().server.list_tools()):
        props = t.inputSchema["properties"]
        assert "confirm" not in props, t.name
        s = specs[t.name]
        if s.write and not s.tokenless:
            assert props["dry_run"]["default"] is True and "confirm_token" in props, t.name
        if s.on_timeline:
            assert "timeline" in props, t.name


# ------------------------------------------------------------------------------------ the named timeline
def test_changes_never_use_the_open_timeline_by_itself(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    b = box()
    for which in ({}, {"timeline": "current"}, {"timeline": ""}):
        assert b.envelope("manage_timeline", **RENAME, **which)["error"]["code"] == "TIMELINE_REQUIRED"
    assert b.envelope("manage_timeline", **RENAME, timeline="Main")["error"]["code"] == "BAD_ARGUMENTS"  # a name is not enough
    assert b.envelope("set_item", items=[b.item()], enabled=False)["error"]["code"] == "TIMELINE_REQUIRED"
    assert b.changes() == []


def test_regression_382_408_wrong_timeline(box: Any) -> None:
    """Another timeline is open. The change must reach the named one, and the open one must stay as it is."""
    b = box()
    main, handle, clip = b.app.project.current, b.tl(), b.item()
    other = add_timeline(b)
    before = [i.state.copy() for i in other.tracks["video"][0]]
    assert b.call("append_clips", timeline=handle, clips=[{"clip": "A.mov", "in_frame": 0, "out_frame": 10}])["verify"] == "verified"
    assert len(main.tracks["video"][0]) == 3 and len(other.tracks["video"][0]) == 1
    assert b.call("set_item", timeline=handle, items=[clip], enabled=False)["ok"]
    assert b.call("insert_element", timeline=handle, kind="generator", name="Solid Color")["ok"]
    assert len(other.tracks["video"][0]) == 1 and [i.state for i in other.tracks["video"][0]] == before
    assert b.call("set_item", timeline=f"tl:{other.uid}", items=[clip], enabled=True)["error"]["code"] == "WRONG_TIMELINE"


def test_dry_runs_and_long_answers_keep_their_promised_format(box: Any, index: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """An AI app refuses an answer without the promised format, and then the user never sees what it said."""
    import asyncio

    import jsonschema

    from resolve_studio_mcp.outputs import OUTPUTS

    b = box()
    calls = {
        "call": {"object_path": "timeline", "method": "SetName", "args": ["x"], "timeline": b.tl()},
        "batch": {"calls": [{"object_path": "timeline", "method": "SetName", "args": ["x"]}], "timeline": b.tl()},
        "timeline_versions": {"action": "snapshot", "timeline": b.tl()},
        "status": {},
        "state_snapshot": {},
    }
    if not index.available:  # without Resolve's API file these two refuse every call
        del calls["call"], calls["batch"]
    tools = {t.name: t for t in asyncio.run(b.server.list_tools())}
    for limit in (server.MAX_TEXT, 200):  # 200: every answer is too long and is cut off
        monkeypatch.setattr(server, "MAX_TEXT", limit)
        for name, args in calls.items():
            out = b.raw(name, **args)
            assert not out.isError and out.structuredContent is not None, (name, limit, out.content[0].text[:300])
            jsonschema.validate(out.structuredContent, tools[name].outputSchema)
    assert set(calls) <= set(OUTPUTS)


def test_duplicate_leaves_the_named_timeline_open(box: Any) -> None:
    """Resolve opens the copy. The server goes back to the timeline of the call; reframe_timeline stays on its copy."""
    b = box()
    main, handle = b.app.project.current, b.tl()
    res = b.call("manage_timeline", action="duplicate", timeline=handle, name="Copy")
    assert res["ok"] and b.app.project.current is main and res["current"]["handle"] == handle
    made = b.call("reframe_timeline", timeline=handle, name="Tall", smart_reframe=False)
    assert made["ok"] and b.app.project.current.name == "Tall" and f"tl:{b.app.project.current.uid}" == made["timeline"]["handle"]
    assert main.settings["timelineResolutionWidth"] == "1920"


def test_duplicate_stops_if_resolve_stays_on_the_copy(box: Any) -> None:
    b = box()
    handle = b.tl()
    b.app.broken["Project.SetCurrentTimeline"] = "lie"
    assert b.call("manage_timeline", action="duplicate", timeline=handle, name="Copy")["error"]["code"] == "WRONG_TIMELINE"


def test_resolve_refusing_to_open_the_timeline_stops_the_change(box: Any) -> None:
    b = box()
    handle = b.tl()
    add_timeline(b)
    b.app.broken["Project.SetCurrentTimeline"] = "lie"
    assert b.call("append_clips", timeline=handle, clips=[{"clip": "A.mov"}])["error"]["code"] == "WRONG_TIMELINE"


def test_regression_370_track_out_of_range(box: Any) -> None:
    b = box()
    assert b.code("append_clips", clips=[{"clip": "A.mov", "track": 5}]) == "NOT_FOUND"
    assert b.code("set_item", items=[b.item()], track=9) == "NOT_FOUND"
    assert b.code("arrange_items", action="move", items=[b.item()], track=9) == "NOT_FOUND"
    assert "MediaPool.AppendToTimeline" not in b.changes()


def test_regression_378_377_settings_names_and_numbers(box: Any, index: Any) -> None:
    b = box()
    res = b.call("set_project_settings", settings={"timelineresolutionwidth": 1280, "colorScienceMode": "x"})["results"]
    assert (
        res["timelineResolutionWidth"]["status"] == "verified" and b.app.project.settings["timelineResolutionWidth"] == "1280"
    )  # text, not a number
    assert "timelineresolutionwidth" not in b.app.project.settings
    if index.available:
        assert b.code("set_project_settings", settings={"noSuchSetting": 1}) == "BAD_ARGUMENTS"


def test_regression_368_render_folder_is_made(box: Any, tmp_path: Path) -> None:
    b = box().yes()
    target = tmp_path / "new folder" / "renders here"
    assert not target.exists()
    d = b.call("render_timeline", folder=str(target), file_name="a b", wait_seconds=8)
    assert target.is_dir() and d["check"]["file"] == str(target / "a b.mp4")


def test_dry_run_of_a_render_makes_no_folder(box: Any, tmp_path: Path) -> None:
    b = box().yes()
    b.envelope("render_timeline", folder=str(tmp_path / "later"), timeline=b.tl())
    assert not (tmp_path / "later").exists()


def test_windows_paths_with_spaces_and_backslashes(box: Any, tmp_path: Path) -> None:
    b = box()
    folder = tmp_path / "My Footage (day 1)"
    folder.mkdir()
    (folder / "clip one.mov").write_text("x")
    assert b.call("import_media", paths=[str(folder / "clip one.mov")])["count"] == 1
    assert b.call("interchange", action="export", path=str(folder / "my cut.otio"))["exists"]


def test_set_position_uses_the_dictionary_form(box: Any) -> None:
    b = box()
    b.call("set_item", items=[b.item()], start_frame=90000)
    args = next(a for n, a in b.app.log if n == "TimelineItem.SetPosition")
    assert args[0] == {"startFrame": 90000}


def test_settings_work_without_the_api_file(box: Any) -> None:
    """The full list of names is not known then: a name that Resolve did not report is tried and read back, not refused."""
    from resolve_studio_mcp.index import CapabilityIndex

    b = box()
    b.rt._index = CapabilityIndex({})
    res = b.call("manage_timeline", action="set_settings", settings={"timelineResolutionHeight": 1920})["results"]
    assert res["timelineResolutionHeight"]["status"] == "verified" and b.app.project.current.settings["timelineResolutionHeight"] == "1920"


# ------------------------------------------------------------------------------------ answers
def test_envelope(box: Any) -> None:
    b = box()
    d = b.envelope("manage_timeline", **RENAME, timeline=b.tl())
    d = b.envelope("manage_timeline", **RENAME, timeline=b.tl(), dry_run=False, confirm_token=d["confirm_token"])
    assert d["status"] == "success" and d["verification"] == "verified" and d["execution_id"].startswith("x-")
    assert d["changes"] == ["renamed 'Main' to 'X'"] and d["snapshot"] and Path(d["backup_made"]).is_file()
    b.app.broken["Timeline.SetName"] = "lie"
    d = b.call("manage_timeline", action="rename", name="Z")
    assert d["_status"] == "partial" and d["verification"] == "silent_failure"


def test_resolve_says_no_but_did_it(box: Any) -> None:
    b = box()

    def lying_no(name: str) -> bool:
        b.app.project.current.name = name
        return False

    b.app.broken["Timeline.SetName"] = lying_no
    assert b.call("manage_timeline", **RENAME)["verify"]["status"] == "contradiction"


def test_every_failure_is_an_error_with_a_fix(box: Any) -> None:
    b = box()
    for name, args in (("get_item", {"item": "nothing"}), ("no_such_tool", {}), ("open_page", {"page": "x"}), ("manage_timeline", RENAME)):
        out = b.raw(name, **args)
        data = json.loads(out.content[0].text)
        assert out.isError and data["error"]["fix"] and isinstance(data["error"]["retryable"], bool) and data["status"] in ("blocked", "failed")


def test_concise_answers(box: Any) -> None:
    b = box()
    long = b.envelope("get_timeline", response_format="detailed")["result"]
    short = b.envelope("get_timeline", response_format="concise")["result"]
    assert len(json.dumps(short)) < len(json.dumps(long)) and "media_pool_item" in long and "media_pool_item" not in short


def test_typed_outputs(box: Any) -> None:
    import jsonschema

    b = box()
    tools = {t.name: t for t in asyncio.run(b.server.list_tools())}
    assert tools["status"].outputSchema and tools["state_snapshot"].outputSchema and tools["batch"].outputSchema
    for name, args in (
        ("status", {}),
        ("state_snapshot", {}),
        ("find", {"kind": "clips"}),
        ("timeline_versions", {"action": "list", "timeline": b.tl()}),
    ):
        out = b.raw(name, **args)
        jsonschema.validate(out.structuredContent, tools[name].outputSchema)


def test_status_works_without_resolve_and_without_its_files(box: Any) -> None:
    from resolve_studio_mcp.index import CapabilityIndex

    b = box()
    b.rt._index = CapabilityIndex({"missing": "no stub"})
    b.rt.conn._factory = lambda: None
    b.rt.conn.reset()
    d = b.call("status")
    assert d["connected"] is False and d["problem"]["fix"] and d["api_file"]["found"] is False and d["api_file"]["fix"]


# ------------------------------------------------------------------------------------ snapshots
def test_versions_diff_and_rollback(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    monkeypatch.setattr(b.app, "GetVersionString", lambda: "21.2.1.6")
    pool = b.app.project.GetMediaPool()
    original_import = pool.ImportTimelineFromFile

    def import_drt(path: str, options: dict[str, Any]) -> Any:
        assert options == {"setProjectSettings": False}
        return original_import(path, options)

    monkeypatch.setattr(pool, "ImportTimelineFromFile", import_drt)
    h = b.tl()
    first = b.call("timeline_versions", action="snapshot", timeline=h)["snapshot"]
    b.call("arrange_items", action="delete", items=[b.item()], confirm=True)
    changes = b.call("timeline_versions", action="diff", timeline=h, snapshot=first)["changes"]
    assert any("removed 'A.mov'" in c for c in changes)
    listed = b.call("timeline_versions", action="list", timeline=h)["snapshots"]
    assert first in [s["snapshot"] for s in listed] and all(s["can_restore"] for s in listed)
    count = len(b.app.project.timelines)
    back = b.call("timeline_versions", action="rollback", timeline=h, snapshot=first)
    assert len(b.app.project.timelines) == count + 1 and "restored" in back["timeline"]["name"]
    assert b.code("timeline_versions", action="diff", timeline=h, snapshot="../../x") == "NOT_FOUND"


def test_a_snapshot_is_taken_before_each_kind_of_change(box: Any) -> None:
    b = box()
    for n in range(3):
        b.call("set_item", items=[b.item()], start_frame=90000 + n * 100)
    assert len(b.call("timeline_versions", action="list")["snapshots"]) == 3


# ------------------------------------------------------------------------------------ traps
def test_traps_are_attached_and_refused(box: Any) -> None:
    b = box()
    h, other = b.item(0), b.item(1)
    d = b.envelope("apply_grade", action="copy", item=h, targets=[other], timeline=b.tl())
    assert d["destructive"]
    d = b.envelope("apply_grade", action="copy", item=h, targets=[other], timeline=b.tl(), dry_run=False, confirm_token=d["confirm_token"])
    assert d["error"]["code"] == "TRAP" and "TimelineItem.CopyGrades" not in b.changes()
    d = b.call("apply_grade", action="copy", item=h, targets=[other], acknowledge_trap=True, confirm=True)
    assert d["ok"] and "copy-grades-replaces" in d["known_limitations"]


def test_every_trap_names_real_methods(index: Any) -> None:
    from resolve_studio_mcp import knowledge

    from .fake_resolve import SHAPE

    for q in knowledge.quirks():
        for m in q["methods"]:
            cls, method = m.split(".")
            assert method in SHAPE[cls], (q["id"], m)
        assert q["level"] in ("note", "acknowledge")


# ------------------------------------------------------------------------------------ batch, report, toolsets
def test_batch(box: Any, index: Any) -> None:
    if not index.available:
        pytest.skip("needs Resolve's own documentation")
    b = box()
    calls = [
        {"object_path": "media_pool", "method": "CreateEmptyTimeline", "args": ["B"]},
        {"object_path": "project", "method": "SetCurrentTimeline", "args": [{"$result": 0}]},
    ]
    d = b.call("batch", calls=calls)
    assert d["done"] == 2 and b.app.project.current.name == "B"
    assert b.code("batch", calls=[{"object_path": "project", "method": "Nope"}]) == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert b.code("batch", calls=[{"object_path": "resolve", "method": "Quit"}]) == "FEATURE_DISABLED"
    assert b.code("batch", calls=[{"object_path": "project", "method": "DeleteAllRenderJobs"}]) == "CONFIRMATION_REQUIRED"


def test_execution_report(box: Any) -> None:
    b = box()
    b.call("manage_timeline", **RENAME)
    b.call("get_item", item="nothing")
    d = b.call("export_execution_report")
    text = Path(d["file"]).read_text(encoding="utf-8")
    assert "manage_timeline" in text and "renamed 'Main' to 'X'" in text and d["failed"] == 1


def test_toolsets_load_on_demand_and_the_app_is_told(box: Any) -> None:
    b = box(toolsets=("core", "edit"))
    heard: list[str] = []

    async def go() -> None:
        async def on_message(m: Any) -> None:
            heard.append(type(getattr(m, "root", m)).__name__)

        async with connect(b.server._mcp_server, message_handler=on_message) as client:
            init = await client.initialize()
            assert init.capabilities.tools.listChanged
            before = {t.name for t in (await client.list_tools()).tools}
            assert "get_audio" not in before and 25 <= len(before) <= 50
            await client.call_tool("activate_toolset", {"toolset": "fairlight"})
            after = {t.name for t in (await client.list_tools()).tools}
            assert "get_audio" in after and before < after

    asyncio.run(go())
    assert "ToolListChangedNotification" in heard


def test_upfront_tools_are_small(box: Any) -> None:
    tools = asyncio.run(box(toolsets=("core", "edit"), enable_diag=False).server.list_tools())  # as users get it: test tools off
    size = sum(len(json.dumps(t.model_dump(exclude_none=True, exclude={"outputSchema"}))) for t in tools) // 4
    assert size < 18_000, f"about {size} tokens"  # well under 10% of a 200,000 token context
    assert len(server.INSTRUCTIONS) < 4096


# ------------------------------------------------------------------------------------ rules about the code itself
def test_no_hasattr_on_resolve_objects() -> None:
    for p in (ROOT / "src").rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        if p.name in ("server.py", "setup_cli.py"):  # used on Python's own objects there
            continue
        assert not re.search(r"(?<!\w)hasattr\(", re.sub(r'"""[\s\S]*?"""', "", text)), p.name
        assert "callable(getattr(" not in text, p.name


def test_every_resolve_method_in_the_code_exists(documented_api_methods: set[str], specs: dict[str, registry.ToolSpec]) -> None:
    """Every tool method is both documented and represented by the fake API."""
    from .fake_resolve import SHAPE

    for s in specs.values():
        for m in s.methods:
            cls, method = m.split(".")
            assert method in SHAPE.get(cls, {}), (s.name, m)
            assert m in documented_api_methods, (s.name, m)


def test_no_reading_of_programs() -> None:
    """Only Resolve's documented text files are read; no program file is opened, unpacked or decompiled."""
    text = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py"))
    for word in ("ResolveMCP.exe", "ghidra", "decompil", "pefile", "capstone"):
        assert word.lower() not in text.lower(), word


# ------------------------------------------------------------------------------------ measured on a live Resolve 21.2.0.6
def test_a_clip_has_exactly_the_frames_asked_for(box: Any) -> None:
    """Resolve stops just before endFrame. One frame was lost on every clip before this was measured."""
    b = box()
    made = b.call("append_clips", new_timeline="Exact", clips=[{"clip": "A.mov", "in_frame": 40, "out_frame": 60}])
    assert made["verify"] == "verified" and made["frames_added"] == 20
    info = next(a for n, a in reversed(b.app.log) if n == "MediaPool.AppendToTimeline")[0][0]
    assert (info["startFrame"], info["endFrame"]) == (40, 60)


@pytest.mark.parametrize("kind", ["title", "fusion_title", "generator", "fusion_composition"])
def test_an_inserted_title_never_moves_other_clips(box: Any, kind: str) -> None:
    b = box()
    tl = b.app.project.current
    before = [(i.name, i.start, i.frames) for i in tl.tracks["video"][0]]
    middle = tl.tracks["video"][0][0].start + 5
    tc = f"01:00:{(middle - 86400) // 24:02d}:{(middle - 86400) % 24:02d}"
    res = b.call("insert_element", kind=kind, name="X", timecode=tc)
    assert res["ok"] and res["position"]["status"] == "verified", res
    assert [(i.name, i.start, i.frames) for i in tl.tracks["video"][0]] == before
    assert [i.start for i in tl.tracks["video"][1]] == [middle]


def test_timecodes_go_both_ways() -> None:
    from resolve_studio_mcp.toolsets.common import frame_of, timecode_of

    assert timecode_of(86410, 24) == "01:00:00:10" and frame_of("01:00:00:10", 24) == 86410
    assert timecode_of(1800, 29.97, True) == "00:01:00;02" and timecode_of(17982, 29.97, True) == "00:10:00;00"
    for fps in (29.97, 59.94):
        for frame in (0, 1, 1799, 1800, 1801, 3599, 3600, 17981, 17982, 107892, 215784, 300001):
            assert frame_of(timecode_of(frame, fps, True), fps) == frame, (fps, frame)


def test_a_disabled_timeline_can_be_enabled_again(box: Any) -> None:
    """Resolve cannot open a disabled timeline. Before this was measured, the server could disable one but never bring it back."""
    b = box()
    handle = b.tl()
    off = b.call("manage_timeline", action="disable", timeline=handle)
    assert off["ok"] and off["verify"]["status"] == "verified" and str(off["open_timeline"]).startswith("none"), off
    refused = b.call("manage_timeline", action="rename", name="X", timeline=handle)["error"]
    assert refused["code"] == "WRONG_TIMELINE" and "action=enable" in refused["fix"], refused
    assert b.call("manage_timeline", action="enable", timeline=handle)["verify"]["status"] == "verified"
    assert b.call("manage_timeline", action="rename", name="X", timeline=handle)["ok"]


def test_copy_attributes_takes_only_plain_options(box: Any) -> None:
    b = box()
    base = {"action": "copy_attributes", "items": [b.item()], "targets": [b.item(1)]}
    for bad in ({"allVideoAttributes": {"colorCorrection": True}}, {"opacity": False}):
        assert b.code("arrange_items", options=bad, **base) == "BAD_ARGUMENTS", bad
    assert b.call("arrange_items", options={"opacity": True}, **base)["ok"]


def test_copy_attributes_uses_the_edit_page_and_goes_back(box: Any) -> None:
    b = box()
    b.app.page = "color"
    res = b.call("arrange_items", action="copy_attributes", items=[b.item()], targets=[b.item(1)], options={"opacity": True})
    assert res["ok"] and res["copied"] is True and b.app.page == "color"


def test_a_stuck_render_is_noticed(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Measured live: after Windows ran out of memory, Resolve said Rendering 4 % for minutes and never moved."""
    monkeypatch.setattr("resolve_studio_mcp.toolsets.render.STUCK_AFTER", 1.5)
    b = box().yes()
    b.app.render_steps, b.app.broken["render_stuck"] = 9999, "yes"
    res = b.call("render_timeline", format="mp4", codec="H264", file_name="stuck", wait_seconds=8)
    assert not res["ok"] and res["error"]["code"] == "CALL_FAILED" and "stuck" in res["error"]["message"], res
    assert "render_jobs action=stop" in res["error"]["fix"]


def test_a_render_that_moves_is_not_called_stuck(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("resolve_studio_mcp.toolsets.render.ffprobe", lambda path: None)
    b = box().yes()
    assert b.call("render_timeline", format="mp4", codec="H264", file_name="fine", wait_seconds=10)["finished"] is True


def test_no_tool_with_an_output_schema_answers_with_pictures(box: Any) -> None:
    """MCP: a tool with an outputSchema must answer structuredContent; the official client rejects it otherwise (live 2026-12-15:
    review sent pictures without it). Tools that send pictures therefore have no output schema."""
    from resolve_studio_mcp.outputs import OUTPUTS

    assert "review" not in OUTPUTS
    b = box()
    out = b.raw("review", timeline=b.tl())
    tools = {t.name: t for t in asyncio.run(b.server.list_tools())}
    assert tools["review"].outputSchema is None or out.structuredContent is not None
