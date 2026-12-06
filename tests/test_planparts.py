"""Pieces for edit plans: cuts, captions, cuts on the beat, reframing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import editplan
from resolve_studio_mcp.toolsets import planparts as pp


def test_srt() -> None:
    rows = pp.parse_srt("1\n00:00:01,000 --> 00:00:02,500\nHello <i>you</i>\nthere\n\n2\r\n00:01:00.25 --> 00:01:01.000\r\nBye\r\n")
    assert rows[0] == {"start": 1.0, "end": 2.5, "text": "Hello you there"} and rows[1]["start"] == 60.025 and rows[1]["text"] == "Bye"


def test_captions_never_overlap_and_break_at_pauses() -> None:
    words = [
        {"start": n * 0.4, "end": n * 0.4 + 0.3, "text": t}
        for n, t in enumerate(["This", "is", "the", "first", "one.", "And", "now", "the", "second", "part"])
    ]
    words += [{"start": 9, "end": 9.5, "text": "later"}]
    out = pp.captions(words, 25, 4, 28)
    assert [x["text"] for x in out] == ["This is the first", "one.", "And now the second", "part", "later"]
    for a, b in zip(out, out[1:]):
        assert a["start"] + a["duration"] <= b["start"]


@pytest.mark.parametrize("remove,expected", [
    ([], [(0.0, 10)]),
    ([{"start": 4, "end": 6}], [(0.0, 4.1), (5.9, 10)]),
    ([{"start": 0, "end": 1}, {"start": 9, "end": 10}], [(0.9, 9.1)]),
    ([{"start": 4, "end": 6}, {"start": 5, "end": 7}], [(0.0, 4.1), (6.9, 10)]),
    ([{"start": 4, "end": 4.15}], [(0.0, 10)]),
])  # fmt: skip
def test_what_stays(remove: list[dict[str, float]], expected: list[tuple[float, float]]) -> None:
    assert [(round(a, 3), round(b, 3)) for a, b in pp.keep_ranges(10, remove, 0.1, 0.3)] == expected


def test_cuts_make_a_valid_plan(box: Any, tmp_path: Path) -> None:
    f = tmp_path / "silence.json"
    f.write_text(json.dumps({"seconds": 20, "silence": [{"from": 3, "to": 5}, {"from": 9, "to": 12}]}), encoding="utf-8")
    (tmp_path / "talk.mov").write_text("x")
    b = box()
    d = b.call("plan_parts", action="cuts", analysis_file=str(f), fps=25, source_fps=50)
    assert d["count"] == 3 and d["seconds_after"] < d["seconds_before"]
    plan = {"meta": {"plan_version": "1.0", "goal": "g", "video_type": "talking_head"}, "target": {"timeline_name": "T", "fps": 25, "width": 1080, "height": 1920},
            "sources": [{"id": "a", "path": str(tmp_path / "talk.mov"), "fps": 50, "duration_frames": 1000, "license": {"type": "own"}}], "clips": d["clips"]}  # fmt: skip
    assert [p.to_dict() for p in editplan.validate(plan)] == []
    ends = [c["record"] + n for c, n in zip(plan["clips"], editplan.lengths(plan).values())]
    assert [c["record"] for c in plan["clips"][1:]] == ends[:-1]  # no holes


def test_other_parts(box: Any, tmp_path: Path) -> None:
    b = box()
    srt = tmp_path / "a.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello there\n", encoding="utf-8")
    d = b.call("plan_parts", action="captions", analysis_file=str(srt), fps=24)
    assert d["titles"][0] == {"template": "word_caption", "track": 2, "start": 0, "duration": 24, "text": "Hello there"}
    beats = tmp_path / "beats.json"
    beats.write_text(json.dumps({"beats": [0.5 * n for n in range(17)]}), encoding="utf-8")
    d = b.call(
        "plan_parts",
        action="beat_cuts",
        analysis_file=str(beats),
        fps=24,
        sources=[{"source": "x", "src_in": 0}, {"source": "y", "src_in": 100, "src_fps": 48}],
    )
    assert d["count"] == 4 and [c["record"] for c in d["clips"]] == [0, 48, 96, 144] and d["clips"][1]["src_out"] == 196
    faces = tmp_path / "faces.json"
    faces.write_text(
        json.dumps(
            {
                "samples": [
                    {"t": 0, "faces": [{"x": 0.7, "y": 0.2, "w": 0.1, "h": 0.2}]},
                    {"t": 1, "faces": []},
                    {"t": 2, "faces": [{"x": 0.1, "y": 0.2, "w": 0.1, "h": 0.2}]},
                ]
            }
        )
    )
    keys = b.call("plan_parts", action="reframe", analysis_file=str(faces), fps=25)["reframe_keyframes"]
    assert [k["frame"] for k in keys] == [0, 50] and keys[0]["x"] < 0.5 < keys[1]["x"] and keys[0]["zoom"] == 1.0
    assert max(abs(k["x"] - 0.5) for k in keys) <= 0.5 - (9 / 16) / (16 / 9) / 2 + 0.001  # the picture always fills the frame
    assert b.code("plan_parts", action="reframe", analysis_file=str(beats), fps=25) == "BAD_ARGUMENTS"
    assert b.code("plan_parts", action="cuts", analysis_file="C:/none.json", fps=25) == "NOT_FOUND"


def test_subtitle_files_are_never_placed(box: Any) -> None:
    b = box()
    srt = next(c for c in b.app.project.pool.root.clips if c.name == "words.srt")
    assert b.code("append_clips", clips=[{"clip": f"mpi:{srt.uid}"}]) == "KNOWN_CRASH"


def test_captions_from_a_looping_transcript_are_refused(box: Any, tmp_path: Path) -> None:
    """0.2 b: garbage captions (loops, a word again and again) never reach a plan; the error lists the bad lines."""
    from .test_guards import CLEAN_TAMIL, LOOPING_TAMIL

    b = box()
    bad, good = tmp_path / "RSMCP_loops_ta.srt", tmp_path / "RSMCP_clean_ta.srt"
    bad.write_text(LOOPING_TAMIL, encoding="utf-8")
    good.write_text(CLEAN_TAMIL, encoding="utf-8")
    err = b.envelope("plan_parts", action="captions", analysis_file=str(bad), fps=29.97, language="ta")
    assert err["error"]["code"] == "GATE_FAILED"
    assert err["error"]["caption_gate"]["bad"] >= 2 and err["error"]["caption_gate"]["bad_lines"][0]["why"]
    assert len(json.dumps(err["error"], ensure_ascii=False)) < 2000
    d = b.call("plan_parts", action="captions", analysis_file=str(good), fps=29.97, language="ta")
    assert d["caption_gate"]["passed"] and d["count"] == 3
