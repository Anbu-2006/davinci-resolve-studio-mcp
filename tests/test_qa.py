"""The checks of a rendered film: a clean film passes, and every fault is found. Films are made with ffmpeg; no Resolve, no network."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import brief as briefs
from resolve_studio_mcp import qa, qa_run

from . import films

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")


def check(file: Path, plan: dict[str, Any] | None = None, brief: dict[str, Any] | None = None, **kw: Any) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for r in qa.all_checks(file, plan or films.plan(), brief or films.brief(), **{"proxy": False, **kw}):
        out.setdefault(r["id"], []).append(r)
        assert set(r) == {"id", "pass", "severity", "timecode", "evidence", "fix_hint"} and r["severity"] in ("high", "medium", "low")
    return out


def failed(rows: dict[str, list[dict[str, Any]]]) -> set[str]:
    return {k for k, v in rows.items() if any(r["pass"] is False for r in v)}


@pytest.fixture(scope="module")
def film(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return films.clean(tmp_path_factory.mktemp("films") / "clean.mov")


def test_a_clean_film_passes_everything(film: Path) -> None:
    assert failed(check(film)) == set()


def test_format(film: Path) -> None:
    want = {
        "name": "m",
        "width": 640,
        "height": 180,
        "fps": 30,
        "video_codec": "hevc",
        "pix_fmt": "yuv422p",
        "audio_rate": 44100,
        "audio_channels": 6,
    }
    assert failed(check(film, deliverable=want)) >= {f"format {x}" for x in ("width", "fps", "codec", "pix_fmt", "audio rate", "audio channels")}
    assert "format width" not in check(film, deliverable=want, proxy=True)  # a test render is smaller on purpose


def test_length(film: Path) -> None:
    longer = films.plan()
    longer["clips"][2]["src_out"] += 2
    assert "length of the plan" in failed(check(film, longer))
    assert "length of the brief" in failed(check(film, brief=films.brief(target_seconds=8, tolerance_seconds=0.5)))
    one_frame = films.plan()
    one_frame["clips"][2]["src_out"] += 1
    assert "length of the plan" not in failed(check(film, one_frame))


def test_loudness_and_peak(film: Path, tmp_path: Path) -> None:
    assert "loudness" in failed(check(film, brief=films.brief(loudness={"lufs": -23, "true_peak": -1})))
    loud = films.clean(tmp_path / "loud.mov", audio=f"{films.SPEECH},atrim=duration=6,volume=24dB[s]")
    assert failed(check(loud)) >= {"loudness", "true peak"}
    mute = tmp_path / "mute.mov"
    films.ff("-i", str(film), "-an", "-c:v", "copy", str(mute))
    assert "sound" in failed(check(mute))
    assert "sound" not in failed(
        check(mute, brief=films.brief(deliverables=[{"name": "main", "width": 320, "height": 180, "fps": 25, "silent": True}]))
    )


def test_section_balance(tmp_path: Path) -> None:
    f = films.clean(tmp_path / "b.mov", audio=f"{films.SPEECH},atrim=duration=6,volume=10dB,volume=enable='between(t,2,4)':volume=-12dB[s]")
    rows = [r for r in check(f)["section balance"] if r["pass"] is False]
    assert len(rows) == 1 and "c1" in rows[0]["evidence"] and rows[0]["timecode"] == "00:00:02.000"


def test_dead_air(tmp_path: Path) -> None:
    f = films.clean(tmp_path / "d.mov", audio=f"{films.SPEECH},atrim=duration=6,volume=10dB,volume=enable='between(t,2.5,3.5)':volume=0[s]")
    assert [r["timecode"][:10] for r in check(f)["dead air"]][0].startswith("00:00:02.5")
    planned = films.plan()
    planned["clips"][1] = {**planned["clips"][1], "media": "video"}  # this part has no sound on purpose
    assert "dead air" not in failed(check(f, planned))


def test_black(tmp_path: Path) -> None:
    v = f"{films.shot(0)},drawbox=enable='between(t,1,1.5)':color=black:t=fill[a];{films.shot(1)}[b];{films.shot(2)}[c];[a][b][c]concat=n=3:v=1:a=0[v]"
    f = films.clean(tmp_path / "black.mov", video=v)
    assert "black" in failed(check(f))
    one = films.clean(tmp_path / "one.mov", video=v.replace("between(t,1,1.5)", "eq(n,30)"))
    assert "one black frame" in [r["evidence"] for r in check(one)["black"]]
    faded = films.plan()
    faded["clips"][0]["fades"] = {"in": 40}
    assert "black" not in failed(check(f, faded))


def test_freeze(tmp_path: Path) -> None:
    v = f"{films.shot(0)}[a];color=c=green:size=320x180:rate=25,trim=duration=2,format=yuv420p[b];{films.shot(2)}[c];[a][b][c]concat=n=3:v=1:a=0[v]"
    f = films.clean(tmp_path / "freeze.mov", video=v)
    assert [r["timecode"] for r in check(f)["freeze"]] == ["00:00:02.000"]
    still = films.plan()
    still["sources"].append({"id": "p", "path": "photo.png", "license": {"type": "own"}})
    still["clips"][1]["source"] = "p"
    assert "freeze" not in failed(check(f, still))


def test_cuts_and_flash_frames(film: Path, tmp_path: Path) -> None:
    moved = films.plan()
    moved["clips"][0]["src_out"], moved["clips"][1] = 47, {**moved["clips"][1], "record": 47, "src_out": moved["clips"][1]["src_out"] + 3}
    rows = [r for r in check(film, moved)["cut position"] if r["pass"] is False]
    assert len(rows) == 1 and "+3.0 frames" in rows[0]["evidence"]
    v = f"{films.shot(0)},split[x][y];[x]trim=end_frame=25,setpts=PTS-STARTPTS[a];color=white:size=320x180:rate=25,trim=end_frame=1,format=yuv420p[w];[y]trim=start_frame=26,setpts=PTS-STARTPTS[z];{films.shot(1)}[b];{films.shot(2)}[c];[a][w][z][b][c]concat=n=5:v=1:a=0[v]"
    assert "flash frame" in failed(check(films.clean(tmp_path / "flash.mov", video=v)))
    short = films.plan()
    short["clips"][0]["src_out"], short["clips"][1]["record"], short["clips"][1]["src_out"] = 2, 2, 148
    assert "flash frame" in failed(check(film, short))


def test_scene_changes_of_the_footage_are_no_fault(film: Path) -> None:
    one = films.plan()
    one["clips"] = [{**one["clips"][0], "src_out": 47}, {**one["clips"][0], "id": "rest", "src_in": 47, "src_out": 150, "record": 47}]
    assert "cut position" in failed(check(film, one))
    assert "cut position" not in failed(check(film, one, scenes={"s1": [2.0, 4.0]}))


def test_flashing(tmp_path: Path) -> None:
    v = "nullsrc=s=320x180:r=25:d=6,geq=lum='if(mod(floor(N/2),2),235,16)':cb=128:cr=128[v]"
    assert "flashing" in failed(check(films.clean(tmp_path / "strobe.mov", video=v)))


def test_legal_range_only_for_broadcast(tmp_path: Path) -> None:
    v = "nullsrc=s=320x180:r=25:d=6,geq=lum='if(lt(X,160),252,4+mod(N,40))':cb=128:cr=128[v]"
    f = films.clean(tmp_path / "illegal.mov", video=v)
    assert "legal range" not in check(f)
    assert "legal range" in failed(check(f, deliverable={"name": "tv", "width": 320, "height": 180, "fps": 25, "broadcast": True}))


def test_interlace(tmp_path: Path) -> None:
    v = f"testsrc2=size={films.W}x{films.H}:rate=50,trim=duration=6,tinterlace=interleave_top,setpts=N/25/TB,format=yuv420p[v]"
    assert "interlace" in failed(check(films.clean(tmp_path / "i.mov", video=v)))


def test_audio_pop(tmp_path: Path) -> None:
    f = films.clean(
        tmp_path / "pop.mov",
        audio="sine=frequency=110:sample_rate=48000,atrim=duration=6,volume='if(between(t,2,2.001),12,2)':eval=frame,asetnsamples=48,volume=1[s]",
    )
    raw = qa.sound(f)
    at = 2 * qa.RATE
    raw[at : at + 8] = type(raw)("h", [30000, -30000] * 4)  # a click exactly at the cut
    assert "audio pop" in {r["id"] for r in qa.check_pops(raw, films.plan(), qa.LIMITS) if r["pass"] is False}
    faded = films.plan()
    faded["clips"][0]["fades"], faded["clips"][1]["fades"] = {"out": 2}, {"in": 2}
    assert all(r["pass"] for r in qa.check_pops(raw, faded, qa.LIMITS))


# ------------------------------------------------------------------------------------ words
TALK = {
    "segments": [
        {
            "words": [
                {"word": w, "start": n * 0.5 + 0.05, "end": n * 0.5 + 0.45}
                for n, w in enumerate(["the", "quick", "brown", "fox", "jumps", "over", "the", "lazy", "dog", "today"])
            ]
        }
    ]
}


def talk_plan() -> dict[str, Any]:
    p = films.plan()
    p["clips"] = [{"id": "a", "source": "s1", "src_in": 0, "src_out": 125, "record": 0, "track": {"type": "video", "index": 1}, "reason": "r"}]
    return p


def words(heard: list[str] | None, shift: float = 0) -> list[dict[str, Any]]:
    wanted = briefs.planned_words(talk_plan(), {"s1": TALK})
    data = (
        None
        if heard is None
        else {"segments": [{"words": [{"word": w, "start": n * 0.5 + 0.05 + shift, "end": n * 0.5 + 0.45 + shift} for n, w in enumerate(heard)]}]}
    )
    return qa.check_words(data, wanted, talk_plan(), qa.LIMITS, "no packages")


def test_words_that_are_missing_or_late() -> None:
    said = ["the", "quick", "brown", "fox", "jumps", "over", "the", "lazy", "dog", "today"]
    assert all(r["pass"] for r in words(said))
    assert all(r["pass"] for r in words([*said[:3], "Fox!", *said[4:]]))
    lost = [r for r in words([*said[:3], *said[5:]]) if r["pass"] is False]
    assert lost[0]["severity"] == "high" and "fox jumps" in lost[0]["evidence"] and lost[0]["timecode"] == "00:00:01.550"
    assert [r["severity"] for r in words([*said[:3], *said[4:]]) if r["pass"] is False and r["id"] == "words"] == ["low"]
    assert any(r["id"] == "speech in time" and r["pass"] is False for r in words(said, shift=0.4))
    assert words(None)[0]["pass"] is None and "no packages" in words(None)[0]["evidence"]
    assert qa.check_words(None, [], talk_plan(), qa.LIMITS, "")[0]["pass"] is True


def test_cuts_inside_words() -> None:
    p = talk_plan()
    p["clips"][0].update(src_in=6, src_out=125)  # 0.24 s is in the middle of "the"
    rows = [r for r in qa.check_cut_words(p, {"s1": TALK}) if r["pass"] is False]
    assert len(rows) == 1 and "'the'" in rows[0]["evidence"] and "start" in rows[0]["evidence"]
    assert qa.check_cut_words(p, {}) == []


# ------------------------------------------------------------------------------------ overlays
def test_overlays_and_safe_zone() -> None:
    p = films.plan(titles=[{"id": "t", "template": "title_card", "text": "Hi", "start": 10, "duration": 50}])
    b = briefs.full(films.brief(captions={"safe_zone": "tiktok"}))

    def box(value: Any, **kw: Any) -> list[dict[str, Any]]:
        return qa.check_overlays([{"name": "t", "place": "middle", "frame": 30, "box": value, "black": False, **kw}], p, b)

    assert box([0.2, 0.3, 0.8, 0.5])[0]["pass"] is True
    assert box([0.2, 0.7, 0.95, 0.9])[0]["id"] == "safe zone" and box([0.2, 0.7, 0.95, 0.9])[0]["pass"] is False
    assert box(None)[0]["pass"] is False and box([0, 0, 1, 1], black=True)[0]["pass"] is False
    assert box([0, 0, 1, 1])[0]["pass"] is True  # a full picture, such as b-roll, is not a text
    assert qa.check_overlays(None, p, b)[0]["pass"] is None and qa.check_overlays(None, films.plan(), b) == []


# ------------------------------------------------------------------------------------ deciding
def passed(*bad: str, eyes: bool = True, severity: str = "high") -> dict[str, Any]:
    rows = [qa.row(x, x not in bad, severity) for x in ("a", "b", "c", "d", "e")]
    return {"checks": rows, "problems": qa.problems(rows, []), "eyes": eyes}


def test_stop_rules() -> None:
    lim = {"revise_passes": 3, "minutes": 60, "renders": 8}

    def say(*history: dict[str, Any], minutes: float = 1, renders: int = 1) -> str:
        return str(qa.decide(list(history), lim, minutes, renders)["verdict"])

    assert say() == "NOT_CHECKED"
    assert say(passed(eyes=False)) == "LOOK" and say(passed()) == "PASS"
    assert say(passed("a", severity="low")) == "PASS"  # only small things are left
    assert say(passed("a", "b")) == "REVISE"
    assert say(passed("a", "b", "c"), passed("a", "b")) == "REVISE"
    assert say(passed("a", "b"), passed("a", "b")) == "STOP"  # no progress
    assert say(passed("a", "b", "c"), passed("d")) == "STOP"  # something got worse
    assert say(passed("a", "b", "c", "d", "e"), passed("a", "b", "c", "d"), passed("a", "b", "c"), passed("a", "b")) == "STOP"  # three passes
    assert say(passed("a", "b"), minutes=99) == "STOP" and say(passed("a", "b"), renders=8) == "STOP"
    assert say(passed("a", "b"), passed()) == "PASS"


def test_what_eyes_see_counts() -> None:
    rows = [qa.row("a", True)]
    found = qa.problems(
        rows, [{"problem": "wrong name", "severity": "high", "timecode": "00:00:03.000"}, {"problem": "a bit dark", "severity": "low"}]
    )
    assert [p["what"] for p in found] == ["wrong name", "a bit dark"]
    assert (
        qa.decide([{"checks": rows, "problems": found, "eyes": True}], {"revise_passes": 3, "minutes": 60, "renders": 8}, 1, 1)["verdict"] == "REVISE"
    )


def test_times() -> None:
    assert qa.clock(3661.5) == "01:01:01.500" and qa.second_of("01:01:01.500") == 3661.5 and qa.second_of(None) == 0


def test_own_program(film: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def run(spec: dict[str, Any]) -> Any:
        f = tmp_path / "spec.json"
        f.write_text(json.dumps(spec), encoding="utf-8")
        monkeypatch.setattr("sys.argv", ["qa_run", str(f)])
        code = qa_run.main()
        return json.loads(capsys.readouterr().out) if code == 0 else code

    levels = run({"do": "levels", "path": str(film), "has_video": True, "has_audio": True})
    assert levels["scenes"] == [2.0, 4.0] and abs(levels["seconds"] - 6) < 0.1
    spec = {
        "do": "checks",
        "path": str(film),
        "plan": films.plan(),
        "brief": films.brief(),
        "deliverable": None,
        "proxy": True,
        "transcripts": {},
        "heard": None,
        "heard_why": "",
        "boxes": None,
        "scenes": {},
    }
    assert all(r["pass"] for r in run(spec)["checks"])
    bad = tmp_path / "bad.mov"
    bad.write_text("x")
    assert run({**spec, "path": str(bad)}) == 1
