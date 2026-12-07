"""Speed ramps, freeze frames and reverse play with ffmpeg, because scripts cannot draw retime curves in Resolve. Always a new file."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .errors import need
from .mediacheck import program, run

STEPS = 10  # a ramp is made of this many short parts with a steady speed


def facts(path: Path) -> dict[str, Any]:
    res = run([program("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], 60)
    data = json.loads(res.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), None)
    need(video, "BAD_ARGUMENTS", "This file has no picture.", "Give a video file.")
    a, _, b = str(video.get("r_frame_rate", "0/1")).partition("/")
    sound = any(s["codec_type"] == "audio" for s in data["streams"])
    return {"fps_text": video["r_frame_rate"], "fps": float(a) / float(b or 1), "seconds": float(data["format"].get("duration") or 0), "sound": sound}


def expand(parts: list[dict[str, Any]], total: float) -> list[dict[str, Any]]:
    """Plain parts: {start, end, speed, reverse} or {at, hold}. A part with to_speed becomes a ramp of short steady parts."""
    need(parts, "BAD_ARGUMENTS", "No parts were given.", "Example: [{start: 0, end: 2, speed: 1}, {start: 2, end: 4, speed: 0.5}].")
    out: list[dict[str, Any]] = []
    for n, p in enumerate(parts):
        where = f"Part {n + 1}"
        if "hold" in p:
            at, hold = float(p.get("at", -1)), float(p["hold"])
            need(0 <= at < total and 0 < hold <= 60, "BAD_ARGUMENTS", f"{where}: at must be inside the file and hold 0 to 60 seconds.")
            out.append({"at": at, "hold": hold})
            continue
        start, end, speed = float(p.get("start", 0)), float(p.get("end", total)), float(p.get("speed", 1))
        need(0 <= start < end <= total + 0.05, "BAD_ARGUMENTS", f"{where}: start and end must be inside the file ({total:.2f} s).")
        end = min(end, total)
        last = float(p.get("to_speed", speed))
        need(
            0.05 <= speed <= 20 and 0.05 <= last <= 20,
            "BAD_ARGUMENTS",
            f"{where}: speeds must be 0.05 to 20.",
            "Use reverse: true to play backwards.",
        )
        if last == speed:
            out.append({"start": start, "end": end, "speed": speed, "reverse": bool(p.get("reverse"))})
            continue
        need(not p.get("reverse"), "BAD_ARGUMENTS", f"{where}: a ramp cannot play backwards.")
        step = (end - start) / STEPS
        for k in range(STEPS):
            middle = (k + 0.5) / STEPS
            out.append({"start": start + k * step, "end": start + (k + 1) * step, "speed": speed + (last - speed) * middle, "reverse": False})
    return out


def length(parts: list[dict[str, Any]]) -> float:
    return sum(p["hold"] if "hold" in p else (p["end"] - p["start"]) / p["speed"] for p in parts)


def tempo(speed: float) -> str:
    """atempo takes 0.5 to 2 without losing sound quality, so larger changes are done in steps."""
    out = []
    while speed > 2:
        out.append(2.0)
        speed /= 2
    while speed < 0.5:
        out.append(0.5)
        speed /= 0.5
    return ",".join(f"atempo={x:.6f}" for x in [*out, speed])


def command(src: Path, out: Path, parts: list[dict[str, Any]], info: dict[str, Any], smooth: bool) -> tuple[list[str], int]:
    """The ffmpeg call, and how many frames the result must have."""
    fps, rate = info["fps"], info["fps_text"]
    frames = max(1, round(length(parts) * fps))
    chain, names = [], []
    for n, p in enumerate(parts):
        if "hold" in p:
            at = math.floor(p["at"] * fps) / fps
            v = f"trim=start={max(0.0, at - 0.5 / fps):.6f}:end={at + 0.5 / fps:.6f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={p['hold']:.6f},trim=duration={p['hold']:.6f}"
            a = f"aevalsrc=0:c=stereo:s=48000:d={p['hold']:.6f}[a{n}]"
        else:
            v = (
                f"trim=start={p['start']:.6f}:end={p['end']:.6f},setpts=PTS-STARTPTS"
                + (",reverse" if p["reverse"] else "")
                + f",setpts=PTS/{p['speed']:.6f}"
            )
            if smooth and p["speed"] < 0.95:
                v += f",minterpolate=fps={rate}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir"
            back = ",areverse" if p["reverse"] else ""
            shape = "aformat=channel_layouts=stereo,aresample=48000"
            a = f"[0:a]atrim=start={p['start']:.6f}:end={p['end']:.6f},asetpts=PTS-STARTPTS{back},{tempo(p['speed'])},{shape}[a{n}]"
        chain.append(f"[0:v]{v},fps={rate},setsar=1[v{n}]")
        if info["sound"]:
            chain.append(a)
        names.append(f"[v{n}]" + (f"[a{n}]" if info["sound"] else ""))
    chain.append("".join(names) + f"concat=n={len(parts)}:v=1:a={int(info['sound'])}[vc]" + ("[ac]" if info["sound"] else ""))
    chain.append("[vc]tpad=stop_mode=clone:stop_duration=1[vo]")  # rounding must never leave a frame missing at the end
    cmd = [program("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-filter_complex", ";".join(chain), "-map", "[vo]"]
    if info["sound"]:
        cmd += ["-map", "[ac]", "-c:a", "pcm_s16le"]
    cmd += [
        "-frames:v",
        str(frames),
        "-r",
        rate,
        "-c:v",
        "prores_ks",
        "-profile:v",
        "3",
        "-pix_fmt",
        "yuv422p10le",
        "-t",
        f"{frames / fps:.6f}",
        str(out),
    ]
    return cmd, frames


def check(out: Path, frames: int) -> dict[str, Any]:
    """Count the frames of the result."""
    res = run(
        [
            program("ffprobe"),
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "json",
            str(out),
        ],
        600,
    )
    streams = json.loads(res.stdout or "{}").get("streams") or [{}]
    got = int(streams[0].get("nb_read_frames") or 0)
    return {"frames_wanted": frames, "frames_made": got, "verify": "verified" if got == frames else "mismatch"}
