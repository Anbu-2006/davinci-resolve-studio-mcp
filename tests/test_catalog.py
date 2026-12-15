"""The catalog builder, on a small API file of our own. No Resolve and no Blackmagic file needed."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools/catalog"))
import base  # noqa: E402
import fusion  # noqa: E402
import live  # noqa: E402
import manual  # noqa: E402
import more  # noqa: E402
import report  # noqa: E402
import stub  # noqa: E402


def method(name: str, params: list[dict[str, str]] | None = None, returns: str = "bool") -> dict[str, Any]:
    return {
        "name": name,
        "signature": f"{name}()",
        "params": params or [],
        "returns": returns,
        "doc": "",
        "risk": "write",
        "studio_only": False,
        "added_in": "21.2",
        "needs_extras": False,
        "deprecated_in_readme": False,
    }


INDEX = SimpleNamespace(
    classes={
        "Resolve": {"methods": [method("Quit")], "constants": ["EXPORT_X"]},
        "Pool": {"methods": [method("Append", [{"name": "x", "type": "list[Info]"}]), method("Read", returns="Outer | None")]},
    },
    typed_dicts={
        "Info": {"fields": [{"name": "start", "type": "int"}]},
        "Outer": {"fields": [{"name": "parts", "type": "list[Inner]"}]},
        "Inner": {"fields": [{"name": "a", "type": "int"}]},
        "InfoLonger": {"fields": [{"name": "b", "type": "int"}]},
    },
)


def test_tables_are_matched_to_methods_also_inside_other_tables() -> None:
    users = stub.table_users(INDEX)
    assert users == {"Info": ["Pool.Append"], "Outer": ["Pool.Read"], "Inner": ["Pool.Read"]}  # InfoLonger only looks like Info


def test_entries_have_a_route_or_a_reason() -> None:
    rows = [*stub.methods(INDEX), *stub.option_keys(INDEX)]
    assert report.problems(rows) == []
    by_id = {e["id"]: e for e in rows}
    assert not by_id["api_method:Resolve.Quit"]["routes"] and by_id["api_method:Resolve.Quit"]["no_route_reason"]
    assert by_id["setting_key:Info.start"]["routes"][0]["call_template"] == "Pool.Append"
    assert by_id["setting_key:InfoLonger.b"]["no_route_reason"]


@pytest.mark.parametrize(
    "bad",
    [
        {"routes": [], "no_route_reason": "", "workaround": "x"},
        {"routes": [], "no_route_reason": "x", "workaround": ""},
        {"routes": [{"via": "api"}]},
        {"no_route_reason": "needs research", "workaround": "x"},
        {"no_route_reason": "x", "workaround": "x", "provenance": {}},
        {"no_route_reason": "x", "workaround": "x", "status": {"live_result": "verified"}},
    ],
)
def test_the_check_finds_bad_entries(bad: dict[str, Any]) -> None:
    assert report.problems([base.entry("feature", "x", **{"provenance": {"source": "t"}, **bad})])


def test_unknown_fields_and_kinds_are_refused() -> None:
    with pytest.raises(AssertionError):
        base.entry("feature", "x", colour="red")
    with pytest.raises(AssertionError):
        base.entry("thing", "x")


def test_a_source_replaces_only_its_own_entries(tmp_path: Path) -> None:
    c = base.Catalog(tmp_path / "c.sqlite")
    try:
        c.put("one", [base.entry("feature", "a"), base.entry("feature", "b")])
        c.put("two", [base.entry("preset", "p")])
        c.put("one", [base.entry("feature", "b")])
        assert [e["id"] for e in c.all()] == ["feature:b", "preset:p"] and c.counts() == {"feature": 1, "preset": 1}
        assert "built:one" in c.facts()
    finally:
        c.close()


def test_keyboard_lines() -> None:
    text = "# a note\nresolveQuit := Ctrl+Q\neditCut := Ctrl+X | Shift+Del\nviewPlus := Ctrl++\nopenPrefs := Ctrl+,\nnoKey := \n#offCommand := F1\n"
    rows = {r["id"]: r for r in more.parse_keys(text)}
    assert rows["editCut"]["keys"] == ["Ctrl+X", "Shift+Del"] and rows["viewPlus"]["keys"] == ["Ctrl++"] and rows["openPrefs"]["keys"] == ["Ctrl+,"]
    assert rows["noKey"]["keys"] == [] and rows["offCommand"]["switched_off"] and len(rows) == 6
    entries = more.keyboard(text, "1")
    assert report.problems(entries) == []
    assert {e["id"] for e in entries if not e["routes"]} == {"keyboard_command:resolveQuit", "keyboard_command:offCommand"}
    assert more.words_of("editMulticamCutToAngle1") == "edit multicam cut to angle 1"


def test_templates_and_native_tools() -> None:
    names = ["Edit/Titles/A.setting", "Edit/Titles/More/B.setting", "Edit/Transitions/C.setting", "Fusion/Shaders/D.setting"]
    rows = more.templates(names, "1")
    assert [e["kind"] for e in rows] == ["title", "title", "transition", "generator"] and report.problems(rows) == []
    native = more.native({"run_script_unsafe": "x", "get_image": "y"}, "1")
    assert report.problems(native) == [] and not native[0]["routes"] and native[1]["routes"]


def test_fusion_tools_of_both_lists() -> None:
    reg = {f"T{n}": {"REGI_ClassType": 3.0, "REGB_Hide": False, "REGS_Name": f"T{n}"} for n in range(7)}
    reg["Hidden"] = {"REGI_ClassType": 3.0, "REGB_Hide": True}
    reg["Viewer"] = {"REGI_ClassType": 9.0, "REGB_Hide": False}
    reference = {f"T{n}": {"name": f"Tool {n}", "controls": [{"label": "Size", "ids": ["Size"]}]} for n in range(6)}
    reference["Gone"] = {"name": "Gone", "controls": [{"label": "x", "ids": ["x"]}]}
    diff = fusion.compare(reg, reference)
    assert diff["only_in_resolve"] == ["T6"] and diff["only_in_reference"] == ["Gone"] and diff["tools_in_resolve"] == 7
    rows = fusion.entries(reg, reference, "1")
    assert report.problems(rows) == []
    assert {e["id"] for e in rows if not e["routes"]} == {"fusion_tool:Gone", "fusion_input:Gone.x"}


def test_live_lists_that_fail_do_not_stop_the_rest() -> None:
    data = {
        "version": "1",
        "lists": {
            "effects_video": [{"category": "fusion", "id": "g", "name": "Glow"}],
            "effects_audio": {"error": "x"},
            "render_formats": {"MP4": "mp4"},
            "render_codecs": {"MP4": {"H.264": "H264"}},
            "render_presets": ["YouTube"],
            "project_settings": {"k": "v"},
        },
    }
    rows = live.entries(data)
    assert report.problems(rows) == []
    assert {e["kind"] for e in rows} == {"effect", "render_format", "render_codec", "preset", "setting_key"}


def test_coverage_document_is_clean() -> None:
    text = (ROOT / "docs/COVERAGE.md").read_text(encoding="utf-8")
    assert "needs research" not in text.lower() and "| **All** |" in text
    for line in text.split("## Entries without a route")[1].splitlines():
        if line.startswith("| ") and not line.startswith("| Entry"):
            assert all(cell.strip() for cell in line.strip("|").split("|")), line


def test_manual_headings_are_never_called_a_route() -> None:
    """Matching by words was wrong for about half of 20 headings read by eye. So a match is only a hint."""
    from resolve_studio_mcp.index import CapabilityIndex

    rows = [
        {"depth": 0, "title": "Edit", "page": 1, "above": []},
        {"depth": 2, "title": "Lens Distortion (Studio Version Only)", "page": 7, "above": ["Edit", "x"]},
        {"depth": 2, "title": "Green Screen", "page": 7, "above": ["Fusion", "x"]},
        {"depth": 3, "title": "Introduction to Trimming", "page": 8, "above": ["Edit", "x", "y"]},
        {"depth": 3, "title": "Using the Magic Mask", "page": 9, "above": ["Color", "x", "y"]},
    ]
    made = manual.features(rows, CapabilityIndex({}), "1")
    assert report.problems(made) == [] and all(not e["routes"] for e in made)
    assert [e["id"] for e in made] == ["feature:manual/p0007/1", "feature:manual/p0007/2", "ai_feature:manual/p0009/1"]
    lens, green, _ = made
    assert lens["requirements"]["studio_only"] and lens["label"] == "Lens Distortion" and "Maybe" not in lens["workaround"]
    assert "edit_fusion" in green["workaround"] and green["page"] == ["fusion"] and "page 7" in green["workaround"]


def test_fusion_actions_are_counted_once_and_never_close_resolve(tmp_path: Path) -> None:
    rows = [{"id": "Comp_Undo", "name": "Undo"}, {"id": "Comp_Undo", "name": "Undo"}, {"id": "App_Quit", "name": "Quit"}]
    made = manual.actions(rows, "1")
    assert report.problems(made) == [] and {e["id"] for e in made if not e["routes"]} == {"fusion_action:App_Quit"}
    danger = manual.actions([{"id": x, "name": x} for x in ("License_Deactivate", "ACTION_INSTALL_FILE", "RunScript", "AddSetting")], "1")
    assert not any(e["routes"] for e in danger)
    c = base.Catalog(tmp_path / "c.sqlite")
    try:
        assert c.put("a", made) == 2
    finally:
        c.close()


def test_inputs_read_live_become_entries() -> None:
    read = {"A": {"added": True, "inputs": [{"id": "Size", "name": "Size", "min": 0.0}]}, "B": {"added": False, "error": "x"}}
    made = fusion.live_inputs(read, "1")
    assert report.problems(made) == [] and [e["id"] for e in made] == ["fusion_input:A.Size"] and made[0]["params"][0]["min"] == 0.0


def test_search_uses_only_a_catalog_of_this_resolve(tmp_path: Path) -> None:
    from resolve_studio_mcp import catalog, search

    c = base.Catalog(tmp_path / "21-aaaaaaaaaaaa.sqlite")
    route = {
        "tier": 8,
        "via": "keyboard",
        "executor": "keyboard_command",
        "call_template": "press",
        "risk": "",
        "verifier": "",
        "preconditions": ["x"],
    }
    c.put("k", [base.entry("keyboard_command", "goGreen", label="go green fast", routes=[route], provenance={"source": "t"})])
    c.put(
        "f",
        [base.entry("feature", "manual/p0001/1", label="purple lantern", no_route_reason="why", workaround="by hand", provenance={"source": "t"})],
    )
    c.put("n", [base.entry("setting_key", "hidden", label="purple lantern", provenance={"source": "t"})])
    c.close()
    assert catalog.catalog_entries(tmp_path, "b" * 64) == [] and catalog.catalog_entries(tmp_path, "") == []  # another Resolve, or none
    assert catalog.catalog_entries(tmp_path / "nowhere", "a" * 64) == []
    entries = catalog.catalog_entries(tmp_path, "a" * 64)
    assert len(entries) == 2  # settings are found elsewhere
    found = [e.hit for _, e in search.Search(entries).find("purple lantern", 3, ("catalog",))]
    assert found[0]["route"] == "none" and found[0]["instead"] == "by hand"
    green = [e.hit for _, e in search.Search(entries).find("go green", 3, ("catalog",))][0]
    assert green["tools"] == ["keyboard_command"] and green["needs"] == ["x"] and green["live_result"] == "untested"
    assert "catalog_of" not in green  # made from this very API file


def test_after_a_resolve_update_the_catalog_of_the_same_major_version_stands_in(tmp_path: Path) -> None:
    """21.2.0.6 -> 21.2.1.7 changed the API file: without a stand-in every key, menu and effect vanished from the search."""
    from resolve_studio_mcp import catalog

    route = {"tier": 8, "via": "keyboard", "executor": "keyboard_command", "call_template": "press", "risk": "", "verifier": "", "preconditions": []}
    for name in ("21.1.0.3-cccccccccccc", "21.2.0.6-aaaaaaaaaaaa", "20.3.2-dddddddddddd"):
        c = base.Catalog(tmp_path / f"{name}.sqlite")
        c.put("k", [base.entry("keyboard_command", "goGreen", label=f"go green {name[:4]}", routes=[route], provenance={"source": "t"})])
        c.close()
    new_api = "b" * 64
    assert catalog.find(tmp_path, new_api) is None  # no version known: nothing stands in
    assert catalog.find(tmp_path, new_api, "22.0") is None  # never a catalog of another major version
    assert catalog.find(tmp_path, new_api, "21.2.1").name == "21.2.0.6-aaaaaaaaaaaa.sqlite"  # the newest of the same major
    assert catalog.find(tmp_path, "d" * 64, "21.2.1").name == "20.3.2-dddddddddddd.sqlite"  # an exact match always wins
    hits = [e.hit for e in catalog.catalog_entries(tmp_path, new_api, api_version="21.2.1")]
    assert len(hits) == 1 and hits[0]["catalog_of"].startswith("21.2.0.6: an older build")
    assert catalog.one(tmp_path, new_api, "keyboard_command:goGreen", "21.2.1") is not None


def test_a_broken_catalog_does_not_break_the_search(tmp_path: Path) -> None:
    from resolve_studio_mcp import catalog

    (tmp_path / "21-aaaaaaaaaaaa.sqlite").write_bytes(b"this is not a database at all, only text" * 50)
    assert catalog.catalog_entries(tmp_path, "a" * 64) == []


def test_menu_items_and_private_names() -> None:
    data = {
        "edit": {
            "File": [
                {"name": "Open Recent Project", "enabled": True, "items": [{"name": "Secret client", "enabled": True}]},
                {"name": "New Project", "enabled": True},
                {"name": "Export", "enabled": False, "submenu_not_read": True},
            ],
            "Mark": [{"name": "Add", "enabled": True, "items": [{"name": "Red", "enabled": False}]}],
        },
        "color": {"File": [{"name": "New Project", "enabled": False}], "DaVinci Resolve": [{"name": "Quit DaVinci Resolve", "enabled": True}]},
    }
    made = more.menus(data, "fileNewProject := Ctrl+N\nresolveQuit := Ctrl+Q\n", "1")
    assert report.problems(made) == [] and "Secret client" not in str(made)
    by = {e["id"].split(":", 1)[1]: e for e in made}
    assert set(by) == {"File > New Project", "Mark > Add > Red", "DaVinci Resolve > Quit DaVinci Resolve"}
    assert [r["executor"] for r in by["File > New Project"]["routes"]] == ["keyboard_command", "menu"] and by["File > New Project"]["page"] == [
        "edit"
    ]
    assert [r["executor"] for r in by["Mark > Add > Red"]["routes"]] == ["menu"] and by["Mark > Add > Red"]["pitfalls"]
    assert "never chooses" in by["DaVinci Resolve > Quit DaVinci Resolve"]["no_route_reason"]


def test_discovery_keeps_only_what_changed() -> None:
    import discover

    a = {"project": {"x": "1", "y": "2"}, "clip": {"Zoom": 1}}
    b = {"project": {"x": "1", "y": "3"}, "clip": {"Zoom": 1}, "timeline": {"new": 5}}
    assert discover.difference(a, b) == [
        {"where": "project", "key": "y", "before": "2", "after": "3"},
        {"where": "timeline", "key": "new", "before": None, "after": 5},
    ]


def test_second_guide_has_its_own_ids() -> None:
    from resolve_studio_mcp.index import CapabilityIndex

    rows = [{"depth": 1, "title": "AI Blemish Removal", "page": 4, "above": ["Photo"]}]
    made = manual.features(rows, CapabilityIndex({}), "1", book="new21", lowest=1)
    assert made[0]["id"] == "ai_feature:new21/p0004/1" and "New Features" in made[0]["doc_ref"] and report.problems(made) == []


def test_chapter_decisions_name_real_tools(specs: dict[str, Any]) -> None:
    import chapters

    d = chapters.decisions()
    assert sorted(d) == list(range(1, 204))
    for number, (can, tool) in d.items():
        assert can in ("yes", "partly", "no", "info"), number
        assert not tool or tool in specs, (number, tool)
        assert (can in ("yes", "partly")) <= bool(tool), number  # a covered chapter names its tool


def test_chapter_decisions_are_only_used_for_their_own_manual(monkeypatch: pytest.MonkeyPatch) -> None:
    import chapters

    rows = [{"depth": 1, "title": "A", "page": 1, "above": []}, {"depth": 2, "title": "Wide Things", "page": 2, "above": ["A", "A"]}]
    assert manual.chapter_numbers(rows) == {}
    monkeypatch.setattr(chapters, "MADE_FOR", (1, 1))
    monkeypatch.setattr(chapters, "decisions", lambda: {1: ("partly", "set_item")})
    from resolve_studio_mcp.index import CapabilityIndex

    one = manual.features(rows, CapabilityIndex({}), "1")[0]
    assert not one["routes"] and "Start with set_item, which does only part" in one["workaround"] and report.problems([one]) == []


def test_only_exact_names_in_the_right_chapter_are_linked() -> None:
    def head(n: int, label: str, chapter: int, depth: int = 2, can: str = "yes") -> dict[str, Any]:
        where = {"source": "t", "chapter": chapter, "can": can, "under": ["a"] * depth}
        return base.entry("feature", f"manual/p{n:04d}/1", label=label, no_route_reason="w", workaround="x", provenance=where)

    route = {"tier": 2, "via": "fusion", "executor": "edit_fusion", "call_template": "c", "risk": "", "verifier": "v"}
    tools = [base.entry(k, n, label=n, routes=[route], provenance={"source": "t"}) for k, n in (("fusion_tool", "Bender 3D"), ("effect", "Box Blur"))]
    heads = [
        head(1, "Bender 3D [3Bn]", 88),
        head(2, "Box Blur (Studio Version Only)", 155),
        head(3, "Bender", 88),  # not the whole name
        head(4, "Box Blur", 88),  # an effect in a chapter about nodes
        head(5, "Box Blur", 40),  # another part of the manual
        head(6, "Box Blur", 155, 3),  # a setting inside an effect
        head(7, "Box Blur", 155, 2, ""),  # another manual than the decisions were made for
    ]
    assert manual.link(heads, tools) == 2 and [bool(h["routes"]) for h in heads] == [True, True] + [False] * 5
    assert report.problems(heads) == []
    guide = [
        base.entry("ai_feature", f"new21/p00{n}/1", label=label, no_route_reason="w", workaround="x", provenance={"source": "t", "can": ""})
        for n, label in ((45, "AI Box Blur"), (46, "AI Box Blurry"), (47, "Box Blur"), (48, "Air Bender 3D"))
    ]
    assert manual.link(guide, tools) == 2 and [bool(h["routes"]) for h in guide] == [True, False, True, False]
    assert guide[0]["provenance"]["same_name_as"] == "effect:Box Blur" and report.problems(guide) == []


def test_a_new_build_borrows_raw_lists_of_an_older_one_but_never_its_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """21.2.1.7 had no menu walk and no sweep yet: the 21.2.0.6 ones stand in, and every entry says 21.2.0.6."""
    import json

    import build
    import results

    inv = tmp_path / ".inventory"
    for version, files in {"21.2.0.6": ["menus.json", "sweep.jsonl"], "21.1.0.3": ["menus.json"], "20.3.2": ["fusion_inputs.json"]}.items():
        (inv / version).mkdir(parents=True)
        for f in files:
            (inv / version / f).write_text("{}" if f.endswith(".json") else "", encoding="utf-8")
    (inv / "21.2.0.6" / "sweep.jsonl").write_text(
        json.dumps({"id": "keyboard_command:play", "result": "verified", "note": "", "on": "2026-12-05"}) + "\n"
    )
    monkeypatch.setattr(build, "ROOT", tmp_path)
    assert build.inventory("21.2.1.7", "menus.json") == (inv / "21.2.0.6" / "menus.json", "21.2.0.6")  # the newest older one
    assert build.inventory("21.2.1.7", "fusion_inputs.json") == (None, "")  # never another major version
    assert build.inventory("21.2.0.6", "menus.json")[1] == "21.2.0.6"
    entries = [{"id": "keyboard_command:play", "status": {}}, {"id": "keyboard_command:stop", "status": {}}]
    assert results.apply(entries, build.sweep_results("21.2.1.7"), "21.2.1.7") == 1
    assert entries[0]["status"]["tested_build"] == "21.2.0.6" and entries[0]["status"]["live_result"] == "verified"
    assert entries[1]["status"] == {"live_result": "untested"}
