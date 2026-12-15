"""Cuts, inserts and ripples built from other calls, on the fake Resolve."""

from __future__ import annotations

from typing import Any

import pytest

S = 86400


def lanes(b: Any, kind: str = "video") -> list[tuple[int, int, int, str]]:
    return sorted((i.start - S, i.start + i.frames - S, i.src, i.name) for i in b.app.project.current.tracks[kind][0])


@pytest.fixture
def made(box: Any) -> Any:
    """Three clips of 40 frames one after another."""
    b = box()
    tl = b.app.project.current
    for kind in ("video", "audio"):
        tl.tracks[kind][0].clear()
    clip = b.app.project.pool.root.clips[0]
    b.app.project.pool.AppendToTimeline(
        [{"mediaPoolItem": clip, "startFrame": 20 + n * 60, "endFrame": 60 + n * 60, "recordFrame": S + n * 40} for n in range(3)]
    )
    b.app.log.clear()
    return b


def test_split_keeps_every_frame(made: Any) -> None:
    res = made.call("timeline_edit", action="split", frame=25)
    assert res["verify"] == "verified"
    assert lanes(made) == [(0, 25, 20, "A.mov"), (25, 40, 45, "A.mov"), (40, 80, 80, "A.mov"), (80, 120, 140, "A.mov")]


def test_split_cuts_the_linked_sound_too(made: Any) -> None:
    tl = made.app.project.current
    clip = made.app.project.pool.root.clips[0]
    made.app.project.pool.AppendToTimeline([{"mediaPoolItem": clip, "startFrame": 20, "endFrame": 60, "recordFrame": S, "mediaType": 2}])
    picture, sound = tl.tracks["video"][0][0], tl.tracks["audio"][0][0]
    picture.linked, sound.linked = [sound], [picture]
    made.call("timeline_edit", action="split", frame=25)
    assert lanes(made, "audio") == [(0, 25, 20, "A.mov"), (25, 40, 45, "A.mov")] and lanes(made)[:2] == [(0, 25, 20, "A.mov"), (25, 40, 45, "A.mov")]
    new = [i for i in tl.tracks["video"][0] if i.start == S + 25][0]
    assert new.linked and new.linked[0].track[0] == "audio"


def test_split_says_when_it_cannot(made: Any) -> None:
    tl = made.app.project.current
    first = tl.tracks["video"][0][0]
    assert made.code("timeline_edit", action="split", frame=500) == "NOT_FOUND"
    assert made.code("timeline_edit", action="split", frame=40, item=f"ti:{first.uid}") == "BAD_ARGUMENTS"  # exactly at the edge
    first.state[("Speed", ())] = {"Percentage": 50.0}
    assert made.code("timeline_edit", action="split", frame=25) == "NOT_SUPPORTED_IN_THIS_VERSION"
    first.state[("Speed", ())] = {"Percentage": 100.0}
    first.clip.props["FPS"] = 30.0
    assert made.code("timeline_edit", action="split", frame=25) == "NOT_SUPPORTED_IN_THIS_VERSION"
    first.clip.props["FPS"] = 24.0
    first.clip = None
    assert made.code("timeline_edit", action="split", frame=25) == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert len(lanes(made)) == 3


def test_insert_pushes_the_rest(made: Any) -> None:
    res = made.call("timeline_edit", action="insert", frame=25, clip="B.mov", in_frame=5, out_frame=15)
    assert res["verify"] == "verified" and res["cut"] == 1 and res["moved"] == 3
    want = [(0, 25, 20, "A.mov"), (25, 35, 5, "B.mov"), (35, 50, 45, "A.mov"), (50, 90, 80, "A.mov"), (90, 130, 140, "A.mov")]
    assert lanes(made) == want


def test_insert_at_a_cut_needs_no_cut(made: Any) -> None:
    res = made.call("timeline_edit", action="insert", frame=40, clip="B.mov", in_frame=0, out_frame=10)
    assert res["cut"] == 0 and [x[:2] for x in lanes(made)] == [(0, 40), (40, 50), (50, 90), (90, 130)]


def test_overwrite_replaces_only_its_part(made: Any) -> None:
    args = {"action": "overwrite", "frame": 30, "clip": "B.mov", "in_frame": 0, "out_frame": 60, "media": "video"}
    assert made.code("timeline_edit", **args) == "CONFIRMATION_REQUIRED" and len(lanes(made)) == 3
    res = made.call("timeline_edit", confirm=True, **args)
    assert res["verify"] == "verified" and res["removed"] == 3
    assert lanes(made) == [(0, 30, 20, "A.mov"), (30, 90, 0, "B.mov"), (90, 120, 150, "A.mov")]


def test_ripple_trim_closes_the_gap(made: Any) -> None:
    first = made.item(0)
    assert made.call("timeline_edit", action="ripple_trim", item=first, by=10, confirm=True)["moved"] == 2
    assert [x[:3] for x in lanes(made)] == [(0, 30, 20), (30, 70, 80), (70, 110, 140)]
    made.call("timeline_edit", action="ripple_trim", item=made.item(1), edge="start", by=15, confirm=True)
    assert [x[:3] for x in lanes(made)] == [(0, 30, 20), (30, 55, 95), (55, 95, 140)]
    assert made.code("timeline_edit", action="ripple_trim", item=first, by=99, confirm=True) == "BAD_ARGUMENTS"


def test_fit_to_fill(made: Any) -> None:
    args = {"action": "fit_to_fill", "clip": "B.mov", "in_frame": 0, "out_frame": 48, "length": 24, "media": "video"}
    assert made.code("timeline_edit", frame=10, **args) == "BAD_ARGUMENTS"  # not empty
    res = made.call("timeline_edit", frame=200, **args)
    assert res["verify"] == "verified" and res["speed_percent"] == 200 and (200, 224) in [x[:2] for x in lanes(made)]
    slow = made.call("timeline_edit", frame=300, **{**args, "out_frame": 12})
    assert slow["speed_percent"] == 50 and slow["verify"] == "verified"


def test_gather_clips(box: Any) -> None:
    b = box()
    assert b.call("gather_clips", where={"type": "audio"})["found"] == 1
    assert b.call("gather_clips", where={"Type": "Audio", "Usage": "9"})["found"] == 0
    res = b.call("gather_clips", where={"Type": "Audio"}, target="Day 1")
    assert res["verify"] == "verified" and [c.name for c in b.app.project.pool.root.subs[0].clips] == ["C.mov", "sound.wav"]
    made = b.call("gather_clips", where={"Type": "Audio"}, target="RSMCP Sounds")  # a new name makes the bin (live run 2026-12-15)
    assert made["made_bin"] == "RSMCP Sounds" and made["verify"] == "verified"
    assert [f.name for f in b.app.project.pool.root.subs].count("RSMCP Sounds") == 1
    assert b.code("gather_clips", where={"Type": "Audio"}, target="fld:nope") == "HANDLE_STALE"  # a handle never becomes a new bin
    assert b.code("gather_clips", where={"Type": "Audio"}, target="Nowhere/Deeper") == "NOT_FOUND"


@pytest.fixture
def resolve_21_2_1(made: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Resolve 21.2.1: SetStart/SetEnd exist, and the offsets fail on clips that are not media-backed (Resolve's changelog)."""
    from resolve_studio_mcp import apiflags

    monkeypatch.setattr(apiflags, "available", lambda index, version, q: True)
    item = type(made.app.project.current.tracks["video"][0][0])
    for name in ("SetLeftOffset", "SetRightOffset"):
        real = getattr(item, name)
        monkeypatch.setattr(item, name, lambda self, v, *a, _real=real: False if self.clip is None else _real(self, v, *a))
    return made


def called(b: Any, method: str) -> int:
    return sum(1 for name, _ in b.app.log if name.endswith("." + method))


def test_ripple_trim_of_a_title_moves_its_edges_on_21_2_1(resolve_21_2_1: Any) -> None:
    b = resolve_21_2_1
    title, second = b.app.project.current.tracks["video"][0][:2]
    title.clip = second.clip = None  # a title and a generator: no media pool clip
    b.call("timeline_edit", action="ripple_trim", item=f"ti:{title.uid}", by=10, confirm=True)
    b.call("timeline_edit", action="ripple_trim", item=f"ti:{second.uid}", edge="start", by=15, confirm=True)
    assert [x[:2] for x in lanes(b)] == [(0, 30), (30, 55), (55, 95)]
    assert called(b, "SetEnd") == 1 and called(b, "SetStart") == 1 and called(b, "SetRightOffset") == called(b, "SetLeftOffset") == 0


def test_media_clips_keep_their_handles_on_21_2_1(resolve_21_2_1: Any) -> None:
    b = resolve_21_2_1
    first = b.app.project.current.tracks["video"][0][0]
    b.call("timeline_edit", action="ripple_trim", item=f"ti:{first.uid}", by=10, confirm=True)
    assert [x[:3] for x in lanes(b)][0] == (0, 30, 20) and called(b, "SetRightOffset") == 1 and called(b, "SetEnd") == 0


def test_an_older_resolve_trims_titles_with_the_offsets(made: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import apiflags

    monkeypatch.setattr(apiflags, "available", lambda index, version, q: not q.endswith(("SetStart", "SetEnd")))
    title = made.app.project.current.tracks["video"][0][0]
    title.clip = None
    made.call("timeline_edit", action="ripple_trim", item=f"ti:{title.uid}", by=10, confirm=True)
    assert [x[:2] for x in lanes(made)][0] == (0, 30) and called(made, "SetRightOffset") == 1 and called(made, "SetEnd") == 0


def test_set_item_sends_titles_to_the_edges_on_21_2_1(resolve_21_2_1: Any) -> None:
    b = resolve_21_2_1
    title = b.app.project.current.tracks["video"][0][0]
    title.clip = None
    env = b.envelope("set_item", items=[f"ti:{title.uid}"], trim_start=5, timeline=b.tl())
    assert env["error"]["code"] == "BAD_ARGUMENTS" and "start_edge" in env["error"]["fix"], env
    assert called(b, "SetLeftOffset") == 0


@pytest.mark.parametrize("by", [5, -5])
def test_roll_between_two_titles_shortens_one_before_it_lengthens_the_other(resolve_21_2_1: Any, by: int) -> None:
    b = resolve_21_2_1
    left, right = b.app.project.current.tracks["video"][0][:2]
    left.clip = right.clip = None
    out = b.call("perform_write", feature="edit.roll", args={"frame": 40, "by": by}, timeline=b.tl(), max_rung="api", confirm=True)
    assert out["verify"] == "verified", out  # the watchdog refuses an edge that runs into the neighbour, so the order is proven too
    assert (left.GetStart() - S, left.GetEnd() - S, right.GetStart() - S, right.GetEnd() - S) == (0, 40 + by, 40 + by, 80)
