"""analyze, fetch_media, stock, render_overlay, audio_premix, doctor. No test uses the network or the large analysis packages."""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import media_worker, mediatools, overlays, setup_cli
from resolve_studio_mcp.config import Config
from resolve_studio_mcp.errors import ResolveError
from resolve_studio_mcp.toolsets import ingest

NEEDS_FFMPEG = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="ffmpeg is not installed")


def make(path: Path, *args: str) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, str(path)], check=True, stdin=subprocess.DEVNULL)
    return path


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    sound = "sine=frequency=440:duration=3,volume=0:enable='between(t,1,2)'"
    return make(
        tmp_path / "my clip (1).mp4",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x180:rate=25:duration=3",
        "-f",
        "lavfi",
        "-i",
        sound,
        "-c:v",
        "mpeg4",
        "-c:a",
        "aac",
    )


def fake_worker(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answers: dict[str, Any], delay: float = 0) -> None:
    """A stand-in for the tools Python: a small script that prints a prepared answer."""
    script = tmp_path / "fake_worker.py"
    script.write_text(
        f"import json,sys,time\ntime.sleep({delay})\nanswers = json.loads({json.dumps(json.dumps(answers))})\nprint('loading model ...')\nprint(json.dumps(answers[sys.argv[1]]))\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mediatools, "tools_python", lambda config: sys.executable)
    monkeypatch.setattr(mediatools, "WORKER", script)


WORDS = {"language": "en", "seconds": 3.0, "srt": "x.srt", "segments": [{"start": 0, "end": 2, "text": "Um, hello uh there", "words": [
    {"start": 0, "end": 0.2, "word": "Um,", "p": 0.9}, {"start": 0.3, "end": 0.6, "word": "hello", "p": 0.9}, {"start": 0.7, "end": 0.9, "word": "uh", "p": 0.9},
    {"start": 1, "end": 1.2, "word": "there", "p": 0.9}]}]}  # fmt: skip


# ------------------------------------------------------------------------------------ analyze
@NEEDS_FFMPEG
def test_probe(box: Any, clip: Path) -> None:
    d = box().call("analyze", action="probe", source=str(clip))
    assert d["video"]["fps"] == 25 and d["video"]["width"] == 320 and d["video"]["constant_frame_rate"] and d["audio"] and abs(d["seconds"] - 3) < 0.1


@NEEDS_FFMPEG
def test_silence_and_loudness(box: Any, clip: Path) -> None:
    b = box()
    d = b.call("analyze", action="silence", source=str(clip), min_silence=0.5)
    assert d["finished"] and len(d["silence"]) == 1 and abs(d["silence"][0]["from"] - 1) < 0.2
    assert b.call("analyze", action="silence", source=str(clip), min_silence=0.5)["from_memory"]
    d = b.call("analyze", action="loudness", source=str(clip))
    assert d["lufs"] is not None and Path(d["file"]).is_file() and d["made_by"] in ("ffmpeg", "ffmpeg-skill")


@NEEDS_FFMPEG
def test_proxy(box: Any, clip: Path) -> None:
    b = box()
    d = b.call("analyze", action="proxy", source=str(clip))
    out = b.call("analyze", action="probe", source=d["proxy"])
    assert out["video"]["codec_name"] == "h264" and out["video"]["constant_frame_rate"]
    assert clip.is_file()


def test_ffmpeg_skill_is_used_when_it_is_there(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    skill = tmp_path / "ffmpeg-skill" / "scripts"
    skill.mkdir(parents=True)
    (skill / "silence.py").write_text("import json;print('note');print(json.dumps({'silence':[{'start':1,'end':2}]}))", encoding="utf-8")
    (skill / "loudness.py").write_text("import json;print(json.dumps({'input_i':-20.5}))", encoding="utf-8")
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_FFMPEG_SKILL", str(skill.parent))
    (tmp_path / "a.wav").write_text("x")
    b = box()
    d = b.call("analyze", action="silence", source=str(tmp_path / "a.wav"))
    assert d["made_by"] == "ffmpeg-skill" and d["silence"] == [{"start": 1, "end": 2}]
    assert b.call("analyze", action="loudness", source=str(tmp_path / "a.wav"))["input_i"] == -20.5


def test_worker_actions(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_worker(monkeypatch, tmp_path, {
        "transcribe": {"ok": True, "result": WORDS}, "scenes": {"ok": True, "result": {"scenes": [{"start": 0, "end": 1}], "count": 1}},
        "beats": {"ok": True, "result": {"bpm": 120.0, "beats": [n / 2 for n in range(40)], "strength": [1.0] * 40}},
        "faces": {"ok": True, "result": {"samples": [{"t": 0, "faces": []}], "with_faces": 0, "detector": "opencv", "fps": 25}}})  # fmt: skip
    (tmp_path / "a.mov").write_text("x")
    b = box()
    src = str(tmp_path / "a.mov")
    assert b.code("analyze", action="fillers", source=src) == "BAD_ARGUMENTS"  # needs the words first
    d = b.call("analyze", action="transcribe", source=src)
    assert d["segments"][0]["text"].startswith("Um") and json.loads(Path(d["file"]).read_text(encoding="utf-8"))["language"] == "en"
    assert [f["word"] for f in b.call("analyze", action="fillers", source=src)["fillers"]] == ["Um,", "uh"]
    assert b.call("analyze", action="scenes", source=src)["count"] == 1
    assert b.call("analyze", action="faces", source=src)["detector"] == "opencv"
    page = b.call("analyze", action="beats", source=src, limit=10)
    assert len(page["beats"]) == len(page["strength"]) == 10 and page["total"] == 40 and page["next_cursor"] == 10
    assert b.call("analyze", action="beats", source=src, limit=10, cursor=30)["beats"][0] == 15.0


def test_a_long_job_goes_on(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_worker(monkeypatch, tmp_path, {"scenes": {"ok": True, "result": {"scenes": [], "count": 0}}}, delay=2.5)
    (tmp_path / "a.mov").write_text("x")
    b = box()
    d = b.call("analyze", action="scenes", source=str(tmp_path / "a.mov"), wait_seconds=1)
    assert d["finished"] is False and d["job_id"]
    assert b.call("analyze", action="scenes", job_id=d["job_id"], wait_seconds=20)["count"] == 0
    assert b.code("analyze", action="scenes", job_id="job-nothing") == "NOT_FOUND"


@pytest.mark.parametrize("action", ["transcribe", "scenes", "beats", "faces"])
def test_missing_packages_say_how_to_get_them(box: Any, tmp_path: Path, action: str, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "a.mov").write_text("x")
    b = box()
    out = b.envelope("analyze", action=action, source=str(tmp_path / "a.mov"))
    assert out["error"]["code"] == "DEPENDENCY_MISSING" and "--install-tools" in out["error"]["fix"]
    fake_worker(monkeypatch, tmp_path, {action: {"ok": False, "code": "DEPENDENCY_MISSING", "message": "The package x is not installed."}})
    assert b.code("analyze", action=action, source=str(tmp_path / "a.mov")) == "DEPENDENCY_MISSING"


def test_missing_ffmpeg(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("resolve_studio_mcp.mediacheck.shutil.which", lambda n: None)
    monkeypatch.setattr(mediatools, "ffmpeg_skill", lambda n: None)
    (tmp_path / "a.mov").write_text("x")
    b = box()
    for action in ("probe", "silence", "loudness", "proxy"):
        assert b.code("analyze", action=action, source=str(tmp_path / "a.mov")) == "DEPENDENCY_MISSING"
    assert b.code("audio_premix", voice=str(tmp_path / "a.mov"), music=str(tmp_path / "a.mov")) == "DEPENDENCY_MISSING"


def test_only_local_files(box: Any) -> None:
    b = box()
    for bad in ("https://example.com/a.mp4", "concat:a|b", "C:/nothing.mov", ""):
        assert b.code("analyze", action="probe", source=bad) in ("NOT_FOUND", "BAD_ARGUMENTS")


def test_media_pool_clip_as_source(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_worker(monkeypatch, tmp_path, {"scenes": {"ok": True, "result": {"scenes": [], "count": 0}}})
    (tmp_path / "pool.mov").write_text("x")
    b = box()
    c = b.app.project.pool.root.clips[0]
    assert b.code("analyze", action="scenes", source=f"mpi:{c.uid}") in ("NOT_FOUND", "BAD_ARGUMENTS")
    c.props["File Path"] = str(tmp_path / "pool.mov")
    assert b.call("analyze", action="scenes", source=f"mpi:{c.uid}")["count"] == 0


def test_too_many_jobs(tmp_path: Path) -> None:
    jobs = mediatools.Jobs(Config(data_dir=tmp_path))
    wait = [sys.executable, "-c", "import time;time.sleep(20)"]
    try:
        for _ in range(jobs.LIMIT):
            jobs.start("x", wait, lambda t: {})
        with pytest.raises(ResolveError, match="running"):
            jobs.start("x", wait, lambda t: {})
    finally:
        jobs.stop_all()


def test_keys_are_not_given_to_other_programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_PEXELS_KEY", "secret-key")
    jobs = mediatools.Jobs(Config(data_dir=tmp_path))
    job = jobs.start(
        "x",
        [sys.executable, "-c", "import os;print('{\"n\":%d}' % sum('_KEY' in k and 'RESOLVE_STUDIO' in k for k in os.environ))"],
        mediatools.json_in,
    )
    job.proc.wait(30)
    assert job.done() and job.answer == {"n": 0}


# ------------------------------------------------------------------------------------ worker functions that need no packages
def test_worker_program(tmp_path: Path) -> None:
    args = tmp_path / "a.json"
    args.write_text(json.dumps({"path": "x", "out_dir": str(tmp_path)}), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, "-I", str(mediatools.WORKER), "scenes", str(args)], capture_output=True, text=True, stdin=subprocess.DEVNULL
    )
    answer = json.loads(res.stdout.strip().splitlines()[-1])
    assert answer["ok"] is False and answer["code"] in ("DEPENDENCY_MISSING", "CALL_FAILED")
    assert media_worker.stamp(3661.5) == "01:01:01,500"


@NEEDS_FFMPEG
def test_normalise_makes_a_constant_frame_rate(clip: Path) -> None:
    a = {"ffmpeg": shutil.which("ffmpeg"), "ffprobe": shutil.which("ffprobe")}
    out = media_worker.normalise(clip, a)
    facts = ingest.probe(out)
    assert out.suffix == ".mp4" and facts["video"]["constant_frame_rate"] and facts["audio"][0]["sample_rate"] == "48000"
    assert ingest.probe(media_worker.normalise(clip, {**a, "codec": "dnxhr"}))["video"]["codec_name"] == "dnxhd"


# ------------------------------------------------------------------------------------ fetch_media
def test_network_tools_are_off(box: Any) -> None:
    b = box()
    for name in ("fetch_media", "stock"):
        assert name not in b.server.specs and b.code(name) == "FEATURE_DISABLED"


def test_fetch_needs_rights(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[Any] = []
    monkeypatch.setattr(mediatools.Jobs, "worker", lambda *a: started.append(a))
    b = box(enable_network=True)
    url = "https://example.com/v"
    assert b.code("fetch_media", url=url) == "BAD_ARGUMENTS"  # action='check' comes first
    for bad in ("file:///c:/a", "http://localhost/x", "http://127.0.0.1/x", "http://10.0.0.5/x", "--exec=calc", "https://user:pw@example.com/a", ""):
        assert b.code("fetch_media", url=bad, rights_confirmed=True) == "BAD_ARGUMENTS", bad
    b.rt.stock[f"info:{url}"] = {"title": "T", "channel": "Someone", "license": None}
    assert b.code("fetch_media", url=url) == "LICENSE_BLOCKED"
    assert b.code("fetch_media", url=url, license="licensed", rights_confirmed=True) == "LICENSE_BLOCKED"  # no proof file
    proof = tmp_path / "permission.pdf"
    proof.write_text("yes")
    assert b.code("fetch_media", url=url, license="permission", rights_confirmed=True, proof_file=str(proof)) == "LICENSE_BLOCKED"  # needs a credit
    assert not started


@NEEDS_FFMPEG
def test_fetch_writes_the_licence_list(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    got = tmp_path / "v_cfr.mp4"
    got.write_text("video")
    fake_worker(
        monkeypatch, tmp_path, {"fetch": {"ok": True, "result": {"file": str(got), "title": "T", "author": "Ann", "page": "https://example.com/v"}}}
    )
    b = box(enable_network=True)
    b.rt.stock["info:https://example.com/v"] = {
        "title": "T",
        "channel": "Ann",
        "license": "Creative Commons Attribution license (reuse allowed)",
        "webpage_url": "https://example.com/v",
    }
    d = b.call("fetch_media", url="https://example.com/v")
    assert d["license"]["license"] == "cc-by" and d["license"]["sha256"]
    rows = b.call("stock", action="licenses")["files"]
    assert rows[0]["attribution"] == '"T" by Ann (https://example.com/v), CC BY' and rows[0]["source_url"] == "https://example.com/v"
    assert '"T" by Ann' in b.call("stock", action="credits")["text"]


# ------------------------------------------------------------------------------------ stock
ANSWERS = {
    "api.pexels.com": {"videos": [{"id": 7, "url": "https://www.pexels.com/video/sea-7/", "duration": 9, "user": {"name": "Bo"}, "video_files": [
        {"file_type": "video/mp4", "width": 640, "height": 360, "link": "https://videos.pexels.com/s.mp4"}, {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://videos.pexels.com/l.mp4"}]}]},
    "pixabay.com": {"hits": [{"id": 8, "pageURL": "https://pixabay.com/videos/8/", "tags": "wood", "duration": 5, "user": "Cy", "videos": {"large": {"url": ""}, "medium": {"url": "https://cdn.pixabay.com/m.mp4", "width": 1920, "height": 1080}}}]},
    "freesound.org": {"results": [
        {"id": 9, "name": "rain", "username": "Di", "license": "http://creativecommons.org/licenses/by-nc/4.0/", "duration": 3, "previews": {"preview-hq-ogg": "https://cdn.freesound.org/p9.ogg"}},
        {"id": 10, "name": "wind", "username": "Di", "license": "Attribution", "duration": 3, "previews": {"preview-hq-ogg": "https://cdn.freesound.org/p10.ogg"}}]},
}  # fmt: skip


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, str]]]:
    """A stand-in for the internet. Remembers each address and its headers."""
    seen: list[tuple[str, dict[str, str]]] = []

    def open_url(url: str, hosts: tuple[str, ...], headers: dict[str, str] | None = None, timeout: float = 30) -> Any:
        mediatools.check_host(url, hosts)
        seen.append((url, headers or {}))
        host = url.split("/")[2]
        return io.BytesIO(json.dumps(ANSWERS[host]).encode() if host in ANSWERS and "?" in url else b"media bytes")

    monkeypatch.setattr(mediatools, "open_url", open_url)
    for p in ("PEXELS", "PIXABAY", "FREESOUND"):
        monkeypatch.setenv(f"RESOLVE_STUDIO_MCP_{p}_KEY", f"key-{p.lower()}")
    return seen


def test_stock_search_and_download(box: Any, net: list[Any]) -> None:
    b = box(enable_network=True)
    r = b.call("stock", action="search", provider="pexels", query="the sea")["results"][0]
    assert r["id"] == "pexels:7" and r["width"] == 1920 and "file" not in r and net[0][1]["Authorization"] == "key-pexels"
    d = b.call("stock", action="download", item="pexels:7")
    assert Path(d["file"]).read_bytes() == b"media bytes" and d["warning"] and d["license"]["commercial_use"]
    assert b.call("stock", action="search", provider="pixabay", query="wood")["results"][0]["author"] == "Cy"
    n = len(net)
    b.call("stock", action="search", provider="pixabay", query="wood")
    assert len(net) == n  # asked only once in 24 hours
    ledger = (b.config.output_dir / "media" / "ledger.json").read_text(encoding="utf-8")
    assert "key-" not in ledger and "sha256" in ledger


def test_non_commercial_sounds_are_refused(box: Any, net: list[Any]) -> None:
    b = box(enable_network=True)
    rows = b.call("stock", action="search", provider="freesound", query="rain")["results"]
    assert [r["allowed"] for r in rows] == [False, True]
    assert b.code("stock", action="download", item="freesound:9") == "LICENSE_BLOCKED"
    assert b.call("stock", action="download", item="freesound:9", commercial=False)["ok"]
    d = b.call("stock", action="download", item="freesound:10")
    assert "wind" in Path(d["credits_file"]).read_text(encoding="utf-8")
    assert b.code("stock", action="download", item="freesound:99") == "NOT_FOUND"


def test_stock_without_a_key(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RESOLVE_STUDIO_MCP_PEXELS_KEY", raising=False)
    assert box(enable_network=True).code("stock", action="search", query="x") == "DEPENDENCY_MISSING"


def test_downloads_only_from_the_provider() -> None:
    for bad in ("http://videos.pexels.com/a", "https://evil.com/a", "https://pexels.com.evil.com/a", "https://evilpexels.com/a"):
        with pytest.raises(ResolveError):
            mediatools.check_host(bad, ("pexels.com",))
    mediatools.check_host("https://videos.pexels.com/a", ("pexels.com",))


# ------------------------------------------------------------------------------------ overlays
def test_overlay_page() -> None:
    for style in overlays.STYLES:
        text = overlays.page({"style": style, "text": 'A <b>"x"</b>', "subtext": "s", "width": 1080, "height": 1920, "fps": 30, "duration": 3})
        assert 'data-composition-id="root"' in text and "window.__timelines['root']=tl" in text and "<b>" not in text and "{" + "text}" not in text
        assert text.count("<div") == text.count("</div>")
    with pytest.raises(ResolveError):
        overlays.page({"style": "title", "color": "red;}</style><script>", "width": 1, "height": 1, "fps": 1, "duration": 1})


def test_overlay_rules(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    assert b.code("render_overlay", spec={"style": "title", "text": "Hi"}) == "FEATURE_DISABLED"  # loads GSAP from the internet
    assert b.code("render_overlay", spec={"html": "<p>no composition</p>"}) == "BAD_ARGUMENTS"
    assert b.code("render_overlay", spec={"style": "title"}, format="webm") == "BAD_ARGUMENTS"
    monkeypatch.setattr(overlays.shutil, "which", lambda n: None)
    assert b.code("render_overlay", spec={"html": '<div data-composition-id="r"></div>'}) == "DEPENDENCY_MISSING"


@NEEDS_FFMPEG
@pytest.mark.parametrize("pixels,word", [("yuva444p10le", "verified"), ("yuv422p10le", "mismatch")])
def test_overlay_is_checked_for_transparency(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pixels: str, word: str) -> None:
    src = make(
        tmp_path / "o.mov",
        "-f",
        "lavfi",
        "-i",
        "color=red@0.5:size=64x64:duration=0.2,format=rgba",
        "-c:v",
        "prores_ks",
        "-profile:v",
        "4444" if "yuva" in pixels else "2",
        "-pix_fmt",
        pixels,
    )
    monkeypatch.setattr(
        overlays,
        "command",
        lambda config, project, out, fmt, fps: [sys.executable, "-c", "import shutil,sys;shutil.copy(sys.argv[1],sys.argv[2])", str(src), str(out)],
    )
    d = box().call("render_overlay", spec={"html": '<div data-composition-id="r"></div>'}, file_name="my overlay")
    assert d["verification"] == word and d["check"]["codec"] == "prores" and Path(d["file"]).name.startswith("my_overlay")


# ------------------------------------------------------------------------------------ ducking
@NEEDS_FFMPEG
@pytest.mark.parametrize("mix", [False, True])
def test_music_goes_down_under_speech(box: Any, tmp_path: Path, mix: bool) -> None:
    voice = make(tmp_path / "voice.wav", "-f", "lavfi", "-i", "sine=frequency=300:duration=6,volume=enable='lt(t,3)':volume=0")
    music = make(tmp_path / "music.wav", "-f", "lavfi", "-i", "sine=frequency=900:duration=6,volume=0.8")
    d = box().call("audio_premix", voice=str(voice), music=str(music), mix=mix, music_db=0)
    out = Path(d["file"])
    assert out.is_file() and abs(d["seconds"] - 6) < 0.2

    def level(start: float) -> float:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-ss", str(start), "-t", "1.5", "-i", str(out), "-af", "highpass=f=700,volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
        )
        return float(re.search(r"mean_volume: (-?[\d.]+)", res.stderr).group(1))

    assert level(1) - level(4) > 3  # quieter while someone speaks


@NEEDS_FFMPEG
def test_music_longer_than_the_voice_is_not_cut_off(box: Any, tmp_path: Path) -> None:
    """The music stopped where the voice ended: a song of 12 seconds became 3 seconds or less."""
    voice = make(tmp_path / "voice.wav", "-f", "lavfi", "-i", "sine=frequency=300:duration=3")
    music = make(tmp_path / "music.wav", "-f", "lavfi", "-i", "sine=frequency=900:duration=12,volume=0.8")
    for _ in range(3):  # it depended on timing
        d = box().call("audio_premix", voice=str(voice), music=str(music), mix=False, music_db=0)
        assert abs(d["seconds"] - 12) < 0.05, d


# ------------------------------------------------------------------------------------ setup
def test_doctor_and_install_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_DATA_DIR", str(tmp_path))
    ran: list[Any] = []
    monkeypatch.setattr(setup_cli.subprocess, "run", lambda cmd, **k: ran.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    assert setup_cli.main(["--install-tools"], ask=lambda q: "n") == 1 and ran == []
    asked: list[str] = []
    monkeypatch.setattr(setup_cli, "fetch", lambda url: asked.append(url) or b"not the model")
    assert setup_cli.main(["--install-tools"], ask=lambda q: "y") == 0 and any("faster-whisper>=1.1" in c for c in ran[-1])
    assert asked and "bge-small" in asked[0] and not list((tmp_path / "models").rglob("*.onnx"))  # wrong bytes are not kept
    monkeypatch.undo()
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_DATA_DIR", str(tmp_path))
    setup_cli.main(["doctor", "--no-probe", "--no-index"])
    text = capsys.readouterr().out
    assert "Analysis packages" in text and "--install-tools" in text and "HyperFrames" in text


def test_speech_falls_back_to_the_processor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a PC without the NVIDIA files the graphics card only fails while listening (cublas64_12.dll)."""
    from types import SimpleNamespace as N

    from resolve_studio_mcp import media_worker

    asked: list[str] = []

    class Model:
        def __init__(self, name: str, device: str, compute_type: str, local_files_only: bool) -> None:
            self.device = device
            asked.append(device)

        def transcribe(self, path: str, **k: Any) -> Any:
            def words() -> Any:
                if self.device != "cpu":
                    raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                yield N(start=0.0, end=1.0, text=" hello ", words=[N(start=0.0, end=0.5, word=" hello", probability=0.9)])

            return words(), N(language="en", duration=1.0)

    monkeypatch.setattr(media_worker, "need", lambda *a: N(WhisperModel=Model))
    res = media_worker.transcribe({"path": "x.wav", "out_dir": str(tmp_path)})
    assert asked == ["auto", "cpu"] and res["ran_on"] == "cpu" and res["segments"][0]["words"][0]["word"] == "hello"

    class Broken(Model):
        def transcribe(self, path: str, **k: Any) -> Any:
            raise ValueError("not a sound file")

    monkeypatch.setattr(media_worker, "need", lambda *a: N(WhisperModel=Broken))
    with pytest.raises(ValueError, match="not a sound file"):
        media_worker.transcribe({"path": "x.wav", "out_dir": str(tmp_path)})


def test_filler_times_come_from_the_sound() -> None:
    """Measured: the um sounds from 4.36 to 4.66, speech to text said 4.74 without a length."""
    from resolve_studio_mcp.toolsets.ingest import fillers_of, sounds_between

    def said(*w: tuple[float, float, str]) -> dict[str, Any]:
        return {"seconds": 7.3, "segments": [{"words": [{"start": a, "end": b, "word": x} for a, b, x in w]}]}

    words = said((3.14, 3.58, "video."), (4.74, 4.74, "Um,"), (5.18, 5.38, "first"))
    quiet = [(0.0, 0.13), (3.475, 4.362), (4.657, 5.1), (6.52, 1e9)]
    one = fillers_of(words, "en", quiet)["fillers"]
    assert one == [{"start": 4.362, "end": 4.657, "word": "Um,", "exact": True}]
    guess = fillers_of(words, "en", [])["fillers"][0]  # nothing known about the sound
    assert guess["exact"] is False and (guess["start"], guess["end"]) == (4.44, 5.04)
    kept = fillers_of(said((0, 1, "a"), (1.1, 1.5, "uh"), (1.6, 2, "b")), "en", [])["fillers"][0]
    assert (kept["start"], kept["end"], kept["exact"]) == (1.1, 1.5, False)
    assert fillers_of(said((0, 1, "a"), (1.0, 1.0, "um"), (1.0, 2, "b")), "en", [])["fillers"] == []  # no room between the words
    first = fillers_of(said((0.2, 0.2, "Um"), (1.0, 1.5, "so")), "en", [(0.0, 0.1), (0.4, 1.0)])["fillers"][0]
    assert (first["start"], first["end"]) == (0.1, 0.4)
    last = fillers_of(said((1.0, 1.5, "so"), (6.0, 6.0, "um")), "en", [(1.5, 6.1), (6.6, 1e9)])["fillers"][0]
    assert (last["start"], last["end"]) == (6.1, 6.6)
    assert sounds_between(0, 10, [(2, 3), (2.5, 4), (9.97, 20)]) == [(0, 2), (4, 9.97)]


@NEEDS_FFMPEG
def test_a_filler_can_be_cut_out_of_a_recording(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(
        tmp_path / "a.wav",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=300:duration=6,volume=enable='between(t,1,2)+between(t,2.4,4)+between(t,4.3,6)':volume=0",
    )
    words = [
        {"start": 0.1, "end": 1.0, "word": "so", "p": 1},
        {"start": 3.2, "end": 3.2, "word": "um", "p": 1},
        {"start": 4.0, "end": 4.3, "word": "then", "p": 1},
    ]
    heard = {"language": "en", "seconds": 6.0, "segments": [{"start": 0, "end": 4, "text": "x", "words": words}], "srt": "x"}
    fake_worker(monkeypatch, tmp_path, {"transcribe": {"ok": True, "result": heard}})
    b, src = box(), str(tmp_path / "a.wav")
    b.call("analyze", action="transcribe", source=src)
    d = b.call("analyze", action="fillers", source=src)
    assert len(d["fillers"]) == 1 and abs(d["fillers"][0]["start"] - 2.0) < 0.05 and abs(d["fillers"][0]["end"] - 2.4) < 0.05, d
    parts = b.call("plan_parts", action="cuts", analysis_file=d["file"], fps=24, source="a")  # the length comes with the file
    assert parts["count"] == 2 and abs(parts["seconds_before"] - parts["seconds_after"] - 0.4) < 0.1, parts


# ------------------------------------------------------------------------------------ speed
def test_parts_of_a_retime() -> None:
    from resolve_studio_mcp import retime

    ramp = retime.expand([{"start": 0, "end": 2, "speed": 1, "to_speed": 3}], 4)
    assert len(ramp) == retime.STEPS and ramp[0]["speed"] == 1.1 and ramp[-1]["speed"] == 2.9 and ramp[-1]["end"] == 2
    assert retime.length(retime.expand([{"start": 0, "end": 2, "speed": 0.5}, {"at": 1, "hold": 1.5}], 4)) == 5.5
    assert retime.tempo(8) == "atempo=2.000000,atempo=2.000000,atempo=2.000000" and retime.tempo(0.25).count("atempo") == 2
    for bad in (
        [],
        [{"start": 2, "end": 1}],
        [{"start": 0, "end": 9}],
        [{"speed": 0}],
        [{"speed": 99}],
        [{"at": 9, "hold": 1}],
        [{"speed": 1, "to_speed": 2, "reverse": True}],
    ):
        with pytest.raises(ResolveError):
            retime.expand(bad, 4)


@NEEDS_FFMPEG
@pytest.mark.parametrize(
    ("parts", "frames"),
    [
        ([{"start": 0, "end": 4, "speed": 2}], 48),
        ([{"start": 1, "end": 2, "speed": 0.5}], 48),
        ([{"start": 0, "end": 2}, {"at": 2, "hold": 1.5}, {"start": 2, "end": 4, "reverse": True}], 132),
        ([{"start": 0, "end": 4, "speed": 1, "to_speed": 4}], None),
    ],
)
@pytest.mark.parametrize("sound", [True, False])
def test_retime_makes_exactly_the_frames(box: Any, tmp_path: Path, parts: list[dict[str, Any]], frames: int | None, sound: bool) -> None:
    extra = ["-f", "lavfi", "-i", "sine=frequency=300:duration=4", "-shortest"] if sound else []
    src = make(tmp_path / "a.mov", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24:duration=4", *extra)
    before = src.read_bytes()
    d = box().call("retime_media", source=str(src), parts=parts, wait_seconds=60)
    assert d["finished"] and d["verify"] == "verified" and d["frames_made"] == d["frames_wanted"] == (frames or d["frames_wanted"]), d
    assert src.read_bytes() == before and Path(d["file"]).is_file()


@NEEDS_FFMPEG
def test_freeze_and_reverse_show_the_right_frames(box: Any, tmp_path: Path) -> None:
    from PIL import Image

    # a picture that gets brighter: frame n has the value 10 * n
    src = make(tmp_path / "a.mov", "-f", "lavfi", "-i", "nullsrc=size=64x36:rate=10:duration=2,format=gray,geq=lum='10*N'", "-c:v", "ffv1")

    def light(path: str, n: int) -> float:
        out = tmp_path / "f.png"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", path, "-vf", f"select=eq(n\\,{n})", "-frames:v", "1", "-pix_fmt", "gray", str(out)], check=True
        )
        return float(Image.open(out).getpixel((30, 18)))

    b = box()
    frozen = b.call("retime_media", source=str(src), parts=[{"at": 1.0, "hold": 1}], wait_seconds=60)["file"]
    assert abs(light(frozen, 0) - light(frozen, 9)) < 2 and abs(light(frozen, 0) - light(str(src), 10)) < 12
    back = b.call("retime_media", source=str(src), parts=[{"start": 0, "end": 2, "reverse": True}], wait_seconds=60)["file"]
    assert light(back, 1) > light(back, 10) > light(back, 18)


@NEEDS_FFMPEG
def test_master_audio_brings_a_file_to_its_target(box: Any, tmp_path: Path) -> None:
    """Loudness and true peak of a finished file, outside Resolve (its render settings have no loudness target, 0.4.1 Phase 2)."""
    quiet, film = tmp_path / "quiet.wav", tmp_path / "film.mp4"
    tone = "sine=frequency=440:duration=4,volume=0.05"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", tone, str(quiet)], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=gray:s=320x240:d=4",
            "-f",
            "lavfi",
            "-i",
            tone,
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(film),
        ],
        check=True,
    )
    b = box()
    r = b.call("master_audio", source=str(quiet), target_lufs=-14, true_peak=-1, wait_seconds=60)
    assert r["finished"] and r["verify"] == "verified" and abs(r["lufs"] + 14) <= 1 and r["true_peak"] <= -0.9 and r["before"]["lufs"] < -30
    v = b.call("master_audio", source=str(film), wait_seconds=60)
    assert v["verify"] == "verified" and v["file"].endswith(".mp4")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,width", "-of", "csv=p=0", v["file"]],
        capture_output=True,
        text=True,
        check=True,
    )
    assert probe.stdout.strip() == "h264,320"  # the picture is copied, not encoded again
    assert b.code("master_audio", source=str(tmp_path / "none.wav")) == "NOT_FOUND"
    # quiet speech with loud peaks (a phone clip: -24.9 LUFS, -2.9 dBTP): one gain cannot reach -14 under -1 dBTP, the limiter must work
    peaky = tmp_path / "peaky.wav"
    expr = r"0.03*sin(2*PI*440*t)+if(lt(mod(t\,1)\,0.002)\,0.7\,0)"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={expr}:d=6:s=48000", str(peaky)], check=True)
    p = b.call("master_audio", source=str(peaky), wait_seconds=60)
    assert p["mode"].startswith("limited (dynamic)") and p["verify"] == "verified" and abs(p["lufs"] + 14) <= 1 and p["true_peak"] <= -0.9, p
