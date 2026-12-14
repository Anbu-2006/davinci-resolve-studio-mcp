"""Phase 3: the edit file (validate, plan, apply, incremental apply, export round trip, the licence rule), on the fake Resolve."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import cards, editfile


def reel(tmp: Path) -> dict[str, Any]:
    """The example of the build prompt (3.1), on generated stand-in files."""
    for n in ("RSMCP_walk.mov", "RSMCP_song.wav"):
        (tmp / n).write_text("x")
    return {
        "version": 1,
        "timeline": {"name": "RSMCP Reel", "width": 1080, "height": 1920, "fps": 30, "safe": "reels"},
        "media": {
            "walk": {"path": str(tmp / "RSMCP_walk.mov"), "fps": 30},
            "song": {"path": str(tmp / "RSMCP_song.wav"), "licence": "unlicensed_private"},
        },
        "tracks": {"video": ["main", "broll", "graphics"], "audio": ["voice", "music"]},
        "clips": [
            {"id": "c1", "media": "walk", "src": "00:00:12:10-00:00:14:20", "track": "main", "at": 0, "zoom": {"keys": [[0, 1.0], ["12f", 1.12]]}},
            {"id": "c2", "media": "walk", "src": "31s-33.5s", "after": "c1", "transition_in": {"kind": "dissolve", "frames": 8}},
            {"id": "c3", "media": "walk", "src": [1200, 1290], "after": "c2"},
            {"id": "bed", "media": "song", "src": "81.5s-90s", "track": "music", "at": 0},
        ],
        "titles": [{"id": "hook", "text": "Dream Wardrobe Tour", "template": "title_card", "track": "graphics", "at": 0, "dur": "2s"}],
        "markers": [{"at": "c2", "name": "second shot"}],
        "audio": {"master": {"lufs": -14, "true_peak": -1}, "music": {"media": "song", "duck_under": "voice"}},
        "deliver": [
            {"name": "RSMCP_reel_with_song", "preset": "reels_h264", "private": True},
            {"name": "RSMCP_reel_no_music", "preset": "reels_h264", "mute": ["music"]},
        ],
    }


def test_times_in_every_form() -> None:
    assert editfile.frames(12, 30) == 12 and editfile.frames("12f", 30) == 12 and editfile.frames("2s", 30) == 60
    assert editfile.frames("00:00:01:10", 30) == 40 and editfile.frames("00:00:01;10", 29.97) == 40
    anchors = {"c2": (100, 160)}
    assert editfile.frames("c2", 30, anchors) == 100 and editfile.frames("c2.end", 30, anchors) == 160
    assert editfile.frames("c2.start-4f", 30, anchors) == 96 and editfile.frames("c2+15f", 30, anchors) == 115
    assert editfile.span("81.5s-121.5s", 30) == (2445, 3645)
    with pytest.raises(ValueError):
        editfile.frames("soon", 30)


def test_validate_checks_and_points_at_the_place(tmp_path: Path) -> None:
    spec = reel(tmp_path)
    comp, problems = editfile.validate(spec)
    assert [p.to_dict() for p in problems if p.level == "error"] == [], problems
    assert comp.items["c2"]["record"] == comp.items["c1"]["length"]  # 'after' puts it right behind c1
    assert {f["block"] for f in comp.follow_up} == {"audio.music.duck_under"}
    bad = copy.deepcopy(spec)
    bad["clips"][1]["src"] = "later"
    bad["clips"][0]["speed"] = {"ramp": [[0, 1.0], [10, 3.0]]}
    _, problems = editfile.validate(bad)
    where = {p.where: p for p in problems}
    assert "clips[1] (c2)" in where and "not a range" in where["clips[1] (c2)"].message
    assert "by hand" in where["clips[0] (c1)"].fix  # a speed ramp is a hand step, said plainly
    assert cards.find("edit.speed")["hand_off_text"] in where["clips[0] (c1)"].fix  # the card supplies the words
    assert "earlier item" in where["clips[2] (c3)"].message  # c3 comes after the broken c2: said plainly too
    wide = copy.deepcopy(spec)
    wide["timeline"].update(width=1920, height=1080)
    assert any("vertical" in p.message for p in editfile.validate(wide)[1])
    assert editfile.validate({"version": 2})[1]  # the schema runs first


def test_the_song_rule_private_renders_and_a_version_without_it(tmp_path: Path) -> None:
    spec = reel(tmp_path)
    no_private = copy.deepcopy(spec)
    no_private["deliver"][0]["private"] = False
    assert any("must be private" in p.message for p in editfile.validate(no_private)[1])
    no_clean = copy.deepcopy(spec)
    no_clean["deliver"] = no_clean["deliver"][:1]
    assert any("without the unlicensed_private" in p.message for p in editfile.validate(no_clean)[1])
    none = copy.deepcopy(spec)
    none.pop("deliver")
    assert any(p.where == "deliver" for p in editfile.validate(none)[1])


def ef(b: Any, **kw: Any) -> dict[str, Any]:
    """edit_file has its own plan -> confirm_token step (like edit_plan): call it straight."""
    d = b.envelope("edit_file", **kw)
    return {"ok": d["ok"], **(d.get("result") or {}), **({"error": d["error"]} if d.get("error") else {}), "_images": d.get("_images", [])}


def plan_and_apply(b: Any, spec: dict[str, Any], timeline: str = "", **kw: Any) -> dict[str, Any]:
    plan = ef(b, action="plan", spec=spec, timeline=timeline, **kw)
    assert plan["ok"], plan
    if not plan["confirm_token"]:
        return {"plan": plan}
    done = ef(b, action="apply", spec=spec, timeline=timeline, confirm_token=plan["confirm_token"], **kw)
    assert done["ok"], done
    return {"plan": plan, **done, "timeline": done["timeline"]["handle"] if isinstance(done["timeline"], dict) else done["timeline"]}


def test_apply_then_change_three_lines_changes_only_those(box: Any, tmp_path: Path) -> None:
    b = box()
    spec = reel(tmp_path)
    first = plan_and_apply(b, spec)
    assert first["verify"] == "verified", first
    assert first["plan"]["new_timeline"] == "RSMCP Reel AI v1" and len(first["plan"]["operations"]) == 7
    tl = first["timeline"]
    made = b.app.project.current
    before = {i.GetUniqueId() for t in made.tracks["video"] for i in t}
    changed = copy.deepcopy(spec)
    changed["titles"][0]["text"] = "Wardrobe Tour"  # line 1
    changed["clips"][2]["src"] = [1300, 1360]  # line 2
    changed["markers"][0]["name"] = "the second shot"  # line 3
    again = plan_and_apply(b, changed, timeline=tl)
    ops = again["plan"]["operations"]
    assert {o["op"] for o in ops} == {"change"} and sorted(o["id"] for o in ops) == ["c3", "hook", "marker@70"]  # c2 starts at 70
    assert again["plan"]["unchanged"] == 4 and again["verify"] == "verified", again
    after = {i.GetUniqueId() for t in b.app.project.current.tracks["video"] for i in t}
    kept = before & after
    assert len(kept) == len(before) - 2  # c3 and the title were remade; c1, c2 stay the same items
    assert plan_and_apply(b, changed, timeline=tl)["plan"]["operations"] == []  # a third apply: nothing to do


def test_removing_an_item_removes_only_it(box: Any, tmp_path: Path) -> None:
    b = box()
    spec = reel(tmp_path)
    tl = plan_and_apply(b, spec)["timeline"]
    shorter = copy.deepcopy(spec)
    shorter["clips"] = [c for c in shorter["clips"] if c["id"] != "c3"]
    out = plan_and_apply(b, shorter, timeline=tl)
    assert [(o["op"], o["id"]) for o in out["plan"]["operations"]] == [("remove", "c3")] and out["removed_items"] >= 1


def test_only_an_edit_file_timeline_is_changed(box: Any, tmp_path: Path) -> None:
    b = box()
    res = ef(b, action="plan", spec=reel(tmp_path), timeline=b.tl())
    assert not res["ok"] and "not made from an edit file" in res["error"]["message"]


def test_apply_needs_the_token_of_this_file(box: Any, tmp_path: Path) -> None:
    b = box()
    spec = reel(tmp_path)
    token = ef(b, action="plan", spec=spec)["confirm_token"]
    other = copy.deepcopy(spec)
    other["titles"][0]["text"] = "Something else"
    assert ef(b, action="apply", spec=other, confirm_token=token)["error"]["code"] in ("PLAN_MISMATCH", "CONFIRMATION_REQUIRED")


def test_export_round_trip(box: Any, tmp_path: Path) -> None:
    b = box()
    spec = reel(tmp_path)
    spec.pop("markers")
    tl = plan_and_apply(b, spec)["timeline"]
    one = ef(b, action="export", timeline=tl)["file"]
    again = plan_and_apply(b, editfile.parse(one))  # apply the export on a new copy
    two = ef(b, action="export", timeline=again["timeline"])["file"]
    assert editfile.parse(one) == editfile.parse(two)
    assert "c1" in one and "hook" in one


def test_a_file_from_the_work_root(box: Any, tmp_path: Path) -> None:
    b = box()
    work = tmp_path / "work"
    (work / "edits").mkdir(parents=True)
    b.rt.config.work_root = work
    (work / "edits" / "reel.yaml").write_text(editfile.dump(reel(tmp_path)), encoding="utf-8")
    res = ef(b, action="validate", file="work:edits/reel.yaml")
    assert res["ok"] and res["valid"], res
    (work / "edits" / "broken.yaml").write_text("version: 1\nclips: [\n", encoding="utf-8")
    bad = ef(b, action="validate", file="work:edits/broken.yaml")
    assert not bad["ok"] and "line" in bad["error"]["message"]


def test_preview_is_one_picture(box: Any, tmp_path: Path) -> None:
    b = box()
    tl = plan_and_apply(b, reel(tmp_path))["timeline"]
    d = ef(b, action="preview", timeline=tl, kind="cuts")
    assert d["ok"] and len(d["_images"]) == 1, {k: v for k, v in d.items() if k != "_images"}
    assert ef(b, action="preview", timeline=tl, kind="audio")["next"]["tool"] == "audio_view"


def test_schema_and_validate_actions(box: Any, tmp_path: Path) -> None:
    b = box()
    assert ef(b, action="schema")["schema"]["properties"]["version"] == {"const": 1}
    assert ef(b, action="validate", spec=reel(tmp_path))["valid"] is True
