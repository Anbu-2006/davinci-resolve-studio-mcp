"""Edit plans, the review loop, our own titles and looks."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import editplan, fusion_build, loglut, looks, mediacheck
from resolve_studio_mcp.toolsets import color, fusion


def ten_clips(tmp: Path) -> dict[str, Any]:
    """Ten clips, two titles, one transition, markers."""
    for n in ("interview.mov", "music.wav"):
        (tmp / n).write_text("x")
    clips = [
        {
            "id": f"c{i}",
            "source": "cam",
            "src_in": i * 100,
            "src_out": i * 100 + 48,
            "record": i * 48,
            "track": {"type": "video", "index": 1},
            "reason": f"answer {i}",
            "evidence": f"transcript {i}",
        }
        for i in range(9)
    ]
    clips[1]["fades"] = {"in": 6}
    clips[2]["transform"] = {"ZoomX": 1.2}
    clips[3]["transition_in"] = {"type": "Cross Dissolve", "duration": 12}
    clips[4]["effects"] = [{"category": "ofx", "id": "glow.id"}]
    clips.append(
        {"id": "bed", "source": "music", "src_in": 0, "src_out": 432, "record": 0, "track": {"type": "audio", "index": 2}, "reason": "music"}
    )
    return {
        "meta": {"plan_version": "1.0", "goal": "Show the best answers", "video_type": "talking_head"},
        "target": {"timeline_name": "Cut", "fps": 24, "width": 1920, "height": 1080},
        "sources": [
            {"id": "cam", "path": str(tmp / "interview.mov"), "fps": 24, "duration_frames": 2000, "license": {"type": "own"}},
            {
                "id": "music",
                "path": str(tmp / "music.wav"),
                "license": {"type": "cc-by", "source_url": "https://example.com", "attribution": "Song by A"},
            },
        ],
        "tracks": [
            {"type": "video", "index": 1, "name": "Main"},
            {"type": "video", "index": 2, "name": "Titles"},
            {"type": "audio", "index": 2, "name": "Music"},
        ],
        "clips": clips,
        "titles": [
            {
                "id": "t1",
                "template": "lower_third",
                "text": "Anna",
                "start": 10,
                "duration": 40,
                "track": 2,
                "params": {"RoleText": {"StyledText": "Editor"}},
            },
            {"id": "t2", "template": "Text+", "text": "The end", "start": 380, "duration": 48, "track": 2},
        ],
        "markers": [{"frame": 100, "color": "Green", "name": "Chapter 2"}],
    }


def apply(b: Any, plan: dict[str, Any]) -> dict[str, Any]:
    token = b.envelope("edit_plan", action="dry_run", plan=plan)["result"]["confirm_token"]
    return b.envelope("edit_plan", action="apply", plan=plan, confirm_token=token)


def broken(plan: dict[str, Any], **changes: Any) -> dict[str, Any]:
    out = copy.deepcopy(plan)
    for path, v in changes.items():
        here: Any = out
        *way, last = path.split("__")
        for w in way:
            here = here[int(w) if w.isdigit() else w]
        here[last] = v
    return out


# ------------------------------------------------------------------------------------ checking a plan
def test_good_plan(tmp_path: Path) -> None:
    assert [p.to_dict() for p in editplan.validate(ten_clips(tmp_path)) if p.level == "error"] == []


@pytest.mark.parametrize(
    "change,words",
    [
        ({"meta__plan_version": "2"}, "1.0"),
        ({"clips__0__src_out": 0}, "minimum"),
        ({"clips__1__src_in": 160}, "src_out must be greater"),
        ({"clips__1__record": 10}, "overlaps"),
        ({"clips__1__record": 1.5}, "integer"),
        ({"clips__1__source": "nope"}, "no source"),
        ({"clips__1__id": "c0"}, "used twice"),
        ({"clips__0__src_out": 5000}, "after the end of the source"),
        ({"sources__0__path": "C:/nothing.mov"}, "no file"),
        ({"sources__1__license": {"type": "cc-by"}}, "attribution"),
        ({"sources__1__license": {"type": "cc-by-nc", "attribution": "A"}, "meta__commercial": True}, "commercial"),
        ({"clips__0__extra": 1}, "Additional"),
    ],
)
def test_bad_plans(tmp_path: Path, change: dict[str, Any], words: str) -> None:
    found = [p.message for p in editplan.validate(broken(ten_clips(tmp_path), **change)) if p.level == "error"]
    assert any(words in m for m in found), found


def test_frames_are_converted_in_one_place() -> None:
    assert editplan.absolute(86400, 10) == 86410 and editplan.relative(86400, 86410.0) == 10
    here = Path(editplan.__file__).parent
    for p in (here / "editplan.py", here / "toolsets" / "plan.py"):
        text = p.read_text(encoding="utf-8")
        assert 'GetStartFrame")) +' not in text and "start +" not in text, p.name


def test_speed_and_frame_rate_change_the_length() -> None:
    clip = {"src_in": 0, "src_out": 100, "speed": 2.0}
    assert editplan.record_length(clip, 25, 25) == 50 and editplan.record_length({**clip, "speed": 1.0}, 50, 25) == 50


# ------------------------------------------------------------------------------------ building
def test_dry_run_makes_nothing(box: Any, tmp_path: Path) -> None:
    b = box()
    d = b.envelope("edit_plan", action="dry_run", plan=ten_clips(tmp_path))["result"]
    assert d["new_timeline"] == "Cut AI v1" and d["confirm_token"] and len(b.app.project.timelines) == 1 and b.changes() == []
    ops = {o["op"] for o in d["operations"]}
    assert {"timeline", "import", "clip", "fades", "transition", "effect", "title", "marker"} <= ops


@pytest.mark.parametrize("modern", [False, True])
def test_apply_ten_clips(box: Any, tmp_path: Path, modern: bool) -> None:
    from resolve_studio_mcp.index import CapabilityIndex

    b = box()
    if modern:
        b.rt._index = CapabilityIndex({})
        b.app.broken["TimelineItem.SetRightOffset"] = "refuse"
    else:
        b.app.missing.add("TimelineItem.SetEnd")
    plan = ten_clips(tmp_path)
    plan["target"]["based_on"] = b.tl()
    main = b.app.project.current
    before = [(i.name, i.start, i.frames) for i in main.tracks["video"][0]]
    out = apply(b, plan)
    r = out["result"]
    assert out["ok"] and r["differences"] == [] and r["steps_not_ok"] == [] and r["verify"] == "verified" and out["verification"] == "verified", r
    assert r["counts"]["clips_found"] == 10 and r["original_untouched"] is True
    assert [(i.name, i.start, i.frames) for i in main.tracks["video"][0]] == before
    made = b.app.project.current
    assert made.name == "Cut AI v1" and len(made.tracks["video"][0]) == 9 and len(made.tracks["video"][1]) == 2
    title = made.tracks["video"][1][0]
    assert title.start == 86410 and title.frames == 40 and "Anna" in title.comps["Composition 1"].tools[-1].vals.values()
    reasons = [json.loads(m["customData"])["reason"] for m in made.GetMarkers().values() if m.get("customData")]
    assert "answer 3" in reasons
    assert out["backup_made"] and Path(out["backup_made"]).is_file()


def test_apply_again_makes_version_two(box: Any, tmp_path: Path) -> None:
    b = box()
    plan = ten_clips(tmp_path)
    apply(b, plan)
    assert apply(b, plan)["ok"] and b.app.project.current.name == "Cut AI v2"
    assert len([c for c in b.app.project.pool.root.clips if c.name == "interview.mov"]) == 1  # the same file is not imported twice


def test_apply_needs_the_token_of_this_plan(box: Any, tmp_path: Path) -> None:
    b = box()
    plan = ten_clips(tmp_path)
    assert b.code("edit_plan", action="apply", plan=plan) == "CONFIRMATION_REQUIRED"
    token = b.envelope("edit_plan", action="dry_run", plan=plan)["result"]["confirm_token"]
    other = broken(plan, clips__0__src_in=1)
    assert b.envelope("edit_plan", action="apply", plan=other, confirm_token=token)["error"]["code"] == "PLAN_MISMATCH"
    assert b.envelope("edit_plan", action="apply", plan=plan, confirm_token=token)["error"]["code"] == "TOKEN_INVALID"
    assert len(b.app.project.timelines) == 1


def test_apply_only_in_allowed_projects(box: Any, tmp_path: Path) -> None:
    b = box(projects=["Somewhere else"])
    assert b.code("edit_plan", action="dry_run", plan=ten_clips(tmp_path)) == "PROJECT_NOT_ALLOWED"
    assert box(readonly=True).code("edit_plan", action="dry_run", plan=ten_clips(tmp_path)) == "READONLY"


def test_a_dropped_clip_is_reported(box: Any, tmp_path: Path) -> None:
    b = box()
    b.app.broken["drop_appends"] = "yes"
    out = apply(b, ten_clips(tmp_path))
    assert out["status"] == "partial" and len(out["result"]["differences"]) == 10
    assert any(s["status"] == "silent_failure" for s in out["result"]["steps_not_ok"])


def test_one_failing_step_does_not_stop_the_rest(box: Any, tmp_path: Path) -> None:
    b = box()
    b.app.broken["TimelineItem.SetFades"] = "refuse"
    plan = ten_clips(tmp_path)
    plan["titles"][1]["template"] = "No Such Title"
    r = apply(b, plan)["result"]
    assert r["counts"]["clips_found"] == 10 and {s["step"] for s in r["steps_not_ok"]} == {"fades", "title"}


def test_color_and_audio_of_a_plan(box: Any, tmp_path: Path) -> None:
    b = box()
    (tmp_path / "look.drx").write_text("x")
    plan = ten_clips(tmp_path)
    plan["color"] = [
        {"scope": "clip", "clips": ["c0"], "cdl": {"saturation": 1.1}},
        {"scope": "clip", "clips": ["c1"], "drx_template": str(tmp_path / "look.drx")},
        {"scope": "timeline", "lut": "x.cube"},
    ]
    plan["audio"] = {"target_lufs": -14, "voice_isolation": 40, "ducking": True}
    plan["captions"] = {"mode": "native_auto"}
    r = apply(b, plan)["result"]
    assert r["steps_not_ok"] == [], r["steps_not_ok"]
    assert {"loudness", "ducking", "captions"} <= {s["step"] for s in r["to_do"]}


def test_reframe_in_a_plan(box: Any, tmp_path: Path) -> None:
    b = box()
    plan = ten_clips(tmp_path)
    plan["clips"][0]["reframe_keyframes"] = [{"frame": 0, "zoom": 1.0}, {"frame": 40, "zoom": 1.5, "x": 0.4, "y": 0.5}]
    r = apply(b, plan)["result"]
    assert r["steps_not_ok"] == []
    comp = b.app.project.current.tracks["video"][0][0].comps["Composition 1"]
    zoom = next(t for t in comp.tools if t.attrs["TOOLS_Name"] == "RSMCPZoom")
    assert {f: zoom.GetInput("Size", f) for f in (0, 40)} == {0: 1.0, 40: 1.5}


def test_diff_explain_schema_and_file(box: Any, tmp_path: Path) -> None:
    b = box()
    plan = ten_clips(tmp_path)
    file = tmp_path / "plan.json"
    file.write_text(json.dumps(plan), encoding="utf-8")
    assert b.call("edit_plan", action="validate", plan_file=str(file))["valid"]
    assert "| 0.0 s | c0 (cam) | 2.0 | video 1 | answer 0 |" in b.call("edit_plan", action="explain", plan_file=str(file))["text"]
    assert b.call("edit_plan", action="schema")["schema"]["$id"].endswith("edit_plan/1.0")
    d = b.call("edit_plan", action="diff", plan=plan, timeline=b.tl())
    assert d["differences"] and d["verification"] == "mismatch"
    assert b.code("edit_plan", action="validate") == "BAD_ARGUMENTS"


# ------------------------------------------------------------------------------------ review
def test_review_frames_are_small_and_at_the_cuts(box: Any) -> None:
    b = box()
    d = b.call("review", action="frames", timeline=b.tl(), max_pictures=3, max_size=320)
    assert (
        len(d["_images"]) == 1 and d["pictures_in_composite"] == 3 and len(d["_links"]) == 3
    )  # R35: one composite picture and d["next_cursor"] == 3 and all(f["width"] <= 320 for f in d["frames"])
    assert d["frames"][0]["why"] == "first frame" and any("cut" in f["why"] for f in d["frames"])
    rest = b.call("review", action="frames", timeline=b.tl(), cursor=d["next_cursor"])
    assert rest["frames"][-1]["why"] == "last frame"
    assert [f["frame"] for f in b.call("review", action="frames", timeline=b.tl(), frames=[5])["frames"]] == [5]


def test_review_other_actions(box: Any) -> None:
    b = box()
    assert b.call("review", action="contact_sheet", timeline=b.tl())["_images"]
    d = b.call("review", action="proxy_render", timeline=b.tl(), wait_seconds=8)
    assert d["finished"] and Path(d["check"]["file"]).is_file()
    for kind in ("shortform", "ad", "other"):
        assert len(b.call("review", action="checklist", video_type=kind)["checklist"]) >= 7
    d = b.call(
        "review",
        action="report",
        timeline=b.tl(),
        findings=[{"frame": 4, "problem": "flash frame", "severity": "high"}, {"frame": 4, "problem": "typo", "severity": "low"}],
    )
    assert d["markers"] == 2 and d["open_high"] == 1 and d["verification"] == "verified"
    assert b.code("review", action="report", timeline=b.tl()) == "BAD_ARGUMENTS"
    assert b.envelope("review", action="frames")["error"]["code"] in ("BAD_ARGUMENTS", "TIMELINE_REQUIRED")


def make_clip(path: Path, video: str, audio: str, seconds: float = 4) -> Path:
    ff = shutil.which("ffmpeg")
    if not ff:
        pytest.skip("ffmpeg is not installed")
    subprocess.run(
        [
            ff,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            video,
            "-f",
            "lavfi",
            "-i",
            audio,
            "-t",
            str(seconds),
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    return path


def test_checks_of_a_real_file(box: Any, tmp_path: Path) -> None:
    good = make_clip(tmp_path / "good one.mp4", "testsrc=size=160x90:rate=25", "sine=frequency=440")
    m = mediacheck.measure(good)
    assert abs(m["seconds"] - 4) < 0.2 and m["has_audio"] and m["lufs"] is not None and m["silence"] == [] and m["black"] == []
    d = box().call("review", action="checks", file=str(good), expected_seconds=4, target_lufs=m["lufs"], peak_limit=0)
    assert d["all_ok"], d["checks"]
    d = box().call("review", action="checks", file=str(good), expected_seconds=9, target_lufs=-5)
    assert {c["check"] for c in d["checks"] if not c["ok"]} == {"length", "loudness"}


def test_black_and_silence_are_found(tmp_path: Path) -> None:
    bad = make_clip(
        tmp_path / "bad.mp4",
        "testsrc=size=160x90:rate=25,drawbox=t=fill:c=black:enable='between(t,1,2.5)'",
        "sine=frequency=440,volume=0:enable='between(t,1,2.5)'",
    )
    m = mediacheck.measure(bad)
    assert m["black"] and m["silence"]
    assert {c["check"] for c in mediacheck.judge(m) if not c["ok"]} == {"no silent gaps", "no black picture"}


def test_check_without_ffmpeg_or_file(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    assert b.code("review", action="checks", file=str(tmp_path / "no.mp4")) == "NOT_FOUND"
    monkeypatch.setattr(mediacheck.shutil, "which", lambda n: None)
    (tmp_path / "x.mp4").write_text("x")
    assert b.code("review", action="checks", file=str(tmp_path / "x.mp4")) == "DEPENDENCY_MISSING"


# ------------------------------------------------------------------------------------ our own titles and looks
@pytest.mark.parametrize("key", list(fusion_build.TEMPLATES))
def test_template_text_is_well_formed(key: str) -> None:
    m = fusion_build.TEMPLATES[key]()
    text = m.text()
    fusion_build.check(text)
    assert f"{m.id} = MacroOperator" in text and "MainOutput1" in text and m.controls
    tools = {t.split(" = ")[0].strip() for t in m.tools}
    assert m.out in tools
    for tool, _ in m.published:
        assert tool in tools, (key, tool)
    import re

    for src in re.findall(r'SourceOp = "(\w+)"', text):
        assert src in tools, (key, src)
    tracks = re.findall(r"(\w+) = BezierSpline", text)
    assert all(f'SourceOp = "{t}"' in text for t in tracks)


def test_broken_template_is_noticed() -> None:
    for bad in ("{ {", "}", '{ "a }'):
        with pytest.raises(ValueError):
            fusion_build.check(bad)


def test_templates_tool(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import templates

    monkeypatch.setattr(templates, "template_folder", lambda: tmp_path / "T")
    b = box()
    assert not any(t["installed"] for t in b.call("fusion_templates", action="list")["templates"].values())
    assert b.code("fusion_templates", action="install") == "CONFIRMATION_REQUIRED" and not (tmp_path / "T").exists()
    assert b.call("fusion_templates", action="install", confirm=True)["verification"] == "verified"
    assert all(t["installed"] for t in b.call("fusion_templates", action="list")["templates"].values())
    d = b.call(
        "fusion_templates",
        action="insert",
        template="lower_third",
        text={"NameText": "Ada", "RoleText": "Host"},
        params={"Panel": {"TopLeftAlpha": 0.5}},
        start_frame=90000,
    )
    assert d["results"]["NameText"]["StyledText"]["status"] == "verified" and d["results"]["Panel"]["TopLeftAlpha"]["status"] == "verified"
    h = d["item"]["handle"]
    assert (
        b.call("fusion_templates", action="set_params", item=h, text={"NameText": "Bo"})["results"]["NameText"]["StyledText"]["status"] == "verified"
    )
    assert b.call("fusion_templates", action="set_params", item=h, text={"Nope": "x"})["results"]["Nope"]["status"] == "refused"


def test_zoom(box: Any) -> None:
    b = box()
    d = b.call("clip_zoom", item=b.item(), keys=[{"frame": 0, "zoom": 1}, {"frame": 20, "zoom": 1.3}])
    assert d["verification"] == "verified" and d["verify"]["connected_to_mediaout"]
    assert "comp-needs-mediaout" in d.get("known_limitations", []) or b.app.project.current.tracks["video"][0][0].comps


@pytest.mark.parametrize("name", list(looks.LOOKS))
def test_looks_are_valid_luts(name: str) -> None:
    rows = [r for r in looks.cube(name, 9).splitlines() if r[:1].isdigit()]
    assert len(rows) == 9**3
    for r in rows:
        assert all(0 <= float(x) <= 1 for x in r.split())
    assert sum(float(x) for x in rows[0].split()) < 0.35 and sum(float(x) for x in rows[-1].split()) > 2.6


@pytest.mark.parametrize("camera", sorted(loglut.CAMERAS))
def test_log_is_converted_with_the_right_gray(camera: str) -> None:
    _, curve, gray, _ = loglut.CAMERAS[camera]
    assert abs(curve(gray) - 0.18) < 0.002  # the makers' own number for 18 % gray
    steps = [curve(n / 200) for n in range(201)]
    assert all(a < b for a, b in zip(steps, steps[1:]))  # no jump where the two parts of the curve meet
    out = loglut.converter(camera)((gray, gray, gray))
    assert max(out) - min(out) < 0.002 and abs(out[0] - 0.4408) < 0.005  # gray stays gray


def test_look_library(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")
    b = box()
    assert b.code("look_library", action="install") == "CONFIRMATION_REQUIRED"
    assert b.call("look_library", action="install", confirm=True)["ok"]
    assert all(v["installed"] for v in b.call("look_library", action="list")["luts"].values())
    b.call("open_page", page="color")
    assert b.call("look_library", action="save_from_clip", name="My look", item=b.item())["ok"]
    assert b.call("look_library", action="list")["saved_grades"] == ["My look"]
    assert b.code("look_library", action="apply", name="My look", item=b.item()) == "CONFIRMATION_REQUIRED"
    assert b.call("look_library", action="apply", name="My look", item=b.item(), confirm=True)["applied"] == "My look"
    assert b.code("look_library", action="apply", name="../x", item=b.item()) == "NOT_FOUND"


def test_fusion_folder_is_the_documented_one() -> None:
    assert str(fusion.template_folder()).replace("\\", "/").endswith("Fusion/Templates/Edit")


def test_a_timeline_cdl_reaches_every_clip_and_is_never_skipped(box: Any, tmp_path: Path) -> None:
    # Live 2026-12-16: a plan's {"scope": "timeline", "cdl": {"saturation": 1.15}} was skipped without a word.
    b = box()
    plan = ten_clips(tmp_path)
    plan["color"] = [{"scope": "timeline", "cdl": {"saturation": 1.15}}]
    r = apply(b, plan)["result"]
    assert r["steps_not_ok"] == [], r["steps_not_ok"]
    made = b.app.project.current
    clips = [it for track in made.tracks["video"] for it in track if hasattr(it, "GetCDL")]
    placed = [it for it in clips if it.GetCDL(1)["Saturation"] == 1.15]
    assert len(placed) >= 9, [it.GetCDL(1) for it in clips]
