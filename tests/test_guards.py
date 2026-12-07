"""The three guards of v0.5.0 (0.2): picture format, caption quality, uncut length. Generated facts only (R33: no user footage)."""

from __future__ import annotations

from resolve_studio_mcp import guards

# A phone clip as ffprobe sees it: stored 1920x1080 with a rotation tag, 29.97 fps (like a vertical iPhone HLG clip).
PHONE = {"name": "RSMCP_vertical.mov", "width": 1920, "height": 1080, "rotation": -90, "fps": 29.97, "seconds": 20}


def checks(problems: list[dict]) -> list[str]:
    return [p["check"] for p in problems]


# ------------------------------------------------------------------------------------ format
def test_a_rotation_tag_turns_the_shown_size() -> None:
    assert guards.shown_size(1920, 1080, -90) == (1080, 1920)
    assert guards.shown_size(1920, 1080, 180) == (1920, 1080)
    assert guards.shown_size(1920, 1080, None) == (1920, 1080)


def test_a_reels_timeline_must_be_vertical() -> None:
    found = guards.format_problems({"width": 1920, "height": 1080, "fps": 29.97}, [PHONE], platform="reels")
    assert checks(found) == ["size"]  # judged against 1080x1920, the vertical clip then fills it
    assert "1080x1920" in found[0]["problem"]


def test_the_asked_size_wins_over_the_platform() -> None:
    assert guards.format_problems({"width": 1080, "height": 1350, "fps": 29.97}, [], platform="reels", width=1080, height=1350) == []


def test_the_frame_rate_must_match_the_material() -> None:
    found = guards.format_problems({"width": 1080, "height": 1920, "fps": 30}, [PHONE], platform="reels")
    assert checks(found) == ["frame rate"] and "29.97" in found[0]["problem"]
    assert guards.format_problems({"width": 1080, "height": 1920, "fps": 29.97}, [PHONE], platform="reels") == []
    assert guards.format_problems({"width": 1080, "height": 1920, "fps": 30}, [PHONE], platform="reels", fps=30) == []  # asked


def test_the_frame_rate_follows_the_longest_material() -> None:
    a = {**PHONE, "fps": 25, "seconds": 5}
    assert guards.main_fps([a, PHONE]) == 29.97


def test_a_vertical_clip_in_a_landscape_frame_is_a_pillarbox() -> None:
    found = guards.format_problems({"width": 1920, "height": 1080, "fps": 29.97}, [PHONE])
    assert checks(found) == ["fill"] and "pillarbox" in found[0]["problem"]
    zoomed = {**PHONE, "zoom": guards.fill_zoom((1920, 1080), (1080, 1920))}
    assert guards.format_problems({"width": 1920, "height": 1080, "fps": 29.97}, [zoomed]) == []


def test_a_landscape_clip_in_a_vertical_frame_is_a_letterbox() -> None:
    flat = {"name": "RSMCP_wide.mov", "width": 1920, "height": 1080, "fps": 29.97}
    found = guards.format_problems({"width": 1080, "height": 1920, "fps": 29.97}, [flat], platform="reels")
    assert checks(found) == ["fill"] and "letterbox" in found[0]["problem"]


def test_a_rotated_clip_that_resolve_reads_sideways_is_found() -> None:
    sideways = {**PHONE, "resolve_width": 1920, "resolve_height": 1080}
    found = guards.format_problems({"width": 1080, "height": 1920, "fps": 29.97}, [sideways], platform="reels")
    assert "rotation" in checks(found)
    upright = {**PHONE, "resolve_width": 1080, "resolve_height": 1920}
    assert guards.format_problems({"width": 1080, "height": 1920, "fps": 29.97}, [upright], platform="reels") == []


# ------------------------------------------------------------------------------------ captions
CLEAN_TAMIL = """1
00:00:00,500 --> 00:00:02,600
இது எங்கள் படுக்கை அறை

2
00:00:02,800 --> 00:00:05,200
இங்கே ஒரு பெரிய அலமாரி உள்ளது

3
00:00:05,400 --> 00:00:08,000
ஜன்னல் வழியாக நல்ல வெளிச்சம் வருகிறது
"""

# What Resolve's auto-subtitles did on Tamil speech in 0.4.1: the same words again and again.
LOOPING_TAMIL = """1
00:00:00,500 --> 00:00:02,600
இது எங்கள் படுக்கை அறை

2
00:00:02,600 --> 00:00:04,000
இது எங்கள் படுக்கை அறை

3
00:00:04,000 --> 00:00:06,000
அறை அறை அறை அறை

4
00:00:06,000 --> 00:00:06,400
இங்கே ஒரு பெரிய அலமாரி உள்ளது ஜன்னல் வழியாக நல்ல வெளிச்சம் வருகிறது
"""


def test_clean_tamil_captions_pass() -> None:
    report = guards.caption_gate(guards.parse_srt(CLEAN_TAMIL), "ta")
    assert report["passed"], report["bad_lines"]
    assert report["lines"] == 3 and report["not_checked"] == ["safe zone (no positions in these captions)"]


def test_looping_tamil_captions_fail_with_the_bad_lines() -> None:
    report = guards.caption_gate(guards.parse_srt(LOOPING_TAMIL), "tamil")
    assert not report["passed"]
    why = {b["line"]: " ".join(b["why"]) for b in report["bad_lines"]}
    assert "loop" in why[2]
    assert "times in a row" in why[3]
    assert "characters per second" in why[4]
    assert 1 not in why


def test_english_function_words_are_not_a_loop() -> None:
    lines = [
        {"start": 0, "end": 2.5, "text": "I went to the kitchen first"},
        {"start": 2.5, "end": 5, "text": "and then to the bedroom"},
    ]
    assert guards.caption_gate(lines, "en")["passed"]


def test_too_many_rows_and_the_wrong_script_fail() -> None:
    long = {"start": 0, "end": 9, "text": "This caption is far too long to fit on two rows of a phone screen at all, so it must be split"}
    assert "rows" in " ".join(guards.caption_gate([long], "en")["bad_lines"][0]["why"])
    english = {"start": 0, "end": 3, "text": "This is our bedroom"}
    assert "script" in " ".join(guards.caption_gate([english], "ta")["bad_lines"][0]["why"])


def test_a_caption_outside_the_safe_zone_fails() -> None:
    zone = {"safe": [0.05, 0.1, 0.85, 0.75], "covered": [[0.85, 0.4, 1.0, 1.0]]}
    low = {"start": 0, "end": 3, "text": "Kitchen", "box": [0.3, 0.85, 0.7, 0.95]}
    report = guards.caption_gate([low], "en", safe=zone)
    assert "safe zone" in " ".join(report["bad_lines"][0]["why"]) and report["not_checked"] == []


def test_no_captions_never_pass() -> None:
    assert not guards.caption_gate([], "en")["passed"]


def test_srt_parsing_keeps_times_and_rows() -> None:
    rows = guards.parse_srt("﻿1\r\n00:00:01,000 --> 00:00:02,500\r\nhello\r\nworld\r\n\r\n2\r\nbroken\r\n")
    assert rows == [{"start": 1.0, "end": 2.5, "text": "hello\nworld"}]


# ------------------------------------------------------------------------------------ uncut
def test_an_uncut_timeline_cannot_be_done() -> None:
    assert guards.uncut_problems(150, 37.5, 7.5)[0]["check"] == "length"  # 2.5 minutes for a 30-45 s Reel
    assert guards.uncut_problems(44, 37.5, 7.5) == []
    assert guards.uncut_problems(53, 37.5, 7.5) == []  # a little long is the plan check's job, not "uncut"
    assert guards.uncut_problems(150, 0) == []


# ------------------------------------------------------------------------------------ the check tool on a (fake) timeline
def phone_timeline(b, tmp_path, monkeypatch, width: str, height: str, fps: float, resolve_size: str = "1080x1920") -> None:
    """Every clip of the open timeline points at a generated stand-in file that ffprobe 'sees' as a vertical phone clip."""
    from resolve_studio_mcp.toolsets import checks

    f = tmp_path / "RSMCP_vertical.mov"
    f.write_text("x")
    tl = b.app.project.current
    tl.settings.update({"timelineResolutionWidth": width, "timelineResolutionHeight": height, "timelineFrameRate": fps})
    for lane in tl.tracks["video"]:
        for it in lane:
            if it.clip is not None:
                it.clip.props.update({"File Path": str(f), "Resolution": resolve_size})
    monkeypatch.setattr(checks, "probe", lambda p: {"video": {"width": 1920, "height": 1080, "rotation": -90, "fps": 29.97}})


def test_check_guards_finds_a_landscape_30_fps_uncut_reel(box, tmp_path, monkeypatch) -> None:
    """The three faults the user saw in 0.4.1, on generated facts: 16:9 frame for a Reel, the wrong frame rate, far too long."""
    b = box()
    phone_timeline(b, tmp_path, monkeypatch, "1920", "1080", 30.0)
    seconds = b.call("check_guards", timeline=b.tl())["timeline"]["seconds"]
    out = b.call("check_guards", timeline=b.tl(), platform="reels", target_seconds=seconds / 3, tolerance_seconds=0)
    assert out["passed"] is False and out["sources_read"] == 1
    assert {"size", "frame rate", "length"} <= {p["check"] for p in out["problems"]}
    plain = b.call("check_guards", timeline=b.tl())  # no platform: a vertical clip in a 16:9 frame is a pillarbox
    assert "fill" in {p["check"] for p in plain["problems"]}


def test_check_guards_passes_a_right_reel_and_grades_its_captions(box, tmp_path, monkeypatch) -> None:
    b = box()
    phone_timeline(b, tmp_path, monkeypatch, "1080", "1920", 29.97)
    out = b.call("check_guards", timeline=b.tl(), platform="reels")
    assert out["passed"] is True and out["problems"] == [], out
    srt = tmp_path / "RSMCP_loops_ta.srt"
    srt.write_text(LOOPING_TAMIL, encoding="utf-8")
    bad = b.call("check_guards", timeline=b.tl(), platform="reels", captions="file", captions_file=str(srt), language="ta")
    assert bad["passed"] is False and bad["caption_gate"]["passed"] is False
    phone_timeline(b, tmp_path, monkeypatch, "1080", "1920", 29.97, resolve_size="1920x1080")
    assert "rotation" in {p["check"] for p in b.call("check_guards", timeline=b.tl(), platform="reels")["problems"]}
