"""Checks of a media file with ffmpeg: loudness, silence, black picture, length. Only reads the file."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .errors import ResolveError

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def program(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise ResolveError("DEPENDENCY_MISSING", f"{name} is not installed.", "Install it with: winget install --id Gyan.FFmpeg -e.")
    return found


def run(args: list[str], timeout: float = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=FLAGS
    )


HDR_TRANSFERS = {"arib-std-b67": "HLG", "smpte2084": "PQ"}


def hdr_transfer(path: Path) -> str | None:
    """'HLG' or 'PQ' when the first video stream is HDR, else None (also when ffprobe is missing or the file cannot be read)."""
    if not shutil.which("ffprobe"):
        return None
    try:
        res = run([program("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer", "-of", "csv=p=0",
                   str(path)], 20)  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    return HDR_TRANSFERS.get(res.stdout.strip().split(",")[0].strip())


def length(path: Path) -> float:
    res = run([program("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], 60)
    try:
        return float(res.stdout.strip())
    except ValueError as exc:
        raise ResolveError("BAD_ARGUMENTS", f"{path} is not a media file ffmpeg can read.") from exc


def measure(path: Path, silence_db: float = -45, silence_s: float = 1.0, black_s: float = 0.5) -> dict[str, Any]:
    """Loudness, true peak, silent parts, black parts and length of a file."""
    if not path.is_file():
        raise ResolveError("NOT_FOUND", f"There is no file {path}.")
    ff = program("ffmpeg")
    seconds = length(path)
    a = run(
        [
            ff,
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-map",
            "0:a:0?",
            "-af",
            f"ebur128=peak=true,silencedetect=n={silence_db}dB:d={silence_s}",
            "-f",
            "null",
            "-",
        ]
    )
    v = run(
        [ff, "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0?", "-vf", f"blackdetect=d={black_s}:pix_th=0.10", "-an", "-f", "null", "-"]
    )
    tail = a.stderr[a.stderr.rfind("Summary:") :] if "Summary:" in a.stderr else ""

    def number(pattern: str) -> float | None:
        m = re.search(pattern, tail)
        return float(m.group(1)) if m else None

    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", a.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", a.stderr)]
    silence = [{"from": round(max(s, 0), 2), "to": round(e, 2)} for s, e in zip(starts, [*ends, *[seconds] * (len(starts) - len(ends))])]
    black = [{"from": round(float(s), 2), "to": round(float(e), 2)} for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", v.stderr)]
    return {
        "file": str(path),
        "seconds": round(seconds, 2),
        "has_audio": bool(tail),
        "lufs": number(r"I:\s+(-?[\d.]+) LUFS"),
        "true_peak": number(r"Peak:\s+(-?[\d.]+) dBFS"),
        "loudness_range": number(r"LRA:\s+(-?[\d.]+) LU"),
        "silence": silence,
        "black": black,
    }


def judge(
    m: dict[str, Any], expected_seconds: float | None = None, target_lufs: float | None = None, peak_limit: float | None = None
) -> list[dict[str, Any]]:
    """What is wrong with a measured file."""
    out: list[dict[str, Any]] = []

    def check(name: str, ok: bool, found: Any, wanted: Any) -> None:
        out.append({"check": name, "ok": ok, "found": found, "wanted": wanted})

    if expected_seconds is not None:
        check("length", abs(m["seconds"] - expected_seconds) <= max(0.2, expected_seconds * 0.01), m["seconds"], round(expected_seconds, 2))
    check("has sound", m["has_audio"], m["has_audio"], True)
    if target_lufs is not None and m["lufs"] is not None:
        check("loudness", abs(m["lufs"] - target_lufs) <= 1.0, m["lufs"], target_lufs)
    if peak_limit is not None and m["true_peak"] is not None:
        check("true peak", m["true_peak"] <= peak_limit, m["true_peak"], f"at most {peak_limit}")
    inner = [s for s in m["silence"] if s["from"] > 0.05 and s["to"] < m["seconds"] - 0.05]
    check("no silent gaps", not inner, inner[:10], "none")
    check("no black picture", not [b for b in m["black"] if b["to"] - b["from"] < m["seconds"]], m["black"][:10], "none")
    return out


if __name__ == "__main__":  # python -m resolve_studio_mcp.mediacheck FILE [dB] [seconds]
    import json
    import sys

    try:
        print(json.dumps(measure(Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]))))
    except ResolveError as exc:
        print(exc.message, file=sys.stderr)
        raise SystemExit(1) from exc
