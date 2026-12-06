"""The editing loop: brief, job folder, the three checkpoints, plan rules, revise and stop, final render, crash and resume."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import approval, jobstore, qa
from resolve_studio_mcp import brief as briefs
from resolve_studio_mcp.errors import ResolveError
from resolve_studio_mcp.toolsets import loop

from . import films

YES = "Yes, do it"


def says_yes(b: Any) -> Any:
    """The person at the computer agrees in the approval window."""
    b.rt.window = lambda title, text: ("yes", approval.IN_WINDOW)
    return b


# ------------------------------------------------------------------------------------ brief and plan rules
def test_brief_defaults_and_errors(tmp_path: Path) -> None:
    full = briefs.full(films.brief())
    assert full["loudness"]["lufs"] == -14 and full["limits"]["revise_passes"] == 3 and full["tolerance_seconds"] == 0.5
    tv = films.brief(deliverables=[{"name": "tv", "width": 1920, "height": 1080, "fps": 25, "broadcast": True}])
    del tv["loudness"]
    assert briefs.full(tv)["loudness"]["lufs"] == -23
    assert briefs.validate(films.brief()) == []
    for change in (
        {"target_seconds": 0},
        {"deliverables": []},
        {"video_type": "x"},
        {"unknown": 1},
        {"sources": ["C:/nothing.mov"]},
        {"must_keep": ["a"], "must_cut": ["A"]},
        {"limits": {"revise_passes": 9}},
    ):
        assert [p for p in briefs.validate(films.brief(**change)) if p.level == "error"], change
    twice = films.brief()["deliverables"] * 2
    assert briefs.validate(films.brief(deliverables=twice))


def messages(plan: dict[str, Any], brief: dict[str, Any], talk: Any = None) -> str:
    return " | ".join(p.message for p in briefs.fits(plan, brief, talk) if p.level == "error")


TALK = {
    "s1": {
        "segments": [
            {
                "words": [
                    {"word": w, "start": n * 0.5 + 0.05, "end": n * 0.5 + 0.45}
                    for n, w in enumerate(["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"])
                ]
            }
        ]
    }
}


def one_clip(a: int, b: int) -> dict[str, Any]:
    p = films.plan()
    p["clips"] = [{"id": "a", "source": "s1", "src_in": a, "src_out": b, "record": 0, "track": {"type": "video", "index": 1}, "reason": "r"}]
    return p


def test_a_plan_must_fit_the_brief() -> None:
    assert messages(films.plan(), films.brief()) == ""
    assert "brief wants 9" in messages(films.plan(), films.brief(target_seconds=9))
    assert "none of the deliverables" in messages(films.plan(), films.brief(deliverables=[{"name": "m", "width": 1080, "height": 1920, "fps": 25}]))
    gap = films.plan()
    gap["clips"][1]["record"], gap["clips"][2]["record"] = 60, 110
    assert "Nothing is seen from frame 50 to 60" in messages(gap, films.brief())
    short = one_clip(0, 148)
    short["clips"].append({**short["clips"][0], "id": "b", "src_out": 2, "record": 148})
    assert "shorter than 3 frames" in messages(short, films.brief())
    words = one_clip(0, 63)
    b = films.brief(target_seconds=2.5)
    assert messages(words, b | {"must_keep": ["three four"]}, TALK) == ""
    assert "'nine ten' is not in the plan" in messages(words, b | {"must_keep": ["nine ten"]}, TALK)
    assert "'two' is still in the plan" in messages(words, b | {"must_cut": ["two"]}, TALK)
    assert "cuts the word 'two'" in messages(one_clip(18, 81), b, TALK)


def test_snap_moves_cuts_out_of_words_and_closes_up() -> None:
    p = one_clip(0, 45)  # 1.8 s is inside "four"
    p["clips"].append({"id": "b", "source": "s1", "src_in": 100, "src_out": 140, "record": 45, "track": {"type": "video", "index": 1}, "reason": "r"})
    p["titles"] = [{"template": "title_card", "text": "x", "start": 50, "duration": 10}]
    out, moved = briefs.snap(p, TALK)
    assert moved and not briefs.edges_in_words(out, TALK)
    a, b = out["clips"]
    assert b["record"] == a["src_out"] - a["src_in"] and out["titles"][0]["start"] == 50 + b["record"] - 45
    assert briefs.holes(briefs.spans(out), b["record"] + b["src_out"] - b["src_in"]) == []
    assert p["clips"][0]["src_out"] == 45  # the given plan is not changed
    again, moved = briefs.snap(out, TALK)
    assert moved == [] and again == out
    for word in (6, 7, 10, 13, 18, 19, 20, 43):  # every place inside a word
        fixed, _ = briefs.snap(one_clip(word, 120), TALK)
        assert not [e for e in briefs.edges_in_words(fixed, TALK) if e["edge"] == "start"], word


def test_words_end_where_silence_begins() -> None:
    out = briefs.without_silence(TALK["s1"], [{"from": 0.3, "to": 0.62}, {"from": 4.9, "to": 9.0}])
    w = briefs.words_of(out)
    assert (w[0]["end"], w[1]["start"], w[2]["start"]) == (0.32, 0.6, 1.05) and TALK["s1"]["segments"][0]["words"][0]["end"] == 0.45
    assert w[9]["end"] == 4.92


def test_planned_words_follow_speed_and_place() -> None:
    p = one_clip(25, 50)
    p["clips"][0].update(record=100, speed=2.0)
    w = briefs.planned_words(p, TALK)
    assert [x["word"] for x in w] == ["three", "four"] and abs(w[0]["start"] - (4 + 0.05 / 2)) < 0.001
    p["clips"][0]["media"] = "video"
    assert briefs.planned_words(p, TALK) == []


def test_cuts_see_the_highest_track() -> None:
    p = one_clip(0, 100)
    p["clips"].append(
        {"id": "b", "source": "s1", "src_in": 0, "src_out": 30, "record": 40, "track": {"type": "video", "index": 2}, "media": "video", "reason": "r"}
    )
    assert briefs.cuts(p) == [40, 70]


# ------------------------------------------------------------------------------------ job folder
def test_job_folder(box: Any) -> None:
    c = box().config
    a, b = jobstore.create(c, "My Film!", films.brief()), jobstore.create(c, "My Film!", films.brief())
    assert a.id == "My-Film" and b.id == "My-Film-2" and {r["job"] for r in jobstore.listing(c)} == {a.id, b.id}
    a.approve("brief", {"x": 1}, YES, "in the app")
    assert a.approved("brief", {"x": 1}) and not a.approved("brief", {"x": 2}) and not a.approved("final", {"x": 1})
    for bad in ("../x", "", "a/b", "nothing"):
        with pytest.raises(ResolveError):
            jobstore.get(c, bad)
    (a.folder / "state.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(ResolveError, match="damaged"):
        _ = a.state


def test_media_hash(tmp_path: Path) -> None:
    f = tmp_path / "a.bin"
    f.write_bytes(b"x" * 100)
    one = jobstore.media_hash(f)
    f.write_bytes(b"x" * 99 + b"y")
    assert jobstore.media_hash(f) != one


def test_patch() -> None:
    p = films.plan(titles=[{"id": "t", "template": "title_card", "text": "Hi", "start": 1, "duration": 9}])
    out = jobstore.patch(
        p,
        [
            {"op": "set", "path": "clips/#c1/src_out", "value": 90},
            {"op": "remove", "path": "titles/0"},
            {"op": "add", "path": "clips", "value": {"id": "new"}},
            {"op": "set", "path": "target/timeline_name", "value": "N"},
            {"op": "add", "path": "clips/0", "value": {"id": "first"}},
        ],
    )
    assert (
        out["clips"][0]["id"] == "first"
        and out["clips"][2]["src_out"] == 90
        and out["clips"][-1]["id"] == "new"
        and out["titles"] == []
        and out["target"]["timeline_name"] == "N"
    )
    assert p["clips"][1]["src_out"] == 100
    for bad in (
        {"op": "set", "path": ""},
        {"op": "x", "path": "clips"},
        {"op": "set", "path": "clips/#no/x"},
        {"op": "remove", "path": "clips/99"},
        {"op": "set", "path": "no/x/y"},
        {"op": "remove", "path": "no"},
        {"op": "set", "path": "meta/goal/x"},
    ):
        with pytest.raises(ResolveError):
            jobstore.patch(p, [bad])


# ------------------------------------------------------------------------------------ the loop on the stand-in
@pytest.fixture
def job(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A box with a job, and stand-ins for the render and the measurement."""
    b = says_yes(box())
    b.faults = []  # what the next measurement finds
    b.renders = []

    async def render(a: Any, timeline: str, **kw: Any) -> dict[str, Any]:
        if b.renders and b.renders[-1] == "slow":
            b.renders[-1] = "now done"
            return {"finished": False, "job_id": "r1"}
        out = Path(kw.get("folder") or tmp_path) / f"{kw.get('file_name', 'x')}.mp4"
        out.write_text("film")
        b.renders.append(timeline)
        return {"finished": True, "job_id": "r1", "check": {"status": "verified", "file": str(out)}}

    async def measured(a: Any, j: Any, tag: str, *rest: Any) -> list[dict[str, Any]]:
        return [qa.row(x, x not in b.faults, "high", 1.0 if x in b.faults else None, "seen") for x in ("length", "black", "words", "cuts")]

    monkeypatch.setattr(loop, "render_steps", render)
    monkeypatch.setattr(loop, "measure", measured)
    clip = b.call("find", kind="clips", query="A.mov")["items"][0]["handle"]
    b.plan = films.plan()
    b.plan["sources"] = [{"id": "s1", "media_pool_uid": clip, "fps": 25, "license": {"type": "own"}}]
    b.plan["clips"] = [{**c, "src_in": 0, "src_out": 20, "record": n * 20} for n, c in enumerate(b.plan["clips"])]
    b.made = b.call("brief", action="create", name="film", brief=films.brief(sources=[clip], target_seconds=2.4, tolerance_seconds=0.2))
    b.job = b.made["job"]
    b.do = lambda action, **kw: b.call("edit_job", action=action, job=b.job, **kw)
    return b


def to_timeline(b: Any) -> None:
    assert b.call("brief", action="approve", job=b.job)["approved"]
    out = b.do("plan", strategy="Three shots in a row.", plan=b.plan)
    assert out["kept"], out
    assert b.do("approve_strategy")["approved"]
    assert b.do("apply")["verify"] == "verified"


LOOKED = [{"check": "x", "ok": True}]


def test_the_whole_way(job: Any) -> None:
    b = job
    to_timeline(b)
    assert b.do("status")["next"] == "edit_job action=qa"
    done = b.do("qa")
    assert done["finished"] and done["verdict"] == "LOOK", done
    assert not b.do("render", deliverable="main")["ok"]  # nobody approved the final render
    pic = b.do("look", max_pictures=2)
    calls = {x["tool"] for x in pic["look_with"]}
    assert {"cut_review", "audio_view"} <= calls and "evidence id" in pic["next"]
    assert pic["checklist"] and "findings" in pic["next"]
    assert b.do("findings", checklist=LOOKED)["verdict"] == "PASS"
    assert b.do("approve_final")["approved"]
    end = b.do("render", deliverable="main")
    assert end["finished"] and end["verify"] == "verified" and Path(end["file"]).is_file(), end
    text = Path(end["report"]).read_text(encoding="utf-8")
    for part in (
        "What the user approved",
        "in a window on the computer",
        "Three shots in a row.",
        "Versions",
        "Final file",
        "Sources and rights",
        "Ways used",
    ):
        assert part in text, part
    folder = Path(b.made["folder"])
    assert {"brief.json", "state.json", "plan_v1.json", "qa_v1.json", "qa_final_main.json", "report.md", "renders"} <= {
        p.name for p in folder.iterdir()
    }


def test_checkpoints_cannot_be_skipped(job: Any) -> None:
    b = job
    for action in ("analyze", "plan", "apply", "qa", "look", "render"):
        assert b.code("edit_job", action=action, job=b.job, strategy="s", plan=b.plan, deliverable="main") == "CONFIRMATION_REQUIRED", action
    assert b.code("brief", action="approve", job=b.job, user_said="yes") == "BAD_ARGUMENTS"  # no tool takes the words of the AI
    b.call("brief", action="approve", job=b.job)
    b.do("plan", strategy="s", plan=b.plan)
    for action in ("apply", "qa", "look", "revise"):
        assert b.code("edit_job", action=action, job=b.job) == "CONFIRMATION_REQUIRED", action
    b.do("approve_strategy")
    assert b.code("edit_job", action="approve_final", job=b.job) == "BAD_ARGUMENTS"  # not built and not checked yet
    # a changed brief or strategy needs a new yes
    f = Path(b.made["folder"]) / "brief.json"
    f.write_text(f.read_text(encoding="utf-8").replace("a test film", "another film"), encoding="utf-8")
    assert b.code("edit_job", action="apply", job=b.job) == "CONFIRMATION_REQUIRED"


def test_a_new_strategy_needs_a_new_yes(job: Any) -> None:
    b = job
    to_timeline(b)
    b.do("plan", strategy="Something else.", plan=b.plan)
    assert b.code("edit_job", action="apply", job=b.job) == "CONFIRMATION_REQUIRED"


def test_a_plan_with_errors_is_not_kept(job: Any) -> None:
    b = job
    b.call("brief", action="approve", job=b.job)
    too_long = json.loads(json.dumps(b.plan))
    too_long["clips"] = too_long["clips"][:1]
    out = b.do("plan", strategy="s", plan=too_long)
    assert not out["kept"] and out["errors"] and b.do("status")["plan_version"] == 0


def test_revise_until_it_passes(job: Any) -> None:
    b = job
    to_timeline(b)
    b.faults[:] = ["black", "words"]
    assert b.do("qa")["verdict"] == "REVISE" and b.do("status")["next"].startswith("edit_job action=revise")
    assert b.do("critique")["markers"] == 2
    assert b.do("revise", changes=[{"op": "set", "path": "clips/#c0/reason", "value": "better"}])["plan_version"] == 2
    assert b.do("apply")["verify"] == "verified"
    b.faults[:] = []
    assert b.do("qa")["verdict"] == "LOOK"
    assert (
        b.do("findings", findings=[{"problem": "name is wrong", "severity": "high", "timecode": "00:00:01.000"}], checklist=LOOKED)["verdict"]
        == "REVISE"
    )
    assert b.do("revise", changes=[{"op": "set", "path": "clips/#c0/reason", "value": "right"}])["plan_version"] == 3
    b.do("apply")
    b.do("qa")
    end = b.do("findings", checklist=[{"check": "sound", "ok": None}, *LOOKED])
    assert end["verdict"] == "PASS" and end["revise_passes_done"] == 2
    names = [t["name"] for t in b.call("list_timelines")["timelines"]]
    assert [n for n in names if n.startswith("T AI v")] == ["T AI v1", "T AI v2", "T AI v3"]  # every version stays


def test_it_stops_when_it_does_not_get_better(job: Any) -> None:
    b = job
    to_timeline(b)
    b.faults[:] = ["black", "words"]
    b.do("qa")
    b.do("revise", changes=[{"op": "set", "path": "clips/#c0/reason", "value": "x"}])
    b.do("apply")
    stop = b.do("qa")
    assert stop["verdict"] == "STOP" and "did not help" in stop["why"] and len(stop["problems"]) == 2
    assert b.code("edit_job", action="revise", job=b.job, changes=[{"op": "set", "path": "meta/goal", "value": "x"}]) == "BAD_ARGUMENTS"
    plan = b.call("edit_job", action="approve_final", job=b.job)
    assert plan["approved"] and len(plan["open_problems"]) == 2  # the user knows what is left
    assert b.do("render", deliverable="main")["ok"]


def test_a_checked_point_that_is_wrong_is_a_finding(job: Any) -> None:
    b = job
    to_timeline(b)
    b.do("qa")
    out = b.do("findings", checklist=[{"check": "Titles do not cover faces", "ok": False}])
    assert out["problems"][0]["what"] == "Titles do not cover faces" and out["problems"][0]["severity"] == "medium"
    one = b.do(
        "findings",
        checklist=[{"check": "Not too dark", "ok": False}],
        findings=[{"problem": "dark at the start", "severity": "low", "check": "Not too dark"}],
    )
    assert len(one["problems"]) == 1  # the same problem counts once
    for bad in (
        {"checklist": []},
        {"checklist": LOOKED, "findings": [{"problem": "x"}]},
        {"checklist": LOOKED, "findings": [{"problem": "x", "severity": "high", "timecode": "soon"}]},
    ):
        assert b.code("edit_job", action="findings", job=b.job, **bad) == "BAD_ARGUMENTS", bad


def test_a_slow_render_and_a_restart(job: Any) -> None:
    b = job
    to_timeline(b)
    b.renders.append("slow")
    first = b.do("qa")
    assert first["finished"] is False and "render" in first["now"]
    b.server.rt.jobs.clear()  # as after a crash: only the files are left
    assert b.do("qa")["finished"]
    assert jobstore.get(b.config, b.job).state["renders"] == 1  # dry runs and waiting calls are no renders


def test_rollback_keeps_everything(job: Any) -> None:
    b = job
    to_timeline(b)
    b.faults[:] = ["black"]
    b.do("qa")
    b.do("revise", changes=[{"op": "set", "path": "clips/#c0/reason", "value": "x"}])
    b.do("apply")
    out = b.do("rollback")
    assert out["open_timeline"] == "T AI v1" and out["plan_version"] == 3 and out["same_as"] == 1
    assert b.call("status")["resolve"]["timeline"]["name"] == "T AI v1"


def test_other_timelines_are_never_touched(job: Any) -> None:
    b = job
    before = [(i.name, i.start, i.frames) for i in b.app.project.timelines[0].tracks["video"][0]] if hasattr(b.app.project, "timelines") else None
    b.call("brief", action="approve", job=b.job)
    b.do("plan", strategy="s", plan=b.plan)
    b.do("approve_strategy")
    made = b.do("apply")
    assert made["other_timelines_untouched"] is True
    if before is not None:
        assert [(i.name, i.start, i.frames) for i in b.app.project.timelines[0].tracks["video"][0]] == before
    assert b.code("edit_job", action="apply", job=b.job) == "BAD_ARGUMENTS"  # once per version


def test_another_shape_gets_its_own_timeline(job: Any) -> None:
    plan = films.plan()
    assert loop.for_deliverable(plan, {"name": "m", "width": 640, "height": 360, "fps": 25}) is None
    tall = loop.for_deliverable(plan, {"name": "reel", "width": 1080, "height": 1920, "fps": 25})
    assert (
        tall
        and tall["target"]["width"] == 1080
        and tall["clips"][0]["transform"]["Scaling"] == {"$const": "SCALE_FILL"}
        and "transform" not in plan["clips"][0]
    )
    with pytest.raises(ResolveError, match="frame rate"):
        loop.for_deliverable(plan, {"name": "x", "width": 1080, "height": 1920, "fps": 30})


def test_brief_tool(box: Any) -> None:
    b = box()
    assert "target_seconds" in json.dumps(b.call("brief", action="schema")["schema"])
    assert b.call("brief", action="validate", brief={"goal": "x"})["valid"] is False
    assert b.code("brief", action="create", brief={"goal": "x"}) == "BAD_ARGUMENTS"
    made = b.call("brief", action="create", name="n", brief=films.brief())
    assert b.call("brief", action="show", job=made["job"])["approved"] is False
    assert [r["job"] for r in b.call("brief", action="list")["jobs"]] == [made["job"]]


# ------------------------------------------------------------------------------------ analysis with real files
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_analysis_is_kept_and_belongs_to_the_file(box: Any, tmp_path: Path) -> None:
    b = says_yes(box())
    f = films.clean(tmp_path / "clean.mov")
    made = b.call("brief", action="create", name="n", brief=films.brief(sources=[str(f)]))
    b.call("brief", action="approve", job=made["job"])
    out = b.call("edit_job", action="analyze", job=made["job"], wait_seconds=60)
    assert out["finished"] and out["summary"][0]["scenes"] == 2 and out["not_possible"], out
    files = sorted(p.name for p in (Path(made["folder"]) / "analysis").glob("*_levels.json"))
    assert len(files) == 1
    pic = b.call("edit_job", action="shots", job=made["job"])
    assert [s["from"] for s in pic["shots"]] == [0.0, 2.0, 4.0]
    assert b.call("edit_job", action="shots", job=made["job"], shot_notes=[{"source": "s1", "second": 1.0, "what": "bars"}])["kept"] == 1
    films.clean(f, audio=f"{films.SPEECH},atrim=duration=6,volume=2dB[s]")  # the file changes: it is measured again
    b.call("edit_job", action="analyze", job=made["job"], wait_seconds=60)
    assert len(list((Path(made["folder"]) / "analysis").glob("*_levels.json"))) == 2


# ------------------------------------------------------------------------------------ where overlays are
def test_overlay_boxes(job: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from PIL import Image, ImageDraw

    b = job
    to_timeline(b)
    j = jobstore.get(b.config, b.job)
    tl = b.app.project.current
    tl.AddTrack("video")
    from .fake_resolve import Item

    tl.tracks["video"][1].append(Item(b.app, "Title", tl.tracks["video"][0][0].start, 40, None, ("video", 2)))
    plan = {**b.plan, "titles": [{"id": "name", "template": "title_card", "text": "Hi", "start": 0, "duration": 40}]}

    def frame(c: Any, obj: Any, kind: str, n: int, size: int) -> Path:
        img = Image.new("RGB", (640, 360), (90, 90, 90))
        if obj.GetIsTrackEnabled("video", 2) and n < 30:
            ImageDraw.Draw(img).rectangle((64, 180, 320, 216), fill="white")
        out = tmp_path / f"{n}_{obj.GetIsTrackEnabled('video', 2)}.jpg"
        img.save(out, quality=95)
        return out

    monkeypatch.setattr(loop, "write_frame", frame)
    handle = j.state["timelines"]["1"]["handle"]

    import asyncio

    from resolve_studio_mcp.engine import Ctx

    def run(app: Any) -> Any:
        c = Ctx(b.server.rt, app, write=True, pin=handle)
        return loop.overlay_boxes(c, handle, j, plan, 1)

    boxes = asyncio.run(b.server.rt.conn.acall(run, "t", 60))
    assert [x["place"] for x in boxes] == ["start", "middle", "end"] and tl.GetIsTrackEnabled("video", 2)  # it is on again
    x0, y0, x1, y1 = boxes[0]["box"]
    assert abs(x0 - 0.1) < 0.02 and abs(y0 - 0.5) < 0.02 and abs(x1 - 0.5) < 0.02 and abs(y1 - 0.6) < 0.02
    assert boxes[2]["box"] is not None or boxes[2]["frame"] < 30


# ------------------------------------------------------------------------------------ who decides
def person(b: Any, answer: str, words: str = "") -> list[str]:
    """A stand-in for the person in front of the app. Returns what they were shown."""
    shown: list[str] = []

    async def ask(message: str) -> tuple[str, str]:
        shown.append(message)
        return answer, words

    b.server.ask_person = ask
    return shown


def test_the_ai_alone_can_never_approve(box: Any) -> None:
    b = box()
    made = b.call("brief", action="create", name="n", brief=films.brief())
    for answer, code in (("cannot", "CONFIRMATION_REQUIRED"), ("no", "NOT_APPROVED")):
        b.rt.window = lambda title, text, answer=answer: (answer, "why")
        assert b.code("brief", action="approve", job=made["job"]) == code
        assert b.call("brief", action="show", job=made["job"])["approved"] is False
    log = (b.config.data_dir / "logs" / "audit.jsonl").read_text(encoding="utf-8")
    assert log.count('"event": "approval"') + log.count('"event":"approval"') == 2  # every question is written down


def test_the_window_counts_and_nothing_else_moves_meanwhile(box: Any) -> None:
    b = box()
    made = b.call("brief", action="create", name="n", brief=films.brief())
    seen: list[Any] = []

    def window(title: str, text: str) -> tuple[str, str]:
        seen.append((text, b.rt.asking))
        return "yes", approval.IN_WINDOW

    b.rt.window = window
    assert b.call("brief", action="approve", job=made["job"])["approved"]
    assert "a test film" in seen[0][0] and seen[0][1] is True and b.rt.asking is False
    assert b.call("brief", action="show", job=made["job"])["approvals"]["brief"]["asked"] == "in a window on the computer"
    b.rt.asking = True  # while a question is open, no tool may click or press keys
    assert b.code("ui_screen", action="click", x=0.5, y=0.5, page="edit") == "RESOLVE_BUSY"


def test_the_person_is_asked_in_the_app(box: Any) -> None:
    b = box()
    made = b.call("brief", action="create", name="n", brief=films.brief())
    shown = person(b, "no", "too long")
    res = b.call("brief", action="approve", job=made["job"])
    assert not res["ok"] and res["error"]["code"] == "NOT_APPROVED" and "too long" in res["error"]["message"]
    assert b.call("brief", action="show", job=made["job"])["approved"] is False
    assert len(shown) == 1 and "a test film" in shown[0]  # once, not in the dry run, and with the whole brief
    person(b, "yes", "fine")
    assert b.call("brief", action="approve", job=made["job"])["approved"]
    row = b.call("brief", action="show", job=made["job"])["approvals"]["brief"]
    assert row["asked"] == "in the app" and row["user_said"] == "fine"


def test_the_person_sees_what_is_open(job: Any) -> None:
    b = job
    to_timeline(b)
    b.do("qa")
    b.do("findings", findings=[{"problem": "a bit dark", "severity": "low"}], checklist=[{"check": "Speech is easy to understand", "ok": None}])
    shown = person(b, "yes")
    assert b.do("approve_final")["approved"]
    assert "a bit dark" in shown[0] and "Speech is easy to understand" in shown[0]


@pytest.mark.parametrize("answer", ["accept", "accept but not ticked", "decline", "cancel", "app cannot ask"])
def test_the_question_really_reaches_the_app(box: Any, answer: str) -> None:
    """A real client and server, connected in memory."""
    import asyncio

    from mcp import types
    from mcp.shared.memory import create_connected_server_and_client_session as connect

    b = box()
    made = b.call("brief", action="create", name="n", brief=films.brief())
    seen: list[str] = []

    async def ask(ctx: Any, params: Any) -> Any:
        seen.append(params.message)
        if answer.startswith("accept"):
            return types.ElicitResult(action="accept", content={"approve": answer == "accept", "words": "ok"})
        return types.ElicitResult(action=answer)

    async def go() -> dict[str, Any]:
        async with connect(b.server._mcp_server, **({} if answer == "app cannot ask" else {"elicitation_callback": ask})) as s:
            args = {"action": "approve", "job": made["job"]}
            first = json.loads((await s.call_tool("brief", args)).content[0].text)
            return dict(json.loads((await s.call_tool("brief", {**args, "dry_run": False, "confirm_token": first["confirm_token"]})).content[0].text))

    out = asyncio.run(go())
    assert out["ok"] is (answer == "accept"), out
    why = {"accept but not ticked": "the box was not ticked", "decline": "declined", "cancel": "the window was closed"}.get(answer)
    assert why is None or why in out["error"]["message"]
    assert b.call("brief", action="show", job=made["job"])["approved"] is (answer == "accept")
    assert len(seen) == (0 if answer == "app cannot ask" else 1)
