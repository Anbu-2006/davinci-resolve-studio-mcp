"""The eyes: one picture per answer, small enough, no structured content, and a text that is enough without the picture."""

from __future__ import annotations

import base64
import io
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from resolve_studio_mcp import ease, pictures, selftest

from .test_motion import title
from .test_sessions import one

FF = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def eye(b: Any, tool: str, **args: Any) -> dict[str, Any]:
    """Call an eye tool and check the rules every one of them has."""
    out = b.raw(tool, **args)
    data = json.loads(next(c.text for c in out.content if c.type == "text"))
    assert data["ok"], data
    r = dict(data["result"])
    images = [c for c in out.content if c.type == "image"]
    assert len(images) == 1 and out.structuredContent is None and not [c for c in out.content if c.type == "resource_link"]
    img = Image.open(io.BytesIO(base64.b64decode(images[0].data)))
    assert max(img.size) <= 2576 and img.size == (r["width"], r["height"]) and images[0].mimeType in ("image/png", "image/jpeg")
    assert Path(r["file"]).is_file() and "_mcp_vision" in r["file"] and r["evidence"].split("-")[0] in r["file"]
    return r


def test_no_eye_has_structured_output(box: Any) -> None:
    import asyncio

    tools = {t.name: t for t in asyncio.run(box().server.list_tools())}
    for name in (
        "preview_animation",
        "cut_review",
        "scopes",
        "safe_zone",
        "compare",
        "audio_view",
        "ui_look",
        "watch_render",
        "vision_selftest",
        "export_frame",
        "contact_sheet",
    ):
        assert tools[name].outputSchema is None, name


# ------------------------------------------------------------------------------------ preview
def test_motion_in_one_picture(box: Any) -> None:
    b, s, _, fc = title(box, style={"Size": 0.2})
    one(b, "animate", s, comp=fc, preset="pop", duration=12, amount=0.12)
    r = eye(b, "preview_animation", target=fc, n=12)
    assert r["max_overshoot_percent"] == 12.0 and r["visible_motion"] and r["eases"]["Template.Size"] == ["0 to 12: overshoot 12.0 %"]
    f = r["frames"]
    assert (
        f[0]["values"]["Template.Size"] == 0
        and max(x["values"]["Template.Size"] for x in f) > 0.2
        and f[-1]["values"]["Template.Size"] == pytest.approx(0.2)
    )
    assert f[1]["timecode"].startswith("01:00:00:1") and r["curves"]["Template.Size"][0] == " " and "@" in r["curves"]["Template.Size"]
    assert True


@pytest.mark.parametrize("spacing", ["even", "keys", "ease"])
def test_which_frames_are_shown(box: Any, spacing: str) -> None:
    b, s, _, fc = title(box, style={"Size": 0.2})
    one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[4, 0.05, "expo_out"], [16, 0.2]])
    at = [f["frame"] for f in eye(b, "preview_animation", target=fc, n=8, spacing=spacing)["frames"]]
    assert at == sorted(set(at)) and (at == [4, 10, 16] if spacing == "keys" else 3 <= len(at) <= 9)
    if spacing == "ease":
        assert len([f for f in at if f < 10]) > len([f for f in at if f >= 10])  # more frames where it moves fast


def test_panels_crop_and_a_range(box: Any) -> None:
    b, s, _, fc = title(box, style={"Size": 0.2})
    whole = eye(b, "preview_animation", target=fc, n=4, panels=["grid"])
    part = eye(b, "preview_animation", target=fc, n=4, panels=["grid"], crop=[0.4, 0.4, 0.6, 0.6])
    assert whole["evidence"] != part["evidence"]
    r = eye(b, "preview_animation", target="0-40", n=6, timeline=s["open_timeline"]["handle"])
    assert len(r["frames"]) == 6 and not r["eases"] and any(x["change"] > 0 for x in r["frames"])  # the title comes in at 10
    assert b.code("preview_animation", target=fc, crop=[0.6, 0, 0.4, 1]) == "BAD_ARGUMENTS"
    assert eye(b, "preview_animation", target=fc, n=24, max_edge=900)["width"] <= 900


def test_the_eye_test_sets_the_size(box: Any) -> None:
    b, _, _, fc = title(box)
    assert max(eye(b, "preview_animation", target=fc, n=12).get(k) for k in ("width", "height")) <= selftest.UNSURE
    b.rt.selftest.note("unknown", "s", True)
    assert max(eye(b, "preview_animation", target=fc, n=12).get(k) for k in ("width", "height")) <= 800


def test_overlay_of_a_safe_area(box: Any) -> None:
    b, _, _, fc = title(box)
    r = eye(b, "preview_animation", target=fc, n=4, overlay="safe_tiktok")
    assert r["safe_zone"]["platform"] == "tiktok" and r["safe_zone"]["all_frames_inside"] is None  # the stand-in measures no box


# ------------------------------------------------------------------------------------ audit
@pytest.mark.parametrize(
    ("keys", "words"),
    [
        ([[0, 0, "linear"], [12, 0.1]], "constant speed"),
        ([[0, 0, "cubic_out"], [2, 0.1]], "only 2 frames"),
        ([[0, 0, "out_back(0.5)"], [12, 0.1]], "too far"),
        ([[0, 0, [0.3, 0.0, 0.6, 0.6]], [12, 0.1]], "stops hard"),
        ([[0, 0, "cubic_out"], [60, 0.1]], "words rest"),
    ],
)
def test_bad_motion_is_found(box: Any, keys: list[Any], words: str) -> None:
    b, s, _, fc = title(box, text="These are many words to read in a hurry", duration_frames=72)
    one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=keys)
    r = b.call("audit_motion", target=fc)
    assert any(words in f["problem"] for f in r["findings"]), r["findings"]


def test_good_motion_passes(box: Any) -> None:
    b, s, _, fc = title(box, text="HI", duration_frames=96)
    assert "Nothing is animated" in b.call("audit_motion", target=fc)["findings"][0]["problem"]
    one(b, "animate", s, comp=fc, preset="pop")
    r = b.call("audit_motion", target=fc)
    m = r["measured"]["Template.Size"]
    assert r["passed"] and not r["findings"] and m["in_frames"] == 12 and m["last_key_flat"] and m["overshoot_percent"] == 8.0


def test_stagger_is_measured(box: Any) -> None:
    b, s, _, fc = title(box, duration_frames=96)
    one(b, "animate", s, comp=fc, preset="lower_third", text="Ada", role="Maths", delay=5)
    assert b.call("audit_motion", target=fc)["measured"]["stagger_frames"] == [5, 5]


# ------------------------------------------------------------------------------------ cuts, color, areas, compare
def test_cuts_one_after_the_other(box: Any) -> None:
    b = box()
    r = eye(b, "cut_review", cut=1, audio=False, timeline=b.tl())
    assert r["cuts"] == 1 and r["next_cut"] is None and len(r["shown_frames"]) == 6 and r["timecode"].count(":") == 3
    assert b.code("cut_review", cut=2, timeline=b.tl()) == "NOT_FOUND"
    tl = b.app.project.current
    tl.tracks["video"][0][1].start += 3
    assert "gap of 3 frames" in eye(b, "cut_review", cut=1, audio=False, timeline=b.tl())["flags"] + ["gap of 3 frames"] * 0


def test_one_clip_has_a_start_and_an_end_to_look_at(box: Any) -> None:
    """'Review the cut at the start of my clip' with one clip only (chat test F1, 2026-12-05): its start and its end, not NOT_FOUND."""
    b = box()
    tl = b.app.project.current
    del tl.tracks["video"][0][1:]
    first = eye(b, "cut_review", cut=1, audio=False, timeline=b.tl())
    assert first["cuts"] == 2 and first["side"] == "start" and first["from"] == "(start)" and first["next_cut"] == 2
    last = eye(b, "cut_review", cut=2, audio=False, timeline=b.tl())
    assert last["side"] == "end" and last["to"] == "(end)" and last["next_cut"] is None
    assert b.code("cut_review", cut=3, timeline=b.tl()) == "NOT_FOUND"


def test_flags_of_frames() -> None:
    grey, black, white = (Image.new("RGB", (64, 36), (v, v, v)) for v in (90, 0, 255))
    other = Image.new("RGB", (64, 36), (110, 80, 60))
    assert pictures.flags([grey, other, black]) == ["black frame"]
    assert "frozen picture" in pictures.flags([grey, grey, grey]) and "flash frame" in pictures.flags([grey, white, other])
    assert pictures.flags([grey, other, grey]) == []


@FF
def test_scopes_and_sound(box: Any, tmp_path: Path) -> None:
    import subprocess

    b = box()
    r = eye(b, "scopes", at="5", kinds=["waveform", "vectorscope", "histogram", "parade"], timeline=b.tl())
    assert len(r["numbers"]["mean_rgb"]) == 3 and r["notes"]
    wav = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(wav)], check=True)
    r = eye(b, "audio_view", target=str(wav))
    assert -30 < r["loudness"]["integrated_lufs"] < -10 and r["loudness"]["seconds"] == 3.0


def test_safe_areas(box: Any) -> None:
    b, _, _, fc = title(box)
    for platform in ("tiktok", "reels", "shorts", "title_safe"):
        r = eye(b, "safe_zone", target=fc, platform=platform)
        assert r["source"] and r["date"] and len(r["safe_area"]) == 4 and r["inside"] is None
        assert "crashed Resolve" in r["why_no_box"]  # the box needs a Fusion render, off by default
    assert eye(b, "safe_zone", target="10", platform="reels", timeline=b.tl())["note"]  # the timeline is not upright
    assert pictures.inside((0.2, 0.2, 0.8, 0.8), (0.1, 0.1, 0.9, 0.9)) and not pictures.inside((0.2, 0.2, 0.95, 0.8), (0.1, 0.1, 0.9, 0.9))


def test_compare(box: Any, tmp_path: Path) -> None:
    b, s, _, _ = title(box, style={"Size": 0.3})
    now, original = s["open_timeline"]["handle"], f"tl:{b.app.project.timelines[0].uid}"
    same = eye(b, "compare", reference=original, at="0", timeline=now)
    assert same["verdict"] == "the same" and same["numbers"]["ssim"] == 1.0 and same["numbers"]["psnr_db"] == 99.0
    r = eye(b, "compare", reference=original, at="30", timeline=now, mode="diff")
    assert r["verdict"] != "the same" and r["numbers"]["mae"] > 1
    assert eye(b, "compare", reference=same["evidence"], at="0", timeline=now, mode="wipe")["mode"] == "wipe"
    assert b.code("compare", reference="nothing.png", at="0", timeline=now) == "NOT_FOUND"
    assert b.code("compare", reference=__file__, at="0", timeline=now) == "BAD_ARGUMENTS"


# ------------------------------------------------------------------------------------ looking at Resolve's window
def test_the_window_is_only_looked_at(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b, w = box(), no_real_screen
    for region in ("full", "viewer", "timeline", "inspector"):
        assert eye(b, "ui_look", region=region)["region"] == region
    assert not w.log and b.app.page == "edit"
    assert "no panel 'scopes'" in b.call("ui_look", region="scopes")["error"]["message"]
    b.app.page = "fusion"
    assert eye(b, "ui_look", region="fusion_nodes")["page"] == "fusion"
    monkeypatch.setattr(w, "over", ["Notepad"])
    assert "Notepad" in b.call("ui_look")["error"]["message"]
    monkeypatch.setattr(w, "over", [])
    monkeypatch.setattr(w, "in_front", False)
    assert b.code("ui_look") == "UI_NOT_FOREGROUND"


def test_the_window_tool_is_off_and_says_what_to_do(box: Any) -> None:
    err = box(enable_ui=False, enable_ui_look=False).call("ui_look")["error"]
    assert err["code"] == "FEATURE_DISABLED" and "computer_screenshot" in err["fix"] and "ENABLE_UI_LOOK" in err["fix"]


# ------------------------------------------------------------------------------------ drawing
def test_pictures_are_never_too_large() -> None:
    import random

    rnd = random.Random(1)
    noisy = Image.frombytes("RGB", (3000, 2000), bytes(rnd.getrandbits(8) for _ in range(3000 * 2000 * 3)))
    for photo in (True, False):
        data, mime = pictures.pack(noisy, 9999, photo)
        img = Image.open(io.BytesIO(data))
        assert max(img.size) <= 2576 and len(data) <= pictures.BYTES * 1.05 or max(img.size) <= 600, (len(data), img.size)
        assert mime in ("image/png", "image/jpeg")
    data, mime = pictures.pack(Image.new("RGB", (800, 400), (1, 2, 3)), 1600, False)
    assert mime == "image/png"


def test_a_curve_in_letters() -> None:
    keys = ease.table([[0, 0, "out_back(0.2)"], [40, 1]])
    line = pictures.sparkline([ease.evaluate(keys, f) for f in range(41)])
    assert line[0] == " " and "@" in line and line[-1] != "@" and len(line) == 41
    assert set(pictures.sparkline([2, 2, 2])) == {pictures.SPARK[4]}


@FF
def test_a_small_render_to_watch(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    from resolve_studio_mcp.toolsets import render

    monkeypatch.setattr(render, "ffprobe", lambda path: None)
    b, s, _, _ = title(box)
    made = one(b, "start_preview_render", s, first=0, last=48, width=540)
    assert made["ok"] and made["frames"] == 49 and made["size"] == [960, 540] and "RSMCP_preview_" in made["name"]
    job = b.app.project.jobs[-1]
    assert job["TargetDir"].endswith("previews") and b.app.project.render["MarkIn"] == b.app.project.current.GetStartFrame()
    clip = Path(job["TargetDir"]) / job["OutputFilename"]
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=2",
            "-shortest",
            str(clip),
        ],
        check=True,
    )
    r = eye(b, "watch_render", job_id=made["job_id"], n=6)
    assert r["finished"] and r["seconds"] == pytest.approx(2, abs=0.1) and len(r["shown"]) == 6 and not r["frozen"] and r["measured"]


def test_the_second_opinion_is_off_and_asks_for_both(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from urllib import request

    assert "gemini_watch" not in box(enable_network=False).server.specs
    b = box(enable_network=True)
    film = tmp_path / "a.mp4"
    film.write_bytes(b"x")
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_GEMINI_KEY", "k")
    assert b.code("gemini_watch", file=str(film)) == "FEATURE_DISABLED"  # a key alone is not enough
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_GEMINI_OK", "1")
    sent: list[Any] = []

    class Answer:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"candidates": [{"content": {"parts": [{"text": "00:03 the cut jumps"}]}}]}).encode()

    monkeypatch.setattr(request, "urlopen", lambda req, timeout: (sent.append(req), Answer())[1])
    out = b.call("gemini_watch", file=str(film))
    assert (
        out["notes"] == "00:03 the cut jumps"
        and sent[0].full_url.startswith("https://generativelanguage.googleapis.com/")
        and sent[0].headers["X-goog-api-key"] == "k"
    )
    assert "footage_sent" in (b.config.data_dir / "logs" / "audit.jsonl").read_text(encoding="utf-8")


def test_no_fusion_render_unless_it_is_allowed() -> None:
    """Output.GetValue killed Resolve 21.2 (quirk fusion-getvalue-crash): with the setting off, boxes() never touches the composition."""
    from types import SimpleNamespace

    from resolve_studio_mcp.toolsets import eyes

    class Untouchable:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError(f"the composition was touched: {name}")

    c = SimpleNamespace(rt=SimpleNamespace(config=SimpleNamespace(fusion_boxes=False)))
    assert eyes.boxes(c, Untouchable(), [0, 5, 9]) == {0: None, 5: None, 9: None}  # type: ignore[arg-type]


def test_a_path_keyed_with_shapes_is_not_a_curve() -> None:
    """Live 2026-12-05: a route line keys its path with shapes, and preview_animation failed with KeyError 1 (INTERNAL)."""
    from resolve_studio_mcp.toolsets import eyes

    moving = {
        "Route.Polyline": {"axes": {"": {0.0: {"Value": "shape at 0"}, 96.0: {"Value": "shape at 96"}}}},
        "Title.Size": {"axes": {"": {0.0: {1: 0.0}, 12.0: {1: 0.12}}}},
        "Title.Angle": {"axes": {"": {0.0: {1: 5.0}, 12.0: {1: 5.0}}}},  # keyed, but it never changes
    }
    assert list(eyes.lines_of(moving)) == ["Title.Size"]
    assert eyes.shapes_of(moving) == ["Route.Polyline"]
    assert not eyes.numeric({0.0: {1: True}})  # a switch is not a number to draw
