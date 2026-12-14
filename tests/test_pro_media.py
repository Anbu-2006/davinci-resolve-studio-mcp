"""Pro upgrade M3: OGraf/Lottie placement, ProRes 4444 alpha overlays, the ffmpeg master and the safe DRX grade."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import alpha, ograf

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
SCRIPT = """export default class G extends HTMLElement {
  async load(p) { return { statusCode: 200 }; }
  async dispose() { return { statusCode: 200 }; }
  async playAction(p) { return { statusCode: 200 }; }
  async stopAction(p) { return { statusCode: 200 }; }
  async updateAction(p) { return { statusCode: 200 }; }
  async goToTime(t) { this._setFrame((t?.timestamp ?? 0) / 1000); return { statusCode: 200 }; }
  async setActionsSchedule(s) { this.s = s; return { statusCode: 200 }; }
  _setFrame(s) { this.style.opacity = String(Math.min(1, s / 0.3)); }
}
"""


def manifest(**over: Any) -> dict[str, Any]:
    base = {"$schema": ograf.SCHEMA_URL, "id": "rsmcp-lower-third", "name": "RSMCP lower third", "main": "graphic.mjs",
            "supportsRealTime": False, "supportsNonRealTime": True, "stepCount": 1, "v_bmd": {"duration": 4},
            "schema": {"type": "object", "properties": {"title": {"type": "string", "default": "Hello"}}}}  # fmt: skip
    return {**base, **over}


def ograf_folder(tmp: Path, script: str = SCRIPT, **over: Any) -> Path:
    folder = tmp / "RSMCP-lower-third"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "RSMCP-lower-third.ograf.json").write_text(json.dumps(manifest(**over)), encoding="utf-8")
    (folder / "graphic.mjs").write_text(script, encoding="utf-8")
    return folder


# ---------------------------------------------------------------------- OGraf rules (Resolve's own documentation)
def test_a_good_ograf_package_passes() -> None:
    bad, warn = ograf.check_manifest(manifest(), SCRIPT)
    assert bad == [] and warn == []


@pytest.mark.parametrize(
    "over, script, problem",
    [
        ({"supportsNonRealTime": False}, SCRIPT, "supportsNonRealTime"),
        ({"stepCount": 3}, SCRIPT, "stepCount"),
        ({"id": "a/b"}, SCRIPT, "id"),
        ({"$schema": "x"}, SCRIPT, "$schema"),
        ({"schema": {"properties": {f"p{i}": {} for i in range(21)}}}, SCRIPT, "21 properties"),
        ({"renderRequirements": [{"accessToPublicInternet": True}]}, SCRIPT, "internet"),
        ({}, SCRIPT.replace("goToTime", "seek"), "goToTime"),
        ({}, SCRIPT.replace("setActionsSchedule", "schedule"), "setActionsSchedule"),
        ({}, SCRIPT + "fetch('https://cdn.example.com/a.json');", "internet"),
        ({}, SCRIPT + "import('https://cdn.example.com/x.js');", "internet"),
        ({}, SCRIPT + "const v = document.createElement('video');", "video or audio"),
        ({}, SCRIPT + "new Audio('a.mp3');", "video or audio"),
    ],
)
def test_ograf_problems_are_named(over: dict[str, Any], script: str, problem: str) -> None:
    bad, _ = ograf.check_manifest(manifest(**over), script)
    assert any(problem in b for b in bad), bad


def test_folders_and_drfx_become_ograf_files(tmp_path: Path) -> None:
    folder = ograf_folder(tmp_path)
    info = ograf.inspect(folder)
    assert info["kind"] == "ograf_folder" and info["problems"] == [] and info["duration_s"] == 4
    packed = ograf.pack_folder(Path(info["manifest"]), tmp_path / "out")
    assert sorted(zipfile.ZipFile(packed).namelist()) == ["RSMCP-lower-third.ograf.json", "graphic.mjs"]
    assert ograf.inspect(packed)["problems"] == []
    drfx = tmp_path / "bundle.drfx"
    with zipfile.ZipFile(drfx, "w") as z:
        z.writestr("Edit/Titles/OGraf/RSMCP-lower-third.ograf.json", json.dumps(manifest()))
        z.writestr("Edit/Titles/OGraf/graphic.mjs", SCRIPT)
    assert ograf.inspect(drfx)["kind"] == "drfx" and ograf.inspect(drfx)["problems"] == []
    made = ograf.unpack_drfx(drfx, tmp_path / "drfx_out")
    assert [p.name for p in made] == ["RSMCP-lower-third.ograf"] and ograf.inspect(made[0])["problems"] == []


def test_lottie_files_are_checked(tmp_path: Path) -> None:
    good = {"v": "5.7.0", "fr": 30, "ip": 0, "op": 90, "w": 1080, "h": 1920, "layers": []}
    (tmp_path / "a.json").write_text(json.dumps(good))
    assert ograf.inspect(tmp_path / "a.json")["problems"] == []
    (tmp_path / "b.json").write_text(json.dumps({**good, "assets": [{"id": "img", "u": "https://cdn.example.com/", "p": "a.png"}]}))
    assert ograf.inspect(tmp_path / "b.json")["problems"]
    (tmp_path / "c.json").write_text(json.dumps({"hello": 1}))
    assert "not a Lottie" in ograf.inspect(tmp_path / "c.json")["problems"][0]
    dot = tmp_path / "d.lottie"
    with zipfile.ZipFile(dot, "w") as z:
        z.writestr("manifest.json", "{}")
        z.writestr("animations/a.json", json.dumps(good))
    assert ograf.inspect(dot)["kind"] == "lottie" and ograf.inspect(dot)["problems"] == []


# ---------------------------------------------------------------------- placing on the stand-in
def test_a_graphic_is_imported_into_a_reused_bin_and_placed_exactly(box: Any, tmp_path: Path) -> None:
    b = box()
    folder = ograf_folder(tmp_path)
    plan = b.envelope("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:01:00", duration_frames=48, track=3, timeline=b.tl())
    assert plan["ok"] and plan.get("confirm_token"), plan  # a dry run first
    out = b.call("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:01:00", duration_frames=48, track=3)
    assert out["ok"], out
    tl = b.app.project.current
    assert out["placement"]["status"] == "verified", out["placement"]
    assert out["placement"]["start"] == tl.GetStartFrame() + 24 and out["placement"]["frames"] == 48 and out["placement"]["track"] == "video3"
    assert out["unique_id"] and out["imported_file"].endswith(".ograf")
    again = b.call("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:05:00", duration_frames=24, track=3)
    assert again["ok"]
    root = b.app.project.GetMediaPool().GetRootFolder()
    assert [f.GetName() for f in root.GetSubFolderList()].count("AI_Graphics") == 1  # the bin was reused


def test_a_bad_package_is_refused_before_anything_changes(box: Any, tmp_path: Path) -> None:
    b = box()
    folder = ograf_folder(tmp_path, script=SCRIPT + "fetch('https://x.example/a');")
    b.app.log.clear()
    assert b.code("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:00:00", duration_frames=24) == "BAD_ARGUMENTS"
    assert not [n for n, _ in b.app.log if n in ("MediaPool.ImportMedia", "MediaStorage.AddItemListToMediaPool", "MediaPool.AppendToTimeline")]


# ---------------------------------------------------------------------- the alpha law
@pytest.mark.parametrize(
    "props",
    [{"codec": "libvpx-vp9"}, {"output": "overlay.webm"}, {"prores_profile": "hq"}, {"args": ["--prores-profile", "422"]}, {"codec": "prores"}],
)
def test_webm_vp9_and_prores_without_alpha_are_blocked(props: dict[str, Any]) -> None:
    assert alpha.blocked(props)


def test_text_that_only_mentions_webm_is_fine() -> None:
    assert alpha.blocked({"title": "Why WebM looks black in Resolve", "codec_note": None}) is None
    assert alpha.blocked({"args": ["--prores-profile", "4444"]}) is None


def test_the_alpha_tool_refuses_blocked_formats_wsl_and_script_engines(box: Any, tmp_path: Path) -> None:
    entry = tmp_path / "scene.py"
    entry.write_text("x = 1")
    b = box(enable_script=False)
    assert b.code("render_alpha_overlay", engine="manim", entry_path=str(entry), props_json={"codec": "vp9"}) == "BAD_ARGUMENTS"
    assert b.code("render_alpha_overlay", engine="manim", entry_path=str(entry), props_json={"scene": "Intro"}) == "FEATURE_DISABLED"
    with pytest.raises(Exception) as e:
        alpha.windows_native(Path("//wsl.localhost/Ubuntu/home/me/project"))
    assert "WSL" in str(e.value)


def test_the_codec_law_is_the_same_everywhere() -> None:
    from resolve_studio_mcp import external

    assert external.PRORES == alpha.PRORES_4444
    assert alpha.PRORES_4444 == [
        "-c:v",
        "prores_ks",
        "-profile:v",
        "4444",
        "-pix_fmt",
        "yuva444p10le",
        "-alpha_bits",
        "16",
        "-qscale:v",
        "9",
        "-vendor",
        "ap10",
    ]
    src = Path(alpha.__file__).parent
    old_encoder = [f.name for f in src.rglob("*.py") if '"-c:v", "prores",' in f.read_text(encoding="utf-8")]
    assert old_encoder == []


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_rgba_pictures_become_verified_prores_4444(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw

    for i in range(6):
        im = Image.new("RGBA", (160, 90), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((10 + 10 * i, 20, 60 + 10 * i, 70), fill=(255, 220, 0, 255))
        im.save(tmp_path / f"f{i:03d}.png")
    out = alpha.encode(sorted(tmp_path.glob("*.png")), 30.0, tmp_path / "o.mov")
    facts = alpha.verify(out)
    assert facts["status"] == "verified" and facts["codec"] == "prores" and "4444" in facts["profile"] and facts["frames"] == 6, facts


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_the_alpha_tool_renders_encodes_and_names_the_next_call(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "hf"
    project.mkdir()
    (project / "index.html").write_text("<html></html>")
    maker = (
        "import sys; from pathlib import Path; from PIL import Image, ImageDraw\n"
        "out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)\n"
        "for i in range(12):\n"
        "    im = Image.new('RGBA', (108, 192), (0, 0, 0, 0)); ImageDraw.Draw(im).rectangle((10, 10 + i * 5, 90, 60 + i * 5), fill=(0, 200, 255, 255)); im.save(out / f'p{i:04d}.png')\n"
    )
    monkeypatch.setattr(
        alpha, "command", lambda engine, entry, props, fps, w, h, frames, work, config: [sys.executable, "-c", maker, str(work / "frames")]
    )
    b = box()
    out = b.call("render_alpha_overlay", engine="hyperframes", entry_path=str(project), duration_frames=12, width=108, height=192, wait_seconds=30)
    assert out["ok"] and out.get("alpha", {}).get("status") == "verified", out
    assert out["next"]["tool"] == "insert_ograf_or_lottie" and out["next"]["args"]["package_path"] == out["file"]


# ---------------------------------------------------------------------- the ffmpeg master
@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_the_master_hits_minus_14_lufs_and_minus_1_dbtp(box: Any, tmp_path: Path) -> None:
    voice, music = tmp_path / "voice.wav", tmp_path / "music.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=6:sample_rate=44100", "-af", "volume=-20dB,apulsator=hz=2",
                    "-ac", "1", str(voice)], check=True)  # fmt: skip
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=6:c=pink:a=0.3", "-ac", "2", str(music)], check=True)
    b = box()
    out = b.call("audio_master_ffmpeg", voice=str(voice), music=str(music), out_name="RSMCP_master_test")
    assert out["ok"] and out["pass"] is True, out
    assert abs(out["measured"]["lufs"] - (-14.0)) <= 1.0 and out["measured"]["true_peak_dbtp"] <= -0.9
    assert out["format"].startswith("WAV 48 kHz stereo") and Path(out["file"]).is_file()
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels", "-of", "csv=p=0", out["file"]],
                           capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
    assert probe == "48000,2"
    assert b.code("audio_master_ffmpeg", voice=str(voice), out_name="RSMCP_master_test") == "FILE_EXISTS"


def test_the_master_graph_never_halves_the_mix() -> None:
    from resolve_studio_mcp import mastering

    g = mastering.graph(True, True)
    assert "amix=inputs=2:duration=first:normalize=0" in g and "sidechaincompress=threshold=0.03:ratio=4:attack=5:release=500" in g
    assert g.index("highpass=f=80") < g.index("afftdn") < g.index("aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo")


# ---------------------------------------------------------------------- the safe DRX grade
def drx_with_lut(tmp: Path, size: int) -> tuple[Path, Path]:
    luts = tmp / "luts"
    luts.mkdir()
    (luts / "RSMCP_look.cube").write_text(f'TITLE "x"\nLUT_3D_SIZE {size}\n0 0 0\n')
    drx = tmp / "grade.drx"
    drx.write_text('<?xml version="1.0"?><Still><Lut>C:/LUT/RSMCP_look.cube</Lut></Still>')
    return drx, luts


def test_a_small_lut_is_refused_before_the_grade_changes(box: Any, tmp_path: Path) -> None:
    drx, luts = drx_with_lut(tmp_path, 17)
    b = box()
    b.app.log.clear()
    assert b.code("apply_drx_safe", drx_path=str(drx), item=b.item(), extra_lut_dirs=[str(luts)]) == "BAD_ARGUMENTS"
    assert "Graph.ApplyGradeFromDRX" not in [n for n, _ in b.app.log]


def test_a_drx_is_applied_on_the_clip_and_read_back(box: Any, tmp_path: Path) -> None:
    drx, luts = drx_with_lut(tmp_path, 33)
    b = box()
    item = b.item()
    asked = b.call("apply_drx_safe", drx_path=str(drx), item=item, extra_lut_dirs=[str(luts)])
    assert asked["error"]["code"] == "CONFIRMATION_REQUIRED"  # replacing a grade needs the user's yes
    out = b.call("apply_drx_safe", drx_path=str(drx), item=item, extra_lut_dirs=[str(luts)], cdl={"slope": [1.1, 1.0, 1.0]}, confirm=True)
    assert out["ok"] and out["status"] in ("verified", "unchanged") and out["luts"][0]["size"] == 33, out
    assert out["nodes"] and "enabled" in out["nodes"][0]
    names = [n for n, _ in b.app.log]
    assert "Graph.ApplyGradeFromDRX" in names and "ColorGroup.GetPreClipNodeGraph" not in names
    sent = [a for n, a in b.app.log if n == "Graph.ApplyGradeFromDRX"][-1]
    assert sent[2] is True  # all node-stack layers


def test_a_lottie_json_is_not_placed_because_resolve_cannot_play_it(box: Any, tmp_path: Path) -> None:
    """Measured on 21.2.0.6 (quirk lottie-json-is-geometry): a Lottie .json becomes a 'Geometry' clip with no frames."""
    (tmp_path / "a.json").write_text(json.dumps({"v": "5.7.0", "fr": 30, "ip": 0, "op": 90, "w": 1080, "h": 1920, "layers": []}))
    b = box()
    b.app.log.clear()
    assert (
        b.code("insert_ograf_or_lottie", package_path=str(tmp_path / "a.json"), timecode="01:00:00:00", duration_frames=24)
        == "NOT_SUPPORTED_IN_THIS_VERSION"
    )
    assert not {"MediaPool.ImportMedia", "MediaStorage.AddItemListToMediaPool"} & {n for n, _ in b.app.log}


def test_a_taken_spot_is_refused_before_anything_is_imported(box: Any, tmp_path: Path) -> None:
    """Resolve drops an append onto a taken spot without a word (measured), so the spot is checked first."""
    b = box()
    folder = ograf_folder(tmp_path)
    assert b.call("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:01:00", duration_frames=48, track=2)["ok"]
    b.app.log.clear()
    assert b.code("insert_ograf_or_lottie", package_path=str(folder), timecode="01:00:02:00", duration_frames=24, track=2) == "WOULD_OVERLAP"
    assert not {"MediaStorage.AddItemListToMediaPool", "MediaPool.AppendToTimeline"} & {n for n, _ in b.app.log}


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_a_short_encode_is_never_handed_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Live 2026-12-15: prores_ks ran out of memory and left a one-frame file; the encode now checks every frame."""
    from PIL import Image

    for i in range(3):
        Image.new("RGBA", (64, 36), (255, 0, 0, 128)).save(tmp_path / f"f{i}.png")
    monkeypatch.setattr(alpha, "frame_count", lambda path: 1)
    with pytest.raises(Exception) as e:
        alpha.encode(sorted(tmp_path.glob("*.png")), 30.0, tmp_path / "o.mov")
    assert "did not make all 3 frames" in str(e.value)
