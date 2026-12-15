"""Pro upgrade M1: API flags, the Resolve 21.2.1 watchdogs, lookups by unique id and the safe timeline copy."""

from __future__ import annotations

import platform
import re
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import apiflags, watchdogs
from resolve_studio_mcp.errors import ResolveError

SRC = Path(__file__).resolve().parents[1] / "src" / "resolve_studio_mcp"


class Index:
    """A tiny API file: Class.Method -> added_in."""

    def __init__(self, rows: dict[str, str]) -> None:
        self.rows = rows

    def method(self, cls: str, name: str) -> dict[str, Any] | None:
        added = self.rows.get(f"{cls}.{name}")
        return None if added is None else {"added_in": added}


def test_api_flags_follow_the_api_file_and_the_running_version() -> None:
    idx = Index({"TimelineItem.SetStart": "21.2.1", "Timeline.ExportFrame": "21.1.2", "Project.GetTimelineFromUniqueId": "<=20.x"})
    old = apiflags.flags(idx, "21.2.0.6")
    assert old["TimelineItem.SetStart"]["available"] is False and "fallback" in old["TimelineItem.SetStart"]
    assert old["Timeline.ExportFrame"]["available"] is True and old["Project.GetTimelineFromUniqueId"]["available"] is True
    new = apiflags.flags(idx, "21.2.1.7")
    assert new["TimelineItem.SetStart"]["available"] is True
    missing = new["Graph.GetNodeEnabled"]
    assert missing == {"available": False, "in_api_file": False, "added_in": None, "fallback": apiflags.WATCHED["Graph.GetNodeEnabled"]}
    assert set(apiflags.WATCHED) >= {
        "Timeline.ExportFrame", "Timeline.ExportThumbnails", "Project.GetTimelineFromUniqueId", "Timeline.GetItemsByUniqueIds",
        "TimelineItem.SetStart", "TimelineItem.SetEnd", "TimelineItem.GetCDL", "Graph.GetNodeEnabled", "TimelineItem.AddEffect",
    }  # fmt: skip
    assert apiflags.version_key("21.2.1.7") > apiflags.version_key("21.2.1") > apiflags.version_key("21.2.0.6")


def test_capabilities_shows_the_api_flags(box: Any) -> None:
    out = box().call("capabilities", query="which api methods are supported")
    assert set(out["resolve_api"]["methods"]) == set(apiflags.WATCHED)
    assert "resolve_api" not in box().call("capabilities", query="add marker")


# ---------------------------------------------------------------------- lookups by unique id
def test_handles_use_the_direct_lookups_when_resolve_has_them(box: Any) -> None:
    b = box()
    tl, item = b.tl(), b.item()
    b.rt.handles.clear()
    b.rt.handles.fast = lambda q: True
    b.app.log.clear()
    assert b.call("get_item", item=item)["ok"]
    assert b.call("get_timeline", timeline=tl)["ok"]
    called = {n for n, _ in b.app.log}
    assert {"Timeline.GetItemsByUniqueIds", "Project.GetTimelineFromUniqueId"} <= called


def test_handles_walk_when_the_direct_lookups_are_missing(box: Any) -> None:
    b = box()
    item = b.item()
    b.rt.handles.clear()
    b.rt.handles.fast = lambda q: False
    b.app.log.clear()
    assert b.call("get_item", item=item)["ok"]
    assert not {"Timeline.GetItemsByUniqueIds", "Project.GetTimelineFromUniqueId"} & {n for n, _ in b.app.log}


def test_resolve_by_uid_finds_clips_and_names_the_missing(box: Any) -> None:
    b = box()
    tl, item = b.tl(), b.item()
    out = b.call("resolve_by_uid", timeline_uid=tl, item_uids=[item, "ti:nope"])
    assert out["ok"] and out["timeline"]["handle"] == tl
    assert [x["handle"] for x in out["items"]] == [item] and out["not_found"] == ["nope"]
    assert out["items"][0]["track"] == "video1" and out["items"][0]["end"] > out["items"][0]["start"]
    assert b.code("resolve_by_uid", timeline_uid="tl:nope") == "NOT_FOUND"


# ---------------------------------------------------------------------- 1. timeline names
def test_free_names_get_a_version_suffix() -> None:
    assert watchdogs.free_name(["A"], "B") == "B"
    assert watchdogs.free_name(["A"], "A") == "A_v2"
    assert watchdogs.free_name(["A", "A_v2", "A_v3"], "A") == "A_v4"
    assert watchdogs.free_name(["A_v2"], "A_v2") == "A_v3"


def test_a_taken_name_never_reaches_resolve(box: Any) -> None:
    b = box()
    main = b.tl()
    assert b.call("manage_timeline", action="create", name="Second")["ok"]
    b.app.log.clear()
    out = b.call("manage_timeline", action="rename", name="Second", timeline=main)
    assert out["error"]["code"] == "NAME_TAKEN" and out["error"]["free_name"] == "Second_v2"
    out = b.call("manage_timeline", action="duplicate", name="Second", timeline=main)
    assert out["error"]["code"] == "NAME_TAKEN"
    assert not {"Timeline.SetName", "Timeline.DuplicateTimeline"} & {n for n, _ in b.app.log}


def test_renaming_a_timeline_to_its_own_name_is_no_collision(box: Any) -> None:
    b = box()
    own = b.app.project.current.GetName()
    assert b.call("manage_timeline", action="rename", name=own)["ok"]


# ---------------------------------------------------------------------- 2. metadata of a copy
def test_safe_duplicate_suffixes_a_taken_name_and_copies_the_metadata(box: Any) -> None:
    b = box()
    src = b.app.project.current
    src.AddMarker(12, "Red", "hook", "note", 1, "rsmcp")
    src.SetTrackName("video", 1, "Main")
    taken = src.GetName()
    out = b.call("safe_duplicate_timeline", target_name=taken)
    assert out["ok"], out
    assert out["name"] == f"{taken}_v2" and out["renamed_from"] == taken
    assert out["metadata"]["status"] == "verified" and "marker 12" in out["metadata"]["copied"]
    copy = next(t for t in b.app.project.timelines if t.GetName() == out["name"])
    assert 12 in copy.GetMarkers() and copy.GetTrackName("video", 1) == "Main"
    assert b.app.project.current is src  # the original stays open
    assert out["backup"] and out["verification"] == "verified"


def test_safe_duplicate_without_a_name_makes_an_ai_version(box: Any) -> None:
    b = box()
    out = b.call("safe_duplicate_timeline")
    assert out["ok"] and re.search(r" AI v\d+$", out["name"]), out


def test_manage_timeline_duplicate_reads_back_the_metadata(box: Any) -> None:
    b = box()
    b.app.project.current.AddMarker(5, "Blue", "m", "", 1, "")
    out = b.call("manage_timeline", action="duplicate", name="Copy")
    assert out["ok"] and out["metadata"]["status"] == "verified"


# ---------------------------------------------------------------------- 3. bins and overwrites
def test_a_bin_that_is_there_is_reused(box: Any) -> None:
    b = box()
    pool = b.app.project.GetMediaPool()
    root = pool.GetRootFolder()
    first = pool.AddSubFolder(root, "RSMCP_bin")

    class C:
        warnings: list[str] = []

    assert watchdogs.check(C(), pool, "MediaPool", "AddSubFolder", [root, "RSMCP_bin"]) is first
    assert watchdogs.check(C(), pool, "MediaPool", "AddSubFolder", [root, "RSMCP_other"]) is watchdogs.NOTHING
    assert C.warnings and "reused" in C.warnings[0]


def test_an_export_never_replaces_a_file_without_overwrite(box: Any, tmp_path: Path) -> None:
    b = box()
    target = tmp_path / "cut.drt"
    target.write_text("old")
    out = b.call("interchange", action="export", format="drt", path=str(target))
    assert out["error"]["code"] == "FILE_EXISTS" and target.read_text() == "old"
    asked = b.call("interchange", action="export", format="drt", path=str(target), overwrite=True)
    assert asked["error"]["code"] == "CONFIRMATION_REQUIRED"  # overwrite=true still needs the user's agreement
    assert b.call("interchange", action="export", format="drt", path=str(target), overwrite=True, confirm=True)["ok"]


# ---------------------------------------------------------------------- 4. hard blocks
@pytest.mark.parametrize("version, blocked", [("21.2.0.6", True), ("21.2.1.7", True), ("21.3.0", False), ("21.1.2", False), (None, False)])
def test_live_title_boxes_are_blocked_on_every_21_2(version: str | None, blocked: bool) -> None:
    assert watchdogs.live_title_box_blocked(version) is blocked


def test_live_title_boxes_stay_off_on_21_2_even_with_the_setting(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import eyes

    b = box(fusion_boxes=True)
    b.rt.conn.version = "21.2.1.7"

    class Comp:
        def GetToolList(self, *_: Any) -> dict[int, Any]:
            raise AssertionError("a 21.2 Resolve must not be asked to render a title frame")

    monkeypatch.setattr(eyes, "tools_of", lambda comp: Comp().GetToolList())

    class C:
        rt = b.rt

    assert eyes.boxes(C(), Comp(), [0, 10]) == {0: None, 10: None}
    assert "vision_title_bbox" in eyes.NO_BOX


@pytest.mark.parametrize("language", ["english", "hindi", "tamil", "japanese", "auto"])
def test_no_language_is_blocked_or_treated_specially(box: Any, language: str) -> None:
    """Every language goes the same way: Resolve makes the subtitles, then one caption gate grades them."""
    b = box()
    b.app.log.clear()
    out = b.call("analyze_timeline", op="subtitles", language=language, extended_languages=True, wait_seconds=1)
    assert out["ok"], out
    assert "Timeline.CreateSubtitlesFromAudio" in {n for n, _ in b.app.log}


# ---------------------------------------------------------------------- 5. trims
def _two_clips(b: Any) -> tuple[str, str, Any, Any]:
    tl = b.app.project.current
    first, second = sorted(tl.GetItemListInTrack("video", 1), key=lambda x: x.GetStart())[:2]
    return f"ti:{first.uid}", f"ti:{second.uid}", first, second


def test_an_end_edge_never_runs_into_the_next_clip(box: Any) -> None:
    b = box()
    h1, _, first, second = _two_clips(b)
    b.app.log.clear()
    out = b.call("set_item", items=[h1], end_edge=second.GetStart() + 5, confirm=True)
    assert out["error"]["code"] == "WOULD_OVERLAP" and out["error"]["allowed"][1] == second.GetStart()
    assert "TimelineItem.SetEnd" not in {n for n, _ in b.app.log}
    ok = b.call("set_item", items=[h1], end_edge=first.GetEnd() - 2, confirm=True)  # a trim needs the agreement
    assert ok["ok"] and ok["items"][0]["results"]["end_edge"]["status"] == "verified", ok


def test_a_start_edge_never_runs_into_the_clip_before(box: Any) -> None:
    b = box()
    _, h2, first, second = _two_clips(b)
    out = b.call("set_item", items=[h2], start_edge=first.GetEnd() - 3, confirm=True)
    assert out["error"]["code"] == "WOULD_OVERLAP"
    assert b.code("set_item", items=[h2], start_edge=second.GetEnd(), confirm=True) == "WOULD_OVERLAP"  # nothing left of the clip
    ok = b.call("set_item", items=[h2], start_edge=second.GetStart() + 2, confirm=True)
    assert ok["ok"] and ok["items"][0]["results"]["start_edge"]["status"] == "verified", ok


# ---------------------------------------------------------------------- 6. Fusion
class Comp:
    def __init__(self) -> None:
        self.log: list[str] = []

    def Lock(self) -> None:
        self.log.append("Lock")

    def Unlock(self) -> None:
        self.log.append("Unlock")

    def StartUndo(self, name: str) -> None:
        self.log.append(f"StartUndo {name}")

    def EndUndo(self, keep: bool) -> None:
        self.log.append(f"EndUndo {keep}")


def test_fusion_edits_are_locked_and_one_undo_step_even_on_errors() -> None:
    comp = Comp()
    with watchdogs.fusion_edit(comp, "mcp_op"):
        comp.log.append("edit")
    assert comp.log == ["Lock", "StartUndo mcp_op", "edit", "EndUndo True", "Unlock"]
    comp = Comp()
    with pytest.raises(RuntimeError), watchdogs.fusion_edit(comp):
        raise RuntimeError("boom")
    assert comp.log == ["Lock", "StartUndo mcp_op", "EndUndo True", "Unlock"]
    comp = Comp()
    with watchdogs.fusion_edit(comp, lock=False, undo=False):
        pass
    assert comp.log == []


def test_wiring_is_input_side_and_read_back() -> None:
    class Out:
        def __init__(self, tool: Any) -> None:
            self.tool = tool

        def GetTool(self) -> Any:
            return self.tool

    class Inp:
        def __init__(self) -> None:
            self.src: Any = None

        def GetConnectedOutput(self) -> Any:
            return Out(self.src) if self.src is not None else None

    class Tool:
        def __init__(self, name: str) -> None:
            self.Name, self.inputs = name, {"Background": Inp()}

        def __getitem__(self, key: str) -> Inp:
            return self.inputs[key]

        def ConnectInput(self, key: str, src: Any) -> bool:
            self.inputs[key].src = src
            return True

    merge, bg = Tool("Merge1"), Tool("Background1")
    assert watchdogs.wire(merge, "Background", bg) is True
    assert watchdogs.point(0.5, 0.2) == {1: 0.5, 2: 0.2}


def test_the_source_never_wires_on_the_output_side_or_renders_while_looking() -> None:
    """Output-side ConnectTo fails silently on Fusion 21.x; GetValue on an output renders upstream (crash on 21.2)."""
    bad_wire, renders = [], []
    for f in SRC.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        for n, line in enumerate(text.splitlines(), 1):
            code = line.split("#", 1)[0]
            if re.search(r"\.Output\.ConnectTo\(|Output\w*\.ConnectTo\(", code):
                bad_wire.append(f"{f.name}:{n}")
            if re.search(r"Output\.GetValue\(", code):
                renders.append(f"{f.name}:{n}")
    assert bad_wire == []
    assert renders == ["eyes.py:" + renders[0].split(":")[1]] if renders else True  # only boxes(), behind the 21.2 block


def test_a_missing_font_is_named_before_any_change(tmp_path: Path) -> None:
    with pytest.raises(ResolveError) as e:
        watchdogs.check_font("No Such Font RSMCP", dirs=[tmp_path])
    assert e.value.code == "FONT_MISSING"


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows font folders")
def test_an_installed_windows_font_is_found() -> None:
    found = watchdogs.find_font("Arial")
    assert found is not None and found.suffix.lower() in (".ttf", ".otf", ".ttc")
    with pytest.raises(ResolveError) as e:
        watchdogs.check_font("Arail")
    assert e.value.code == "FONT_MISSING" and "arial" in e.value.extra["close_matches"]


def test_place_title_refuses_a_missing_font(box: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    b = box()
    real = watchdogs.check_font
    monkeypatch.setattr(watchdogs, "check_font", lambda family, style="": real(family, style, dirs=[tmp_path]))
    b.app.log.clear()
    out = b.call("place_title", text="HI", track="new", start="10", duration_frames=24, style={"Font": "No Such Font RSMCP"})
    assert out["error"]["code"] == "FONT_MISSING"
    assert not [n for n, _ in b.app.log if "Insert" in n]


def test_a_changelog_bullet_dates_only_the_classes_it_names() -> None:
    """21.2.1 added Folder.SetName; 20.2's 'TimelineItem and MediaPoolItem support for SetName' must not date it (it did, so the server
    thought bin renaming worked on 20.2)."""
    from resolve_studio_mcp.indexer import added_in, added_versions

    changelog = {
        "20.2": {"Added": ["TimelineItem and MediaPoolItem support for SetName.", "ApplyGradeFromDRX for nodes"]},
        "21.1.2": {"Added": ["Graph.ApplyGradeFromDRX gets keyframeMode", "TimelineItem.AddEffect"]},
        "21.2.1": {"Added": ["Media pool folder rename - Folder.SetName."]},
    }
    classes = {
        "Folder": {"SetName"},
        "TimelineItem": {"SetName", "AddEffect"},
        "MediaPoolItem": {"SetName"},
        "Project": {"SetName"},
        "Graph": {"ApplyGradeFromDRX"},
        "PhotoAlbumItem": {"AddEffect"},
    }
    added = added_versions(changelog, {"SetName", "ApplyGradeFromDRX", "AddEffect", "Nothing"}, classes)
    assert added_in(added, "Folder", "SetName") == "21.2.1"
    assert added_in(added, "TimelineItem", "SetName") == "20.2"
    assert added_in(added, "Project", "SetName") == "20.2"  # only other classes were named: the oldest of them, never older
    assert added_in(added, "Graph", "ApplyGradeFromDRX") == "20.2"  # a later bullet with the class name is a change, not the start
    assert added_in(added, "PhotoAlbumItem", "AddEffect") == "21.1.2"
    assert added_in(added, "Project", "Nothing") == "<=20.x"
