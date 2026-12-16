"""Pro upgrade M2: the vision tools (frame inspection, beat strip, segment audit, DXGI capture, offline title boxes, cloud_watch)."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw, ImageFont

from resolve_studio_mcp import cloudwatch, screencap, visionkit
from resolve_studio_mcp.errors import ResolveError

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


# ---------------------------------------------------------------------- numbers
def test_levels_find_black_frames_and_illegal_range() -> None:
    black = visionkit.levels(Image.new("RGB", (64, 36), (0, 0, 0)))
    assert black["black_frame"] is True and black["below_16_pct"] == 100.0
    grey = visionkit.levels(Image.new("RGB", (64, 36), (128, 128, 128)))
    assert grey["black_frame"] is False and grey["outside_legal_pct"] == 0.0 and 127 <= grey["luma_mean"] <= 129
    ramp = Image.new("RGB", (256, 4))
    for x in range(256):
        for y in range(4):
            ramp.putpixel((x, y), (x, x, x))
    r = visionkit.levels(ramp)
    assert r["below_16_pct"] == pytest.approx(100 * 16 / 256, abs=0.5) and r["above_235_pct"] == pytest.approx(100 * 20 / 256, abs=0.5)


def test_ssim_is_one_for_the_same_picture_and_low_for_another() -> None:
    a = Image.new("RGB", (320, 180), (20, 20, 20))
    ImageDraw.Draw(a).rectangle((40, 40, 200, 140), fill=(240, 240, 240))
    b = Image.new("RGB", (320, 180), (20, 20, 20))
    ImageDraw.Draw(b).ellipse((150, 10, 310, 170), fill=(240, 240, 240))
    assert visionkit.ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-3)
    assert visionkit.ssim(a, b) < 0.8


def test_safe_zones_match_the_platform_numbers() -> None:
    assert visionkit.safe_rect("universal_9_16", 1080, 1920) == (65, 269, 940, 1248)  # the central 875 x 979 px
    assert visionkit.safe_rect("ig_paid", 1080, 1920) == (65, 269, 1015, 1248)
    assert visionkit.safe_rect("ig_org", 1080, 1920) == (65, 250, 1015, 1570)
    assert visionkit.safe_rect("yt_shorts", 1080, 1920) == (60, 110, 940, 1500)
    assert visionkit.safe_rect("universal_9_16", 540, 960) == (32, 134, 470, 624)  # scaled
    assert visionkit.forbidden_rects("yt_thumb_16_9", 1920, 1080) == [(1574, 886, 1920, 1080)]
    assert visionkit.safe_rect("none", 1080, 1920) is None and visionkit.forbidden_rects("none", 10, 10) == []


def test_the_guides_go_on_a_copy() -> None:
    img = Image.new("RGB", (108, 192), (0, 0, 0))
    out = visionkit.overlay(img, "ig_paid")
    assert img.getpixel((50, 5)) == (0, 0, 0) and out.getpixel((50, 5))[0] > 0  # the top margin is tinted on the copy only
    assert out.getpixel((54, 96)) == (0, 0, 0)  # the middle stays clean


def test_a_title_is_wrapped_and_checked_against_the_safe_zone() -> None:
    font = ImageFont.load_default(size=80)
    long = "Every frame of this story deserves a second look"
    centre = visionkit.title_box(font, long, 1080, 1920, (0.47, 0.5), 0.75, "universal_9_16")
    assert len(centre["lines"]) >= 2 and centre["fits"] is True and centre["bbox_px"][2] - centre["bbox_px"][0] <= 0.75 * 1080 + 1, centre
    wide = visionkit.title_box(font, long, 1080, 1920, (0.5, 0.5), 0.8, "universal_9_16")
    assert {h["zone"] for h in wide["collisions"]} == {"right"}  # 80 % of the width does not fit between 65 and 140 px margins
    low = visionkit.title_box(font, "Buy now", 1080, 1920, (0.5, 0.95), 0.8, "universal_9_16")
    assert low["fits"] is False and {h["zone"] for h in low["collisions"]} == {"bottom"}
    corner = visionkit.title_box(font, "4K", 1920, 1080, (0.92, 0.92), 0.8, "yt_thumb_16_9")
    assert corner["collisions"][0]["zone"] == "timecode_corner"
    assert visionkit.wrap(font, "Supercalifragilistic", 100)[1] is True  # one word wider than the line


# ---------------------------------------------------------------------- the tools on the stand-in
def test_inspect_frame_uses_the_roi_and_size_and_answers_numbers(box: Any) -> None:
    b = box()
    b.app.log.clear()
    out = b.call("vision_inspect_frame", frame=10, roi=[0.25, 0.25, 0.5, 0.5], max_dim=640, quality=70, safe_zone_profile="ig_paid")
    assert out["ok"] and out["route"] == "ExportFrame" and "luma_mean" in out["levels"], out
    sent = [args for name, args in b.app.log if name.endswith(".ExportFrame")][-1]
    assert sent[0] == 10 and sent[1]["maxDimension"] == 640 and sent[1]["quality"] == 70
    if b.rt.index.available:
        assert sent[1]["roiX"] == 0.25 and sent[1]["roiWidth"] == 0.5
    assert Path(out["safe_zone"]["guides_file"]).is_file() and Path(out["file"]).is_file()


def test_inspect_frame_without_the_picture_for_apps_that_cannot_show_one(box: Any) -> None:
    b = box()
    env = b.envelope("vision_inspect_frame", frame=0, return_base64=False)
    assert env["ok"] and env["_images"] == [] and Path(env["result"]["file"]).is_file()
    with_pic = b.envelope("vision_inspect_frame", frame=0)
    assert len(with_pic["_images"]) == 1


def test_inspect_frame_compares_with_a_reference(box: Any, tmp_path: Path) -> None:
    b = box()
    first = b.call("vision_inspect_frame", frame=0)
    ref = tmp_path / "ref.jpg"
    shutil.copyfile(first["file"], ref)
    again = b.call("vision_inspect_frame", frame=0, reference_image_path=str(ref))
    assert again["ssim"] > 0.9
    assert b.code("vision_inspect_frame", roi=[0.8, 0.8, 0.5, 0.5]) == "BAD_ARGUMENTS"


def test_beat_strip_labels_up_to_48_frames(box: Any) -> None:
    b = box()
    out = b.call("vision_beat_strip", count=6)
    assert out["ok"] and len(out["frames"]) == 6 and out["route"] == "ExportThumbnails"
    assert b.code("vision_beat_strip", frames=list(range(49))) == "BAD_ARGUMENTS"


def test_beat_strip_stitches_frames_on_an_older_resolve(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import apiflags

    b = box()
    monkeypatch.setattr(apiflags, "available", lambda index, version, q: not q.endswith("ExportThumbnails"))
    # Without Resolve's API file (CI) the tool tries the new method anyway; this test is about an API file that lacks it.
    monkeypatch.setattr(type(b.rt.index), "available", property(lambda self: True))
    out = b.call("vision_beat_strip", frames=[0, 24, 48, 72])
    assert out["ok"] and out["route"] == "ExportFrame + stitched" and out["columns"] * out["rows"] >= 4, out


def test_segment_audit_renders_a_short_preview_and_refuses_long_ones(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import vision_pro

    b = box()
    seen: list[Path] = []
    monkeypatch.setattr(vision_pro, "audited", lambda path, *a, **k: seen.append(path) or {"file": str(path), "pass": True})
    assert b.code("vision_segment_audit", mark_in=0, mark_out=24 * 40) == "BAD_ARGUMENTS"  # 40 s: not a preview
    out = b.call("vision_segment_audit", mark_in=0, mark_out=24 * 5, wait_seconds=8)
    assert out["ok"], out
    assert out.get("pass") is True or out.get("job_id"), out
    names = [n for n, _ in b.app.log]
    assert "Project.AddRenderJob" in names


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_segment_audit_of_a_file_measures_loudness_freezes_and_pans(box: Any, tmp_path: Path) -> None:
    pan = tmp_path / "pan.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "smptehdbars=s=1280x720:r=30:d=2", "-f", "lavfi", "-i",
                    "sine=f=440:d=2:sample_rate=48000", "-filter_complex", "[0]scale=2560:720,crop=1280:720:'min(t*400,1280)':0[v]",
                    "-map", "[v]", "-map", "1", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(pan)], check=True)  # fmt: skip
    b = box()
    out = b.call("vision_segment_audit", file=str(pan), return_base64=False)
    assert out["ok"], out
    checks = out["checks"]
    assert checks["frame_rate"]["constant"] is True and checks["frame_rate"]["fps"] == 30
    assert checks["motion"]["pass"] is False and checks["motion"]["max_pan_pct_per_frame"] == pytest.approx(1.04, abs=0.15)
    assert checks["loudness"]["lufs"] is not None and checks["loudness"]["pass"] is False  # a plain tone is not at -14 LUFS
    assert out["pass"] is False and Path(out["strip_file"]).is_file()


def test_motion_finds_cuts_and_steady_shots() -> None:
    still = [[[x % 251 for x in range(64)] for _ in range(36)]] * 5
    assert visionkit.motion_from_frames(still, 30)["max_pan_pct_per_frame"] == 0.0
    a = [[(x * 7) % 256 for x in range(64)] for _ in range(36)]
    b2 = [[255 - v for v in row] for row in a]
    cut = visionkit.motion_from_frames([a, b2], 30)
    assert cut["cuts"] == 1 and cut["pass"] is True


# ---------------------------------------------------------------------- DXGI capture of Resolve's own window
class Cam:
    def __init__(self, backend: str, fail: set[str]) -> None:
        self.backend, self.fail = backend, fail

    def grab(self, region: Any = None) -> Any:
        if self.backend in self.fail:
            raise RuntimeError("no duplication on this GPU")

        w, h = region[2] - region[0], region[3] - region[1]
        return FakeArray(w, h)

    def release(self) -> None:
        pass


class FakeArray:
    """What Image.fromarray needs from a numpy array."""

    def __init__(self, w: int, h: int) -> None:
        self.__array_interface__ = {"shape": (h, w, 3), "typestr": "|u1", "data": bytes([90, 140, 200]) * (w * h), "version": 3}


@pytest.fixture
def screen(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"front": 77, "cover": False, "fail": set(), "hwnd": 77}
    monkeypatch.setattr(screencap, "foreground", lambda: state["front"])
    monkeypatch.setattr(screencap, "root", lambda h: h)
    monkeypatch.setattr(screencap, "window_rect", lambda h: (0, 0, 640, 360))
    monkeypatch.setattr(screencap, "screen_size", lambda: (1920, 1080))
    monkeypatch.setattr(screencap, "window_at", lambda x, y: 5 if state["cover"] and x < 200 else state["hwnd"])
    fake = types.SimpleNamespace(create=lambda **k: Cam(k["backend"], state["fail"]))
    monkeypatch.setitem(sys.modules, "dxcam", fake)
    monkeypatch.setattr(Image, "fromarray", lambda a: Image.new("RGB", a.__array_interface__["shape"][1::-1], (90, 140, 200)))
    return state


def test_capture_only_takes_resolves_own_front_window(screen: dict[str, Any]) -> None:
    img, engine = screencap.capture(77)
    assert engine == "dxgi" and img.size == (640, 360)
    screen["fail"] = {"dxgi"}
    assert screencap.capture(77)[1] == "winrt"  # Windows Graphics Capture on a hybrid-GPU laptop
    screen["front"] = 12
    with pytest.raises(ResolveError) as e:
        screencap.capture(77)
    assert e.value.code == "UI_NOT_FOREGROUND"
    screen["front"], screen["cover"] = 77, True
    with pytest.raises(ResolveError) as e:
        screencap.capture(77)
    assert e.value.code == "UI_NOT_FOREGROUND" and "covers" in e.value.message


def test_capture_names_the_missing_extra(screen: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "dxcam", None)
    with pytest.raises(ResolveError) as e:
        screencap.capture(77)
    assert e.value.code == "DEPENDENCY_MISSING" and "[capture]" in e.value.fix


def test_the_viewport_tool_crops_the_scopes(box: Any, screen: dict[str, Any], no_real_screen: Any) -> None:
    from resolve_studio_mcp import screen as screen_mod

    hwnd = screen_mod.Window().handle
    screen["front"] = screen["hwnd"] = hwnd
    b = box()
    out = b.call("vision_capture_viewport", region="viewer", return_base64=False)
    assert out["ok"] and out["engine"] == "dxgi" and Path(out["file"]).is_file(), out
    assert b.code("vision_capture_viewport", region="scopes") == "BAD_ARGUMENTS"  # scopes live on the Color page


def test_the_source_never_uses_gdi_for_the_viewport() -> None:
    text = (Path(screencap.__file__)).read_text(encoding="utf-8").split('"""', 2)[2]
    assert "BitBlt" not in text and "PrintWindow" not in text


# ---------------------------------------------------------------------- titles offline
@pytest.mark.skipif(platform.system() != "Windows", reason="Windows fonts")
def test_title_bbox_with_a_windows_font(box: Any) -> None:
    out = box().call("vision_title_bbox", text="Hello world", font_family="Arial", font_size_px=96, anchor_xy=[0.47, 0.5])
    assert out["ok"] and out["fits"] is True and out["font_file"].lower().endswith((".ttf", ".otf", ".ttc")), out
    low = box().call("vision_title_bbox", text="Hello world", font_family="Arial", font_size_px=96)  # the default anchor y 0.72
    assert {h["zone"] for h in low["collisions"]} == {"bottom"}
    assert box().code("vision_title_bbox", text="x", font_family="No Such Font RSMCP", font_size_px=40) == "FONT_MISSING"


# ---------------------------------------------------------------------- cloud_watch (Gemini)
class Reply:
    def __init__(self, body: dict[str, Any]) -> None:
        self.body = json.dumps(body).encode()

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> Reply:
        return self

    def __exit__(self, *a: Any) -> None:
        pass


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    f = tmp_path / "preview.mp4"
    f.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 2048)
    return f


def test_cloud_watch_is_off_until_the_person_turns_it_on(box: Any, clip: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_GEMINI_API_KEY", "k-test")
    assert box(enable_network=False).code("cloud_watch", file=str(clip), question="What happens?") == "FEATURE_DISABLED"
    assert box(enable_network=True).code("cloud_watch", file=str(clip), question="What happens?") == "FEATURE_DISABLED"  # no upload setting
    monkeypatch.delenv("RESOLVE_STUDIO_MCP_GEMINI_API_KEY")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert box(enable_network=True, allow_cloud_upload=True).code("cloud_watch", file=str(clip), question="What happens?") == "FEATURE_DISABLED"


def test_cloud_watch_asks_then_sends_inline_with_the_key_in_a_header(box: Any, clip: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_GEMINI_API_KEY", "k-test")
    sent: list[Any] = []

    def urlopen(req: Any, timeout: float = 0) -> Reply:
        sent.append(req)
        return Reply(
            {"candidates": [{"content": {"parts": [{"text": "A slow pan, then a cut at 2 s."}]}}], "usageMetadata": {"promptTokenCount": 900}}
        )

    monkeypatch.setattr(cloudwatch.request, "urlopen", urlopen)
    from resolve_studio_mcp import mediacheck

    monkeypatch.setattr(mediacheck, "length", lambda path: 2.0)
    b = box(enable_network=True, allow_cloud_upload=True)
    asked = b.call("cloud_watch", file=str(clip), question="Where does the pacing drag?")
    assert asked["error"]["code"] == "CONFIRMATION_REQUIRED" and sent == []  # nothing leaves the PC before the person agrees
    out = b.call("cloud_watch", file=str(clip), question="Where does the pacing drag?", confirm=True)
    assert out["ok"] and out["answer"].startswith("A slow pan") and out["tokens"]["input"] == 900, out
    req = sent[0]
    assert req.full_url.startswith("https://generativelanguage.googleapis.com/") and "k-test" not in req.full_url
    assert req.get_header("X-goog-api-key") == "k-test"
    body = json.loads(req.data)
    assert body["contents"][0]["parts"][0]["inline_data"]["mime_type"] == "video/mp4"


def test_cloud_watch_refuses_big_or_odd_files(tmp_path: Path) -> None:
    big = tmp_path / "big.mp4"
    with big.open("wb") as f:
        f.truncate(cloudwatch.MAX_BYTES + 1)
    with pytest.raises(ResolveError) as e:
        cloudwatch.check_file(big, 10)
    assert e.value.code == "BAD_ARGUMENTS"
    odd = tmp_path / "notes.txt"
    odd.write_text("x")
    with pytest.raises(ResolveError):
        cloudwatch.check_file(odd, 1)
    with pytest.raises(ResolveError):
        cloudwatch.check_file(tmp_path / "x.mp4", 1)
    ok = tmp_path / "ok.mov"
    ok.write_bytes(b"0" * 10)
    assert cloudwatch.check_file(ok, 5) == "video/quicktime"
    with pytest.raises(ResolveError):
        cloudwatch.check_file(ok, cloudwatch.MAX_SECONDS + 1)


def test_the_viewport_tool_reads_resolve_behind_other_windows(box: Any, screen: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    # Live 2026-12-16: the person kept other windows in front and the chat could not see Resolve at all (UI_NOT_FOREGROUND).
    screen["front"] = 12  # another program is in front
    b = box()
    out = b.call("vision_capture_viewport", region="viewer", return_base64=False)
    assert out["ok"] and out["engine"] == "PrintWindow (in the background)" and Path(out["file"]).is_file(), out
    monkeypatch.setattr("resolve_studio_mcp.wincap.capture", lambda h: Image.new("RGB", (1600, 900), (0, 0, 0)))
    err = b.call("vision_capture_viewport", region="viewer", return_base64=False)["error"]
    assert err["code"] == "UI_NOT_FOREGROUND" and "black" in err["message"] and "click on Resolve" in err["fix"]
