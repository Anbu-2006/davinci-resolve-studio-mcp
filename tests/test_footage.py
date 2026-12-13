"""Phase 5.1/5.3: understand footage on generated media (R33): text first, shot records, cache by file hash, the job tool."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import footage, testmedia

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("footage")
    manifest = testmedia.make("walkthrough", d / "media", short=True)
    files = [str(p) for p in sorted((d / "media").iterdir()) if p.suffix.lower() in footage.VIDEO + footage.AUDIO]
    args = {
        "files": files,
        "source_dir": str(d / "media"),
        "out_dir": str(d / "out"),
        "cache_dir": str(d / "cache"),
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
    }
    t = time.time()
    first = footage.understand(args)
    took = time.time() - t
    return {"dir": d, "args": args, "first": first, "took": took, "manifest": manifest}


def test_shots_match_the_known_cuts_and_facts(made: dict[str, Any]) -> None:
    data = json.loads(Path(made["first"]["json"]).read_text(encoding="utf-8"))
    by = {r["clip_id"]: r for r in data["files"]}
    truth = next(f for f in made["manifest"]["files"] if f["kind"] == "walkthrough")["ground_truth"]
    walk = by["RSMCP_walkthrough_A"]
    starts = [s["start_s"] for s in walk["shots"]][1:]
    assert len(starts) == len(truth["cuts"]) and all(abs(a - b) < 0.1 for a, b in zip(starts, truth["cuts"])), starts
    hlg = by["RSMCP_vertical_hlg_A"]["facts"]
    assert hlg["hdr"] and hlg["rotation"] in (90, -90) and hlg["shown"] == [360, 640] and hlg["vertical"]
    assert by["RSMCP_speech_en"]["facts"]["video"] is False and by["RSMCP_speech_en"]["sound"]["lufs"] is not None
    for r in data["files"]:
        for s in r["shots"]:
            assert footage.validate(s) == [], s


def test_the_report_is_small_text_and_names_what_is_missing(made: dict[str, Any]) -> None:
    md = Path(made["first"]["report"]).read_text(encoding="utf-8")
    assert made["first"]["report_kb"] < 15 and "| shot | in | out |" in md and "00:00:01:15" in md
    assert "dependency card" in md and "Florence-2" in md  # model fields are null until installed, and it says so


def test_a_second_run_uses_the_cache(made: dict[str, Any]) -> None:
    t = time.time()
    again = footage.understand(made["args"])
    assert again["from_cache"] == again["files"] and time.time() - t < max(1.0, made["took"] / 2)


def test_words_of_an_existing_transcript_land_in_their_shot(tmp_path: Path, made: dict[str, Any]) -> None:
    walk = next(Path(f) for f in made["args"]["files"] if "walkthrough" in f)
    tr = tmp_path / "transcripts"
    tr.mkdir()
    (tr / f"{walk.stem}_en.json").write_text(json.dumps({"segments": [{"start": 1.6, "end": 2.4, "text": "this is the kitchen"}]}), encoding="utf-8")
    r = footage.analyse(walk, "h", made["args"]["ffmpeg"], made["args"]["ffprobe"], tmp_path / "c", tr)
    assert [s["transcript"][0]["text"] for s in r["shots"] if s["transcript"]] == ["this is the kitchen"] and r["transcribed"]


def test_the_tool_queues_a_job_and_reads_the_report(box: Any, made: dict[str, Any], tmp_path: Path) -> None:
    b = box()
    b.rt.jobq.start_worker = False  # the job is only queued in tests
    work = tmp_path / "work"
    (work / "clips").mkdir(parents=True)
    shutil.copy(next(f for f in made["args"]["files"] if "walkthrough" in f), work / "clips")
    b.rt.config.work_root = work
    started = b.call("understand_footage", action="start", folder="work:clips", name="walk")
    assert started["ok"] and started["files"] == 1 and started["job"]["state"] == "queued", started
    assert b.call("understand_footage", action="status", job=started["job"]["id"])["job"]["id"] == started["job"]["id"]
    assert b.code("understand_footage", action="report", name="nothing") == "NOT_FOUND"
    out = work / "footage_reports" / "walk"
    (out / "footage_report.md").write_text("# Footage report\n", encoding="utf-8")
    assert b.call("understand_footage", action="report", name="walk")["report"].startswith("# Footage report")


def test_scan_does_not_enqueue_linked_files_or_directories(tmp_path: Path) -> None:
    source = tmp_path / "media"
    nested = source / "sub"
    nested.mkdir(parents=True)
    approved = nested / "RSMCP_clip.mov"
    approved.touch()
    try:
        (source / "file.mov").symlink_to(approved)
        (source / "dir").symlink_to(nested, target_is_directory=True)
    except OSError:
        pytest.skip("creating links requires OS permission")
    assert footage.scan_files(source, 10) == [approved]


def test_worker_rejects_a_source_outside_the_queued_directory(tmp_path: Path) -> None:
    from resolve_studio_mcp.errors import ResolveError

    source = tmp_path / "media"
    source.mkdir()
    out = tmp_path / "out"
    with pytest.raises(ResolveError, match="approved directory"):
        footage.understand({"files": [str(tmp_path / "missing.mov")], "source_dir": str(source),
                            "out_dir": str(out), "cache_dir": str(tmp_path / "cache")})  # fmt: skip
    assert not out.exists()


def test_a_reference_gives_style_numbers_and_a_rubric_band(made: dict[str, Any], tmp_path: Path) -> None:
    from resolve_studio_mcp import critique

    walk = next(f for f in made["args"]["files"] if "walkthrough" in f)
    args = {**made["args"], "files": [walk], "out_dir": str(tmp_path / "ref"), "style": True}
    footage.understand(args)
    prof = json.loads((tmp_path / "ref" / "RSMCP_walkthrough_A_style_profile.json").read_text(encoding="utf-8"))
    assert prof["cut_count"] == 3 and prof["cuts_per_minute"] == 30.0 and abs(prof["shot_median_s"] - 1.5) < 0.1
    assert prof["cuts_per_5s"][0] == 3 and "not_measured_yet" in prof and "file" not in prof  # numbers only, no media
    band = next(s for s in critique.rubric("other", "", 0, False, None, prof)["soft"] if s["id"] == "pacing")["band"]
    assert band == [21.0, 39.0]


def test_the_style_action_queues_a_job(box: Any, made: dict[str, Any], tmp_path: Path) -> None:
    b = box()
    b.rt.jobq.start_worker = False
    work = tmp_path / "work"
    (work / "ref").mkdir(parents=True)
    shutil.copy(next(f for f in made["args"]["files"] if "walkthrough" in f), work / "ref")
    b.rt.config.work_root = work
    out = b.call("understand_footage", action="style", folder="work:ref", name="ref")
    assert out["ok"] and out["files"] == 1
