"""Measurements behind the pro vision tools (pro upgrade M2). Pillow and ffmpeg only: no OpenCV, no numpy.

- levels(): Rec.709 luma (0.2126 R + 0.7152 G + 0.0722 B) of a full-range picture: how much lies outside legal video range (16-235),
  the mean, and whether the frame is black.
- ssim(): structural similarity of two pictures (grey, 8x8 windows on a picture at most 256 px wide).
- safe zones: the platform margins on a 1080x1920 canvas (and the 16:9 thumbnail corner), scaled to any size; overlay() draws them
  on a copy, never on the measured picture.
- audit(): a rendered segment: loudness and true peak (ebur128), black and frozen parts, constant frame rate (packet times), and
  pan speed per frame (strobing) from the shift between frames.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from . import mediacheck

# Platform margins in pixels on a 1080x1920 canvas: top, bottom, left, right (what must stay free of text and faces).
SAFE_ZONES: dict[str, tuple[int, int, int, int]] = {
    "ig_paid": (269, 672, 65, 65),
    "fb_paid": (269, 672, 65, 65),
    "ig_org": (250, 350, 65, 65),
    "yt_shorts": (110, 420, 60, 140),
    "universal_9_16": (269, 672, 65, 140),
}
THUMB_CORNER = (0.82, 0.82)  # yt_thumb_16_9: the timecode badge sits right of x 0.82 and below y 0.82
PROFILES = (*SAFE_ZONES, "yt_thumb_16_9", "none")
CUT_RESIDUAL = 12.0  # grey levels left after the best shift: above this two frames show different pictures


# ---------------------------------------------------------------------- levels and black frames
def levels(img: Image.Image) -> dict[str, Any]:
    """Rec.709 luma of a full-range RGB picture: share below 16 and above 235 (legal range), mean, and a black-frame verdict."""
    grey = img.convert("RGB").convert("L", (0.2126, 0.7152, 0.0722, 0))
    hist = grey.histogram()
    total = max(1, sum(hist))
    below, above = sum(hist[:16]), sum(hist[236:])
    mean = sum(i * n for i, n in enumerate(hist)) / total
    p99 = next((i for i, acc in enumerate(_cumulative(hist)) if acc >= 0.99 * total), 255)
    return {
        "luma_mean": round(mean, 1),
        "below_16_pct": round(100 * below / total, 2),
        "above_235_pct": round(100 * above / total, 2),
        "outside_legal_pct": round(100 * (below + above) / total, 2),
        "luma_p99": p99,
        "black_frame": mean < 20 and p99 < 40,
    }


def _cumulative(hist: list[int]) -> list[int]:
    out, acc = [], 0
    for n in hist:
        acc += n
        out.append(acc)
    return out


# ---------------------------------------------------------------------- SSIM
def _grey_small(img: Image.Image, size: tuple[int, int]) -> list[list[float]]:
    g = img.convert("L").resize(size, Image.BILINEAR)
    w, h = g.size
    px = list(g.tobytes())  # mode L: one byte per pixel, the same values as getdata (removed in Pillow 14)
    return [px[y * w : (y + 1) * w] for y in range(h)]


def ssim(a: Image.Image, b: Image.Image, width: int = 256, win: int = 8) -> float:
    """Mean SSIM of two pictures (1.0 = the same). Both are scaled to the same small grey size first."""
    w = min(width, a.width)
    h = max(win, round(a.height * w / a.width))
    x, y = _grey_small(a, (w, h)), _grey_small(b, (w, h))
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    total, n = 0.0, 0
    for top in range(0, h - win + 1, win // 2):
        for left in range(0, w - win + 1, win // 2):
            xs = [x[r][c] for r in range(top, top + win) for c in range(left, left + win)]
            ys = [y[r][c] for r in range(top, top + win) for c in range(left, left + win)]
            m = len(xs)
            mx, my = sum(xs) / m, sum(ys) / m
            vx = sum((v - mx) ** 2 for v in xs) / (m - 1)
            vy = sum((v - my) ** 2 for v in ys) / (m - 1)
            cov = sum((p - mx) * (q - my) for p, q in zip(xs, ys, strict=True)) / (m - 1)
            total += ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
            n += 1
    return round(total / max(1, n), 4)


# ---------------------------------------------------------------------- safe zones
def safe_rect(profile: str, w: int, h: int) -> tuple[int, int, int, int] | None:
    """The SAFE area (left, top, right, bottom) in pixels of a w x h canvas, scaled from 1080x1920. None for 'none' and thumbnails."""
    if profile not in SAFE_ZONES:
        return None
    top, bottom, left, right = SAFE_ZONES[profile]
    sx, sy = w / 1080, h / 1920
    return round(left * sx), round(top * sy), round(w - right * sx), round(h - bottom * sy)


def forbidden_rects(profile: str, w: int, h: int) -> list[tuple[int, int, int, int]]:
    """Where text and faces must not be: the four margins, or the thumbnail's timecode corner."""
    if profile == "yt_thumb_16_9":
        return [(round(THUMB_CORNER[0] * w), round(THUMB_CORNER[1] * h), w, h)]
    rect = safe_rect(profile, w, h)
    if rect is None:
        return []
    left, top, right, bottom = rect
    return [(0, 0, w, top), (0, bottom, w, h), (0, top, left, bottom), (right, top, w, bottom)]


def overlay(img: Image.Image, profile: str) -> Image.Image:
    """A copy with the forbidden areas tinted red and the safe edge drawn; the original stays untouched."""
    base = img.convert("RGBA")
    tint = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(tint)
    for box in forbidden_rects(profile, *base.size):
        draw.rectangle(box, fill=(255, 40, 40, 70))
    rect = safe_rect(profile, *base.size)
    if rect:
        draw.rectangle(rect, outline=(255, 255, 255, 200), width=max(2, base.width // 400))
    return Image.alpha_composite(base, tint).convert("RGB")


def collisions(box: tuple[float, float, float, float], profile: str, w: int, h: int) -> list[dict[str, Any]]:
    """Which forbidden areas a box (x1, y1, x2, y2 in pixels) touches, and by how many pixels."""
    out = []
    names = ("top", "bottom", "left", "right") if profile != "yt_thumb_16_9" else ("timecode_corner",)
    for name, (l, t, r, b) in zip(names, forbidden_rects(profile, w, h), strict=False):
        ox, oy = min(box[2], r) - max(box[0], l), min(box[3], b) - max(box[1], t)
        if ox > 0 and oy > 0:
            out.append({"zone": name, "overlap_px": [round(ox), round(oy)]})
    return out


# ---------------------------------------------------------------------- segment audit (ffmpeg)
def _run(args: list[str], timeout: float = 300) -> str:
    res = mediacheck.run(args, timeout)
    return res.stderr + res.stdout


def freezes(path: Path, noise_db: float = -60, seconds: float = 0.5, length: float = 0.0) -> list[dict[str, float]]:
    text = _run([mediacheck.program("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0?",
                 "-vf", f"freezedetect=n={noise_db}dB:d={seconds}", "-an", "-f", "null", "-"])  # fmt: skip
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", text)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", text)]
    tail = [length or (starts[-1] if starts else 0.0)] * (len(starts) - len(ends))  # still frozen at the end of the file
    return [{"from": round(s, 2), "to": round(e, 2)} for s, e in zip(starts, [*ends, *tail], strict=False)]


def frame_rate(path: Path) -> dict[str, Any]:
    """Constant frame rate check from the video packet times."""
    probe = mediacheck.program("ffprobe")
    rate = _run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate,avg_frame_rate", "-of", "csv=p=0", str(path)])
    times = sorted(
        float(x)
        for x in re.findall(
            r"^\s*(-?[\d.]+)\s*,?\s*$",
            _run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)]),
            re.M,
        )  # fmt: skip
    )
    deltas = [b - a for a, b in zip(times, times[1:], strict=False) if b > a]
    nums = [p.split("/") for p in re.findall(r"\d+/\d+", rate)]
    fps = next((int(a) / int(b) for a, b in nums if int(b)), 0.0)
    step = 1 / fps if fps else (sum(deltas) / len(deltas) if deltas else 0.0)
    worst = max((abs(d - step) for d in deltas), default=0.0)
    return {
        "fps": round(fps, 3),
        "frames": len(times),
        "max_jitter_ms": round(worst * 1000, 2),
        "constant": bool(deltas) and worst <= step / 2,
        "rates": rate.strip().splitlines()[:1],
    }


def _shift(a: list[float], b: list[float], limit: int) -> tuple[float, float]:
    """Best shift (sub-pixel) of profile b against a and the mean absolute difference left after it (large = a cut, not a move)."""
    n = len(a)
    scores = []
    for s in range(-limit, limit + 1):
        lo, hi = max(0, s), min(n, n + s)
        if hi - lo < n // 2:
            scores.append(math.inf)
            continue
        scores.append(sum(abs(a[i] - b[i - s]) for i in range(lo, hi)) / (hi - lo))
    k = min(range(len(scores)), key=lambda j: (round(scores[j], 6), abs(j - limit)))  # a tie goes to the smallest shift
    best = float(k - limit)
    if 0 < k < len(scores) - 1 and all(math.isfinite(scores[j]) for j in (k - 1, k, k + 1)):
        l, m, r = scores[k - 1], scores[k], scores[k + 1]
        den = l - 2 * m + r
        best += 0.5 * (l - r) / den if den > 0 else 0.0
    return best, scores[k]


def motion(path: Path, fps: float, max_pan_pct_per_frame: float = 0.5, size: tuple[int, int] = (480, 270)) -> dict[str, Any]:
    """Pan speed between frames from the shift of column and row profiles of small grey frames (raw bytes from ffmpeg)."""
    import subprocess

    w, h = size
    res = subprocess.run(
        [mediacheck.program("ffmpeg"), "-hide_banner", "-nostats", "-v", "error", "-i", str(path), "-map", "0:v:0",
         "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, timeout=300, stdin=subprocess.DEVNULL, creationflags=mediacheck.FLAGS,
    )  # fmt: skip
    raw, step = res.stdout, w * h
    frames = [[list(raw[f * step + r * w : f * step + (r + 1) * w]) for r in range(h)] for f in range(len(raw) // step)]
    return motion_from_frames(frames, fps, max_pan_pct_per_frame)


def motion_from_frames(frames: list[list[list[int]]], fps: float, max_pan_pct_per_frame: float = 0.5) -> dict[str, Any]:
    if len(frames) < 2:
        return {"frames": len(frames), "max_pan_pct_per_frame": 0.0, "strobe_frames": [], "pass": True}
    h, w = len(frames[0]), len(frames[0][0])
    limit_pct = max_pan_pct_per_frame * 30 / (fps or 30)  # the same speed in screen widths per second
    cols = [[sum(r[x] for r in fr) / h for x in range(w)] for fr in frames]
    rows = [[sum(r) / w for r in fr] for fr in frames]
    worst, flagged, cuts = 0.0, [], 0
    for i in range(1, len(frames)):
        dx, rx = _shift(cols[i - 1], cols[i], max(4, w // 12))
        dy, ry = _shift(rows[i - 1], rows[i], max(4, h // 12))
        if max(rx, ry) > CUT_RESIDUAL:  # the pictures do not match at any shift: a cut, not a move
            cuts += 1
            continue
        pct = 100 * max(abs(dx) / w, abs(dy) / h)  # share of the frame width (pan) or height (tilt) moved in one frame
        worst = max(worst, pct)
        if pct > limit_pct:
            flagged.append({"frame": i, "time": round(i / (fps or 30), 3), "pan_pct": round(pct, 3)})
    return {
        "frames": len(frames),
        "max_pan_pct_per_frame": round(worst, 3),
        "limit_pct_per_frame": round(limit_pct, 3),
        "strobe_frames": flagged[:20],
        "cuts": cuts,
        "pass": not flagged,
    }


def audit(path: Path, lufs_target: float = -14.0, lufs_tolerance: float = 1.0, true_peak_max: float = -1.0,
          max_pan_pct_per_frame: float = 0.5) -> dict[str, Any]:  # fmt: skip
    """Every check on one rendered file, each with pass/fail, and an overall pass."""
    m = mediacheck.measure(path)
    rate = frame_rate(path)
    froze = freezes(path, length=m["seconds"])
    mot = motion(path, rate["fps"], max_pan_pct_per_frame)
    loud_ok = m["lufs"] is not None and abs(m["lufs"] - lufs_target) <= lufs_tolerance
    peak_ok = m["true_peak"] is not None and m["true_peak"] <= true_peak_max
    checks = {
        "loudness": {"lufs": m["lufs"], "target": lufs_target, "tolerance": lufs_tolerance, "pass": loud_ok if m["has_audio"] else None},
        "true_peak": {"dbtp": m["true_peak"], "max": true_peak_max, "pass": peak_ok if m["has_audio"] else None},
        "black": {"parts": m["black"], "pass": not m["black"]},
        "frozen": {"parts": froze, "pass": not froze},
        "frame_rate": {**rate, "pass": rate["constant"]},
        "motion": mot,
    }
    verdicts = [c["pass"] for c in checks.values() if c.get("pass") is not None]
    return {"file": str(path), "seconds": m["seconds"], "checks": checks, "pass": all(verdicts), "has_audio": m["has_audio"]}


# ---------------------------------------------------------------------- titles measured offline (Pillow/FreeType)
def wrap(font: Any, text: str, max_width: float) -> tuple[list[str], bool]:
    """Greedy word wrap at max_width pixels; True when one word alone is wider (it overflows)."""
    lines: list[str] = []
    overflow = False
    for para in text.splitlines() or [""]:
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and font.getlength(trial) > max_width:
                lines.append(line)
                line = word
            else:
                line = trial
            overflow = overflow or font.getlength(word) > max_width
        lines.append(line)
    return lines, overflow


def title_box(font: Any, text: str, canvas_w: int = 1080, canvas_h: int = 1920, anchor_xy: tuple[float, float] = (0.5, 0.72),
              max_width_ratio: float = 0.8, profile: str = "universal_9_16") -> dict[str, Any]:  # fmt: skip
    """Where a title lands: its lines, its box in pixels and as parts of the canvas, and which safe-zone margins it touches.
    The block is centred on anchor_xy (parts of the canvas, y from the top)."""
    lines, overflow = wrap(font, text, max_width_ratio * canvas_w)
    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    width = max((font.getlength(line) for line in lines), default=0.0)
    height = line_h * len(lines)
    cx, cy = anchor_xy[0] * canvas_w, anchor_xy[1] * canvas_h
    box = (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)
    hits = collisions(box, profile, canvas_w, canvas_h)
    outside = box[0] < 0 or box[1] < 0 or box[2] > canvas_w or box[3] > canvas_h
    return {
        "lines": lines,
        "line_height_px": line_h,
        "bbox_px": [round(v, 1) for v in box],
        "bbox_norm": [round(box[0] / canvas_w, 4), round(box[1] / canvas_h, 4), round(box[2] / canvas_w, 4), round(box[3] / canvas_h, 4)],
        "collisions": hits,
        "overflow_word": overflow,
        "off_canvas": outside,
        "fits": not hits and not overflow and not outside,
    }


def title_preview(font: Any, result: dict[str, Any], canvas_w: int, canvas_h: int, profile: str) -> Image.Image:
    """The measured title drawn on a grey canvas with the safe-zone guides (a picture to check by eye)."""
    img = Image.new("RGB", (canvas_w, canvas_h), (40, 40, 40))
    draw = ImageDraw.Draw(img)
    x1, y1, x2, _ = result["bbox_px"]
    for n, line in enumerate(result["lines"]):
        lw = font.getlength(line)
        draw.text(((x1 + x2) / 2 - lw / 2, y1 + n * result["line_height_px"]), line, font=font, fill=(255, 255, 255))
    draw.rectangle(result["bbox_px"], outline=(80, 200, 255), width=max(2, canvas_w // 400))
    return overlay(img, profile) if profile != "none" else img
