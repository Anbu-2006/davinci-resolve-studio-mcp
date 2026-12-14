"""Phase 5.9: the critic. On the generated bad timeline (testmedia bad_timeline: 16:9 frame for vertical footage, uncut, looping
Tamil captions, nothing added) it must FAIL and name all four problems; a decent edit scores higher. The rubric is written first."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import critique

from .test_guards import LOOPING_TAMIL


def bad_timeline(b: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import checks

    from .fake_resolve import Graph

    f = tmp_path / "RSMCP_vertical_hlg_A.mov"
    f.write_text("x")
    tl = b.app.project.current
    tl.settings.update({"timelineResolutionWidth": "1920", "timelineResolutionHeight": "1080", "timelineFrameRate": 30.0})
    lane = tl.tracks["video"][0]
    del lane[1:]  # one uncut clip of 150 s
    lane[0].frames = 150 * 30
    lane[0].clip.props.update({"File Path": str(f), "Resolution": "1080x1920"})
    lane[0].comps.clear()  # no Fusion work on it
    for a in tl.tracks["audio"]:
        a.clear()  # only the camera sound: no music, no effects
    monkeypatch.setattr(checks, "probe", lambda p: {"video": {"width": 640, "height": 360, "rotation": -90, "fps": 29.97}})
    monkeypatch.setattr(Graph, "GetNumNodes", lambda self: 1)  # the default node only: not graded


def test_the_bad_timeline_fails_and_names_all_four_problems(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    bad_timeline(b, tmp_path, monkeypatch)
    rub = b.call("critique_edit", timeline=b.tl(), action="rubric", video_type="shortform", target_seconds=40, tolerance_seconds=5, captions="file")
    assert rub["ok"] and rub["rubric"]["sha256"] and {h["id"] for h in rub["rubric"]["hard"]} >= {"format", "length", "captions"}
    srt = tmp_path / "RSMCP_captions_ta_loops.srt"
    srt.write_text(LOOPING_TAMIL, encoding="utf-8")
    out = b.call("critique_edit", timeline=b.tl(), video_type="shortform", target_seconds=40, tolerance_seconds=5, captions="file",
                 captions_file=str(srt), language="ta")  # fmt: skip
    assert out["ok"] and out["verdict"]["done"] is False and out["rubric"]["output_blind"] is True, out
    assert {"format", "length", "captions"} <= set(out["hard_failed"])  # pillarbox, uncut, looping subtitles
    rows = {r["id"]: r for r in out["criteria"]}
    assert any("fill" in e or "pillarbox" in e.lower() for e in rows["format"]["evidence"])
    assert {k: rows[k]["points"] for k in ("titles", "motion", "grade", "sound")} == dict.fromkeys(("titles", "motion", "grade", "sound"), 0), (
        rows
    )  # nothing added
    assert out["score"] <= critique.HARD_CAP and len(out["weakest"]) == 3 and out["weakest"][0]["at"].startswith("00:00:")
    assert out["pacing"]["cuts"] == 0 and out["pacing"]["longest_s"] == 150


def test_a_changed_rubric_is_refused(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    bad_timeline(b, tmp_path, monkeypatch)
    rub = b.call("critique_edit", timeline=b.tl(), action="rubric")
    f = Path(rub["file"])
    data = json.loads(f.read_text(encoding="utf-8"))
    data["soft"][0]["band"] = [0, 1000]  # loosened after the edit was seen
    f.write_text(json.dumps(data), encoding="utf-8")
    assert b.code("critique_edit", timeline=b.tl()) == "GATE_FAILED"


def test_a_decent_edit_scores_higher_but_is_not_done_without_a_render(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    tl.settings.update({"timelineFrameRate": 24.0})
    out = b.call("critique_edit", timeline=b.tl(), action="critique", video_type="other")
    assert out["ok"] and out["rubric"]["output_blind"] is False  # no rubric written first: said plainly
    rows = {r["id"]: r for r in out["criteria"]}
    assert rows["render"]["pass"] is None and "no evidence pack" in out["verdict"]["why"]
    assert rows["grade"]["points"] == 10 and out["pacing"]["cuts"] == 1


def test_pacing_numbers() -> None:
    p = critique.pacing([2.0, 4.0, 5.0, 12.0], 14.0, words=[(3.9, 4.3)], beats=[2.0, 5.02], fps=30)
    assert p["cuts"] == 4 and p["longest_s"] == 7.0 and p["longest_at_s"] == 5.0
    assert p["cuts_mid_word"] == 0.25 and p["cuts_on_beat"] == 0.5
    assert p["cuts_per_minute"] == round(4 / (14 / 60), 1)
