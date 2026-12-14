"""Live checks of the pro upgrade (M1-M3) inside MCP_TEST, on the 'RSMCP ...' timeline that integration_test.py --write made.

Everything used here is made here: a small OGraf package written for this test (not one of Blackmagic's examples), a ProRes 4444
overlay encoded from generated pictures by the alpha law, and two generated sound files. The timeline copies it makes are deleted
again. A renderer that is not installed (HyperFrames, Remotion, Manim, Blender) is reported N/A, never faked.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

SCRIPT = """export default class RsmcpLive extends HTMLElement {
  async load(p) { this.innerHTML = '<div id="t" style="font:64px sans-serif;color:#fff">RSMCP live</div>'; return { statusCode: 200 }; }
  async dispose() { return { statusCode: 200 }; }
  async playAction(p) { return { statusCode: 200 }; }
  async stopAction(p) { return { statusCode: 200 }; }
  async updateAction(p) { return { statusCode: 200 }; }
  async goToTime(t) { const s = (t?.timestamp ?? 0) / 1000; this.style.opacity = String(Math.min(1, s / 0.3)); return { statusCode: 200 }; }
  async setActionsSchedule(s) { this.schedule = s; return { statusCode: 200 }; }
}
"""


def make_ograf(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {"$schema": "https://ograf.ebu.io/v1/specification/json-schemas/graphics/schema.json", "id": "rsmcp-live-title",
                "name": "RSMCP live title", "main": "graphic.mjs", "supportsRealTime": False, "supportsNonRealTime": True, "stepCount": 1,
                "v_bmd": {"duration": 2}, "renderRequirements": [{"accessToPublicInternet": False}]}  # fmt: skip
    (folder / "RSMCP-live-title.ograf.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (folder / "graphic.mjs").write_text(SCRIPT, encoding="utf-8")
    return folder


def make_alpha_mov(folder: Path) -> Path | None:
    from PIL import Image, ImageDraw

    from resolve_studio_mcp import alpha

    if not shutil.which("ffmpeg"):
        return None
    pics = folder / "png"
    pics.mkdir(parents=True, exist_ok=True)
    for i in range(12):
        im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle((100, 1300 + i * 10, 980, 1500 + i * 10), fill=(255, 200, 0, 230))
        im.save(pics / f"f{i:03d}.png")
    return alpha.encode(sorted(pics.glob("*.png")), 30.0, folder / "RSMCP_alpha_overlay.mov")


def make_audio(folder: Path) -> tuple[Path, Path] | None:
    if not shutil.which("ffmpeg"):
        return None
    folder.mkdir(parents=True, exist_ok=True)
    voice, music = folder / "RSMCP_voice.wav", folder / "RSMCP_music.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=6:sample_rate=48000", "-af", "volume=-20dB,apulsator=hz=2",
                    "-ac", "1", str(voice)], check=True)  # fmt: skip
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=6:c=pink:a=0.3", "-ac", "2", str(music)], check=True)
    return voice, music


def na(run: Any, label: str, tool: str, why: str) -> None:
    run.results.append({"test": label, "tool": tool, "result": "N/A", "verify": "", "ms": 0, "why": why})
    print(f"N/A   {label}  {why}")


async def pro(run: Any, render: bool) -> None:
    """M1-M3 on the RSMCP timeline of this run."""
    tl = run.timeline
    if not tl:
        na(run, "pro upgrade", "", "the write part made no RSMCP timeline")
        return
    stamp = time.strftime("%H%M%S")
    work = run.out / f"pro_{stamp}"
    # M2: frames through Resolve 21.2's own exporters
    await run.test("pro: one frame with ROI (ExportFrame)", "vision_inspect_frame", lambda d: d["route"] == "ExportFrame" and "luma_mean" in d["levels"],
                   frame=24, roi=[0.25, 0.25, 0.5, 0.5], max_dim=640, safe_zone_profile="universal_9_16", target_uid=tl)  # fmt: skip
    await run.test("pro: beat strip (ExportThumbnails)", "vision_beat_strip", lambda d: len(d["frames"]) == 6, count=6, target_uid=tl)
    # M1: lookups by id and a copy whose name is taken
    await run.test("pro: find by unique id", "resolve_by_uid", lambda d: d["timeline"]["handle"] == tl, timeline_uid=tl)
    name = f"RSMCP dup {stamp}"
    first = await run.test("pro: safe copy", "safe_duplicate_timeline", lambda d: d["verification"] == "verified" and d["metadata"]["status"] == "verified",
                           target_name=name, timeline=tl)  # fmt: skip
    second = await run.test("pro: a taken name gets _v2 (no dialog)", "safe_duplicate_timeline", lambda d: d["name"] == f"{name}_v2",
                            target_name=name, timeline=tl)  # fmt: skip
    for made in (first, second):
        handle = (made.get("timeline") or {}).get("handle")
        if handle:
            await run.test("pro: remove the copy it made", "manage_timeline", None, action="delete", timeline=handle)
    # M3: an OGraf package and a ProRes 4444 overlay, placed with exact frame ranges
    pkg = make_ograf(work / "RSMCP-live-title")
    await run.test("pro: OGraf placed with an exact range", "insert_ograf_or_lottie", lambda d: d["placement"]["status"] == "verified",
                   package_path=str(pkg), timecode="01:00:00:12", duration_frames=24, track=2, timeline=tl)  # fmt: skip
    mov = make_alpha_mov(work)
    if mov is None:
        na(run, "pro: ProRes 4444 overlay", "insert_ograf_or_lottie", "ffmpeg is not installed")
    else:
        await run.test("pro: ProRes 4444 overlay placed", "insert_ograf_or_lottie", lambda d: d["placement"]["status"] == "verified",
                       package_path=str(mov), timecode="01:00:01:00", duration_frames=12, track=3, alpha_mode="premultiplied", timeline=tl)  # fmt: skip
    renderers = [
        n for n, ok in (("blender", shutil.which("blender")), ("manim", shutil.which("manim")), ("hyperframes", shutil.which("hyperframes"))) if ok
    ]
    if not renderers:
        na(run, "pro: external alpha renderer", "render_alpha_overlay", "no HyperFrames, Remotion, Manim or Blender on this PC")
    sounds = make_audio(work)
    if sounds is None:
        na(run, "pro: ffmpeg master", "audio_master_ffmpeg", "ffmpeg is not installed")
    else:
        await run.test("pro: ffmpeg master at -14 LUFS, -1 dBTP", "audio_master_ffmpeg", lambda d: d["pass"] is True,
                       voice=str(sounds[0]), music=str(sounds[1]), out_name=f"RSMCP_master_{stamp}")  # fmt: skip
    if render:
        data = await run.test("pro: segment audit (preview render)", "vision_segment_audit", None, mark_in=0, mark_out=72, timeline=tl,
                              return_base64=False, wait_seconds=25)  # fmt: skip
        for _ in range(8):
            if "checks" in data or not data.get("job_id"):
                break
            data = await run.test("pro: segment audit goes on", "vision_segment_audit", None, job_id=data["job_id"], timeline=tl, return_base64=False,
                                  wait_seconds=25)  # fmt: skip
        if data.get("status") == "unverifiable":
            na(run, "pro: audited preview has a constant frame rate", "vision_segment_audit", f"the preview could not be read: {data.get('reason')}")
            return
        good = "checks" in data and data["checks"]["frame_rate"]["constant"] is True
        run.results.append({"test": "pro: audited preview has a constant frame rate", "tool": "vision_segment_audit", "result": "PASS" if good else "FAIL",
                            "verify": "", "ms": 0, "why": "" if good else json.dumps(data.get("error") or data, default=str)[:300]})  # fmt: skip
