"""W.3 typed recipes: shipped manifests only, typed parameters, pinned programs, no free-form ffmpeg, and real jobs on test media."""

from __future__ import annotations

import re
import shutil
import string
import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import mediarecipes, paths, worker
from resolve_studio_mcp.errors import ResolveError
from resolve_studio_mcp.toolsets.workbench import ladder

FORBIDDEN = re.compile(r"(movie=|amovie=|subtitles=|-safe|concat:|http|ftp|tcp)", re.I)


def test_every_manifest_is_typed_and_safe() -> None:
    recipes = mediarecipes.load()
    assert {"proxy_h264", "prores_proxy", "dnxhr_lb", "normalize_vfr_to_cfr", "extract_audio_wav48k", "hdr_to_sdr_preview",
            "thumbnails_contact_sheet", "silence_detect", "scene_detect", "beat_detect", "loudnorm_2pass"} <= set(recipes)  # fmt: skip
    for r in recipes.values():
        assert r["runner"] in ("ffmpeg", "ffprobe", "worker", "helper") and r["class"] in worker.LIMITS
        for p in r["params"].values():
            assert p["type"] in ("path_in", "path_out", "enum", "int", "float", "points")
        if r["runner"] == "ffmpeg":
            argv = r["argv"]
            assert argv[:2] == ["-protocol_whitelist", "file,pipe"], r["id"]
            assert not any(FORBIDDEN.search(str(a)) for a in argv), r["id"]
            names = {f for a in argv for _, f, _, _ in string.Formatter().parse(str(a)) if f}
            assert names <= set(r["params"]) | {"font"}, (r["id"], names - set(r["params"]))  # font: filled by the server


@pytest.fixture()
def roots(tmp_path: Path) -> paths.Roots:
    (tmp_path / "work").mkdir()
    (tmp_path / "footage").mkdir()
    (tmp_path / "footage" / "RSMCP_a.mov").write_bytes(b"x")
    return paths.Roots([paths.Root("footage", tmp_path / "footage", False), paths.Root("work", tmp_path / "work", True)])


def test_parameters_are_checked(roots: paths.Roots, tmp_path: Path) -> None:
    r = mediarecipes.load()["proxy_h264"]
    v = mediarecipes.check(r, {"in": "footage:RSMCP_a.mov", "height": 540}, roots)
    assert v["out"].endswith("RSMCP_a_proxy540.mp4") and (tmp_path / "work" / "proxies").is_dir()
    for bad in ({"in": "footage:RSMCP_a.mov", "height": 333}, {"in": "footage:../x.mov"}, {"in": "footage:RSMCP_a.mov", "vf": "movie=x"},
                {"in": "footage:RSMCP_a.mov", "out": "footage:x.mp4"}, {"in": "footage:RSMCP_a.mov", "out": "work:x.exe"}):  # fmt: skip
        with pytest.raises(ResolveError):
            mediarecipes.check(r, bad, roots)


def test_programs_are_pinned_and_batch_files_never_run(tmp_path: Path) -> None:
    exe, store = tmp_path / "tool.exe", tmp_path / "pins.json"
    exe.write_bytes(b"first")
    first = mediarecipes.pinned(exe, store)
    assert mediarecipes.pinned(exe, store) == first
    time.sleep(0.05)
    exe.write_bytes(b"swapped!")
    with pytest.raises(ResolveError) as e:
        mediarecipes.pinned(exe, store)
    assert "changed since it was pinned" in e.value.message
    bat = tmp_path / "x.bat"
    bat.write_text("echo", encoding="utf-8")
    with pytest.raises(ResolveError):
        mediarecipes.pinned(bat, store)


def test_the_whisper_ladder() -> None:
    assert ladder(8000, "en", "auto")["compute_type"] == "float16"
    assert ladder(3900, "ta", "auto") == {**ladder(3900, "ta", "auto"), "model": "large-v3", "compute_type": "int8_float16"}
    assert ladder(2500, "en", "auto")["model"] == "medium"
    for lang in ("ta", "hi", "de", "ja", "auto"):  # every language but English keeps the large model
        other = ladder(2500, lang, "auto")
        assert other["model"] == "large-v3" and other["device"] == "cpu", lang
    assert ladder(None, "en", "auto")["device"] == "cpu"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_a_real_proxy_and_contact_sheet_job(box: Any, tmp_path: Path) -> None:
    from resolve_studio_mcp import testmedia

    media = tmp_path / "work" / "testmedia" / "bars"
    testmedia.make("bars", media, short=True)
    b = box(work_root=tmp_path / "work")
    q = b.rt.jobq
    q.start_worker = False
    w = worker.Worker(q.folder, machine=lambda: worker.Machine(64_000, 8_000, 10**7))
    made = b.call("media_tool", recipe="proxy_h264", params={"in": "work:testmedia/bars/RSMCP_bars_A.mp4", "height": 540})
    sheet = b.call(
        "media_tool", recipe="thumbnails_contact_sheet", params={"in": "work:testmedia/bars/RSMCP_bars_A.mp4", "every_s": 1, "columns": 2, "rows": 1}
    )
    review = b.call("media_tool", recipe="review_proxy", params={"in": "work:testmedia/bars/RSMCP_bars_A.mp4"})
    ids = [made["job"]["id"], sheet["job"]["id"], review["job"]["id"]]
    end = time.monotonic() + 120
    while any(q.get(i)["state"] not in ("succeeded", "failed") for i in ids) and time.monotonic() < end:
        w.tick()
        time.sleep(0.3)
    for i in ids:
        j = q.get(i)
        assert j["state"] == "succeeded", (j, q.log(i))
        assert Path(j["outputs"][0]).is_file() and Path(j["outputs"][0]).stat().st_size > 1000
    assert b.code("media_tool", recipe="proxy_h264", params={"in": "work:testmedia/bars/RSMCP_bars_A.mp4", "height": 333}) == "BAD_ARGUMENTS"


def test_transcribe_dry_run_makes_no_job(box: Any, tmp_path: Path) -> None:
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "RSMCP_speech.wav").write_bytes(b"RIFF")
    b = box(work_root=tmp_path / "work")
    plan = b.envelope("transcribe", input="work:RSMCP_speech.wav", language="ta")
    assert plan.get("confirm_token") or (plan.get("result") or {}).get("confirm_token")
    assert b.rt.jobq.list() == []


def test_volume_curve_checks_its_points_and_builds_the_gain_itself(roots: paths.Roots) -> None:
    # Live 2026-12-16: a 46-point music fade could only become 30 fixed levels; Resolve's scripts cannot write volume keyframes.
    r = mediarecipes.load()["volume_curve"]
    v = mediarecipes.check(r, {"in": "footage:RSMCP_a.mov", "points": [[0, -6], [1.5, 0], [3, -20]]}, roots)
    assert v["out"].endswith("RSMCP_a_curve.wav") and v["points"].startswith("pow(10,(")
    assert set(v["points"]) <= set("pow(10,lgte*+-/)0123456789.t ")  # numbers and fixed functions only
    for bad in ([[0, 0]], [[0, 0], [0, 3]], [[1, 0], [0, 3]], [[0, 0], [1, 99]], [[0, 0], ["x", 1]], "0,0;1,3", [[0, 0, 1], [1, 3]]):
        with pytest.raises(ResolveError):
            mediarecipes.check(r, {"in": "footage:RSMCP_a.mov", "points": bad}, roots)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_volume_curve_really_changes_the_level(roots: paths.Roots, tmp_path: Path) -> None:
    import subprocess

    tone = tmp_path / "footage" / "RSMCP_tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", str(tone)], check=True)
    r = mediarecipes.load()["volume_curve"]
    v = mediarecipes.check(r, {"in": "footage:RSMCP_tone.wav", "points": [[0, 0], [2, 0], [2.5, -20], [4, -20]]}, roots)
    out = Path(v["out"])
    filt = next(a for a in r["argv"] if "volume=" in str(a)).replace("{points}", v["points"])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tone), "-af", filt, str(out)], check=True)

    def level(start: float) -> float:
        res = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(start), "-t", "1", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                             capture_output=True, text=True)  # fmt: skip
        return float(re.search(r"mean_volume: (-?[\d.]+) dB", res.stderr).group(1))

    assert abs((level(0.5) - level(3.0)) - 20) < 1.0  # 0 dB before the ramp, -20 dB after it
