"""Small films made with ffmpeg: one clean, and one per fault. Used by the tests of the checks."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

FPS, W, H, SECONDS = 25, 320, 180, 6
SPEECH = "sine=frequency=220:sample_rate=48000,tremolo=f=5:d=0.5"


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=120, stdin=subprocess.DEVNULL)


def shot(n: int, seconds: float = 2) -> str:
    """Three pictures that move and look different."""
    look = ("testsrc2", "mandelbrot", "testsrc2")[n]
    tone = ("", ",hue=h=120:s=1.4", ",negate")[n]
    return f"{look}=size={W}x{H}:rate={FPS},trim=duration={seconds},setpts=PTS-STARTPTS{tone},format=yuv420p"


def clean(path: Path, video: str = "", audio: str = "", size: str = "") -> Path:
    v = video or f"{shot(0)}[a];{shot(1)}[b];{shot(2)}[c];[a][b][c]concat=n=3:v=1:a=0[v]"
    a = audio or f"{SPEECH},atrim=duration={SECONDS},volume=10.3dB[s]"
    ff(
        "-filter_complex",
        f"{v};{a}",
        "-map",
        "[v]",
        "-map",
        "[s]",
        "-r",
        str(FPS),
        "-c:v",
        "libx264",
        "-g",
        "12",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "pcm_s16le",
        *(["-s", size] if size else []),
        str(path),
    )
    return path


def plan(path: str = "x.mov", **more: Any) -> dict[str, Any]:
    clips = [
        {
            "id": f"c{n}",
            "source": "s1",
            "src_in": n * 50,
            "src_out": n * 50 + 50,
            "record": n * 50,
            "track": {"type": "video", "index": 1},
            "reason": "r",
        }
        for n in range(3)
    ]
    return {
        "meta": {"plan_version": "1.0", "goal": "a test film", "video_type": "other"},
        "target": {"timeline_name": "T", "fps": FPS, "width": W, "height": H},
        "sources": [{"id": "s1", "path": path, "fps": FPS, "license": {"type": "own"}}],
        "clips": clips,
        **more,
    }


def brief(**more: Any) -> dict[str, Any]:
    return {
        "goal": "a test film",
        "video_type": "other",
        "target_seconds": SECONDS,
        "sources": ["mpi:1"],
        "deliverables": [{"name": "main", "width": W, "height": H, "fps": FPS}],
        "loudness": {"lufs": -14, "true_peak": -1},
        **more,
    }
