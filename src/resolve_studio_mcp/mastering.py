"""Audio mastering outside Resolve (pro upgrade M3): Fairlight's mixer and Deliver's loudness normalisation cannot be scripted, so a
deterministic ffmpeg chain does it and ebur128 proves the result.

voice: highpass 80 Hz -> (afftdn) -> 48 kHz stereo float;  music: 48 kHz stereo float
voice is split: one copy is the mix, one keys the music down (sidechaincompress threshold 0.03, ratio 4, attack 5 ms, release 500 ms)
amix inputs=2 duration=first normalize=0 (never the default normalize=1, which halves both)
two-pass loudnorm I/TP/LRA with linear=true (pass 1 measures, pass 2 applies the measured values), then ebur128 measures the file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import mediacheck
from .errors import ResolveError, need


def graph(has_music: bool, denoise: bool) -> str:
    voice = "[0:a]highpass=f=80" + (",afftdn" if denoise else "") + ",aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
    if not has_music:
        return voice + "[mix]"
    return (
        voice + ",asplit=2[vox][sc];"
        "[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[music];"
        "[music][sc]sidechaincompress=threshold=0.03:ratio=4:attack=5:release=500[ducked];"
        "[vox][ducked]amix=inputs=2:duration=first:normalize=0[mix]"
    )


def _loudnorm(target: dict[str, float], measured: dict[str, Any] | None) -> str:
    base = f"loudnorm=I={target['I']:g}:TP={target['TP']:g}:LRA={target['LRA']:g}"
    if measured is None:
        return base + ":print_format=json"
    m = measured
    return (base + f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']}:linear=true:print_format=json")  # fmt: skip


def _last_json(text: str) -> dict[str, Any]:
    blocks = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", text, re.S)
    need(blocks, "CALL_FAILED", "ffmpeg gave no loudness measurement.", "Check that the file has sound.")
    return json.loads(blocks[-1])


def master(voice: Path, music: Path | None, out: Path, lufs: float = -14.0, true_peak: float = -1.0, lra: float = 7.0, denoise: bool = False,
           timeout: float = 120) -> dict[str, Any]:  # fmt: skip
    """Mix, two-pass normalise to 48 kHz stereo WAV, and measure. Answers the measurements, the loudnorm report and pass/fail."""
    for f in (voice, music):
        if f is not None and not f.is_file():
            raise ResolveError("NOT_FOUND", f"There is no file {f}.")
    ff = mediacheck.program("ffmpeg")
    inputs = ["-i", str(voice), *(["-i", str(music)] if music else [])]
    target = {"I": lufs, "TP": true_peak, "LRA": lra}
    chain = graph(music is not None, denoise)
    first = mediacheck.run([ff, "-hide_banner", "-nostats", *inputs, "-filter_complex", f"{chain};[mix]{_loudnorm(target, None)}[out]",
                            "-map", "[out]", "-f", "null", "-"], timeout)  # fmt: skip
    measured = _last_json(first.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    second = mediacheck.run([ff, "-hide_banner", "-nostats", "-y", *inputs, "-filter_complex",
                             f"{chain};[mix]{_loudnorm(target, measured)},aresample=48000,aformat=channel_layouts=stereo[out]",
                             "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(out)], timeout)  # fmt: skip
    need(out.is_file() and out.stat().st_size > 1000, "CALL_FAILED", f"ffmpeg made no master: {second.stderr[-300:]}")
    applied = _last_json(second.stderr)
    m = mediacheck.measure(out)
    ok_lufs = m["lufs"] is not None and abs(m["lufs"] - lufs) <= 1.0
    ok_peak = m["true_peak"] is not None and m["true_peak"] <= true_peak + 0.1
    return {
        "file": str(out),
        "seconds": m["seconds"],
        "measured": {"lufs": m["lufs"], "true_peak_dbtp": m["true_peak"], "loudness_range": m["loudness_range"]},
        "target": {"lufs": lufs, "true_peak_dbtp": true_peak, "lra": lra},
        "loudnorm": {"pass1_input_lufs": measured.get("input_i"), "normalization_type": applied.get("normalization_type")},
        "format": "WAV 48 kHz stereo 24-bit",
        "ducking": "voice keys the music (sidechaincompress)" if music else "no music",
        "pass": ok_lufs and ok_peak,
    }
