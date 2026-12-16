"""Pictures for the AI: grids of frames, motion in one picture, curves, waveforms, safe zones. Drawn with Pillow; nothing here talks to Resolve."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageStat

from .selftest import font

EDGE = 2576  # the longest side any picture may have
BYTES = 1_200_000
DARK, LIGHT, DIM, RED, GREEN, YELLOW = (20, 22, 27), (235, 238, 242), (120, 126, 136), (255, 90, 80), (90, 220, 130), (255, 210, 80)
COLORS = [(90, 200, 255), (255, 170, 80), (140, 230, 120), (240, 120, 200), (200, 180, 255), (255, 230, 120)]


def pack(img: Image.Image, edge: int, photo: bool = True) -> tuple[bytes, str]:
    """A picture that AI apps take: not larger than edge, PNG for lines and text, JPEG with quality 85 or more for photos."""
    img = img.convert("RGB")
    edge = min(edge, EDGE)
    img.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    if not photo and out.tell() <= BYTES:
        return out.getvalue(), "image/png"
    if photo or out.tell() > BYTES:
        for quality in (92, 88, 85):
            out = io.BytesIO()
            img.save(out, "JPEG", quality=quality)
            if out.tell() <= BYTES:
                break
        while out.tell() > BYTES and max(img.size) > 600:  # smaller, but never below quality 85
            img = img.resize((img.width * 4 // 5, img.height * 4 // 5), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, "JPEG", quality=85)
        return out.getvalue(), "image/jpeg"
    return out.getvalue(), "image/png"


def label(d: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, size: int = 14, fill: Any = LIGHT, back: Any = (0, 0, 0)) -> None:
    f = font(size)
    box = d.textbbox(xy, text, font=f)
    if back is not None:
        d.rectangle([box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2], fill=back)
    d.text(xy, text, font=f, fill=fill)


def stack(parts: Sequence[Image.Image], gap: int = 8) -> Image.Image:
    """Pictures below each other."""
    w = max(p.width for p in parts)
    out = Image.new("RGB", (w, sum(p.height for p in parts) + gap * (len(parts) - 1)), DARK)
    y = 0
    for p in parts:
        out.paste(p, (0, y))
        y += p.height + gap
    return out


def grid(cells: Sequence[tuple[Image.Image, str]], width: int, columns: int = 0, title: str = "") -> Image.Image:
    """Frames in rows, each with its label below."""
    n = len(cells)
    columns = columns or (n if n <= 4 else 4 if n <= 16 else 6)
    ratio = cells[0][0].height / cells[0][0].width
    if ratio > 1.2 and not columns < n:
        columns = min(n, 6)
    cw = width // columns
    ch, bar = round(cw * ratio), max(18, cw // 16)
    rows = math.ceil(n / columns)
    top = bar + 8 if title else 0
    out = Image.new("RGB", (cw * columns, top + rows * (ch + bar)), DARK)
    d = ImageDraw.Draw(out)
    if title:
        label(d, (6, 4), title, bar - 6, LIGHT, None)
    for k, (img, text) in enumerate(cells):
        x, y = (k % columns) * cw, top + (k // columns) * (ch + bar)
        out.paste(img.resize((cw - 2, ch), Image.Resampling.LANCZOS), (x + 1, y))
        label(d, (x + 4, y + ch + 1), text, max(11, bar - 7), LIGHT, None)
    return out


def onion(frames: Sequence[Image.Image], width: int) -> Image.Image:
    """All moments of a motion in one picture: early ones blue, late ones red."""
    w, h = width, round(width * frames[0].height / frames[0].width)
    small = [f.resize((w, h)).convert("L") for f in frames]
    mean = Image.new("L", (w, h))
    for n, f in enumerate(small):  # what never changes
        mean = Image.blend(mean, f, 1 / (n + 1)) if n else f.copy()
    out = ImageEnhance.Brightness(Image.merge("RGB", (mean, mean, mean))).enhance(0.35)
    for n, f in enumerate(small):
        t = n / max(1, len(small) - 1)
        color = (int(40 + 215 * t), int(90 * (1 - abs(2 * t - 1)) + 60), int(255 - 215 * t))
        moved = ImageChops.difference(f, mean).point(lambda v: min(255, int(max(0, v - 10) * 2.2)))
        out.paste(Image.new("RGB", (w, h), color), (0, 0), moved.point(lambda v: int(v * 0.75)))
    label(ImageDraw.Draw(out), (6, 6), "all moments: early = blue, late = red", max(12, w // 60))
    return out


def differences(frames: Sequence[Image.Image], names: Sequence[str], width: int) -> Image.Image:
    """What changed from each frame to the next, made bright."""
    cells = []
    for a, b, name in zip(frames, frames[1:], names[1:], strict=False):
        d = ImageChops.difference(a, b.resize(a.size)).convert("L").point(lambda v: min(255, v * 4))
        cells.append((Image.merge("RGB", (d, d, d)), name))
    return grid(cells, width, columns=min(len(cells), 12), title="change from frame to frame")


def curves(
    lines: dict[str, list[tuple[float, float]]], keys: dict[str, list[float]], width: int, height: int = 0, now: Sequence[float] = ()
) -> Image.Image:
    """Value over time of every animated input, each scaled to its own height."""
    height = height or max(160, width // 5)
    out = Image.new("RGB", (width, height), DARK)
    d = ImageDraw.Draw(out)
    pad, top = 10, 24
    xs = [x for pts in lines.values() for x, _ in pts]
    if not xs:
        label(d, (pad, 6), "no animated values", 14, DIM, None)
        return out
    x0, x1 = min(xs), max(max(xs), min(xs) + 1)

    def px(x: float) -> float:
        return pad + (x - x0) / (x1 - x0) * (width - 2 * pad)

    step = max(1, round((x1 - x0) / 12))
    for f in range(int(x0), int(x1) + 1, step):
        d.line([px(f), top, px(f), height - 18], fill=(45, 48, 56))
        label(d, (px(f) - 4, height - 16), str(f), 11, DIM, None)
    for f in now:
        d.line([px(f), top, px(f), height - 18], fill=(90, 80, 40))
    legend = pad
    for n, (name, pts) in enumerate(lines.items()):
        color = COLORS[n % len(COLORS)]
        low, high = min(v for _, v in pts), max(v for _, v in pts)
        span = high - low or 1.0

        def py(v: float, low: float = low, span: float = span) -> float:
            return height - 24 - (v - low) / span * (height - top - 34)

        d.line([(px(x), py(v)) for x, v in pts], fill=color, width=2, joint="curve")
        for f in keys.get(name, []):
            v = min(pts, key=lambda p: abs(p[0] - f))[1]
            d.ellipse([px(f) - 4, py(v) - 4, px(f) + 4, py(v) + 4], outline=LIGHT, fill=color)
        text = f"{name}  {low:.3g} to {high:.3g}"
        label(d, (legend, 4), text, 13, color, None)
        legend += int(d.textlength(text, font=font(13))) + 22
    return out


SPARK = " .:-=+*#%@"


def sparkline(values: Sequence[float]) -> str:
    """A curve in letters, for AIs that see no pictures."""
    low, high = min(values), max(values)
    span = high - low
    return "".join(SPARK[round((v - low) / span * (len(SPARK) - 1))] if span else SPARK[4] for v in values)


def waveform(samples: Sequence[float], width: int, height: int = 120, marks: dict[float, str] | None = None, title: str = "") -> Image.Image:
    """Loudness over time; samples from -1 to 1, marks at 0 to 1 of the width."""
    out = Image.new("RGB", (width, height), DARK)
    d = ImageDraw.Draw(out)
    mid, n = height // 2, len(samples)
    for x in range(width):
        part = samples[x * n // width : max(x * n // width + 1, (x + 1) * n // width)] if n else []
        if part:
            low, high = min(part), max(part)
            d.line([x, mid - high * mid * 0.95, x, mid - low * mid * 0.95], fill=(90, 200, 255))
    d.line([0, mid, width, mid], fill=(60, 64, 72))
    for at, text in (marks or {}).items():
        d.line([at * width, 0, at * width, height], fill=RED, width=2)
        label(d, (at * width + 4, 2), text, 12)
    if title:
        label(d, (6, height - 18), title, 12)
    return out


def zone(
    img: Image.Image,
    box: tuple[float, float, float, float],
    boxes: dict[str, tuple[float, float, float, float]] | None = None,
    title: str = "",
    extra: Sequence[tuple[float, float, float, float]] = (),
) -> Image.Image:
    """Lines around the safe area (left, bottom, right, top from 0 to 1) and around found things: green inside, red outside."""
    out = img.convert("RGB").copy()
    w, h = out.size
    shade = Image.new("RGB", out.size, (200, 40, 40))
    mask = Image.new("L", out.size, 70)
    ImageDraw.Draw(mask).rectangle(rect(box, w, h), fill=0)
    for e in extra:
        ImageDraw.Draw(mask).rectangle(rect(e, w, h), fill=70)
    out.paste(shade, (0, 0), mask)
    d = ImageDraw.Draw(out)
    d.rectangle(rect(box, w, h), outline=YELLOW, width=2)
    for name, b in (boxes or {}).items():
        ok = inside(b, box) and not any(overlap(b, e) for e in extra)
        d.rectangle(rect(b, w, h), outline=GREEN if ok else RED, width=3)
        label(d, (b[0] * w + 4, max(0, (1 - b[3]) * h - 18)), f"{name}: {'ok' if ok else 'outside'}", 13, GREEN if ok else RED)
    if title:
        label(d, (6, 6), title, max(12, w // 60))
    return out


def rect(b: tuple[float, float, float, float], w: int, h: int) -> list[float]:
    return [b[0] * w, (1 - b[3]) * h, b[2] * w, (1 - b[1]) * h]


def inside(b: Sequence[float], zone_: Sequence[float], slack: float = 0.002) -> bool:
    return b[0] >= zone_[0] - slack and b[1] >= zone_[1] - slack and b[2] <= zone_[2] + slack and b[3] <= zone_[3] + slack


def overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ------------------------------------------------------------------------------------ numbers
def stats(img: Image.Image) -> dict[str, Any]:
    """Mean color and brightness of a picture."""
    small = img.convert("RGB").resize((160, max(1, 160 * img.height // img.width)))
    r, g, b = (round(v, 1) for v in ImageStat.Stat(small).mean)
    hist = small.convert("L").histogram()
    total, seen, out = sum(hist), 0, {}
    wanted = {1: "luma_p1", 50: "luma_p50", 99: "luma_p99"}
    for v, n in enumerate(hist):
        seen += n
        for p in [p for p in wanted if seen >= total * p / 100]:
            out[wanted.pop(p)] = v
    return {"mean_rgb": [r, g, b], **out}


def compare(a: Image.Image, b: Image.Image) -> dict[str, float]:
    """How different two pictures are: MAE (0 = the same), PSNR in dB (higher = more alike), SSIM (1 = the same)."""
    w = 256
    h = max(1, w * a.height // a.width)
    x, y = a.convert("RGB").resize((w, h)), b.convert("RGB").resize((w, h))
    diff = ImageStat.Stat(ImageChops.difference(x, y))
    mse = sum(diff.rms[n] ** 2 for n in range(3)) / 3
    gx, gy = list(x.convert("L").tobytes()), list(y.convert("L").tobytes())  # one byte per pixel in mode L (getdata goes in Pillow 14)
    scores = []
    for top in range(0, h - 7, 8):
        for left in range(0, w - 7, 8):
            pa = [gx[(top + j) * w + left + i] for j in range(8) for i in range(8)]
            pb = [gy[(top + j) * w + left + i] for j in range(8) for i in range(8)]
            ma, mb = sum(pa) / 64, sum(pb) / 64
            va, vb = sum((v - ma) ** 2 for v in pa) / 64, sum((v - mb) ** 2 for v in pb) / 64
            cov = sum((p - ma) * (q - mb) for p, q in zip(pa, pb, strict=True)) / 64
            scores.append((2 * ma * mb + 6.5) * (2 * cov + 58.5) / ((ma * ma + mb * mb + 6.5) * (va + vb + 58.5)))
    return {
        "mae": round(sum(diff.mean) / 3, 3),
        "psnr_db": round(10 * math.log10(255 * 255 / mse), 2) if mse > 0 else 99.0,
        "ssim": round(sum(scores) / max(1, len(scores)), 4),
    }


def flags(frames: Sequence[Image.Image]) -> list[str]:
    """Black, frozen and flash frames in a row of neighbouring frames."""
    out = []
    luma = [ImageStat.Stat(f.convert("L").resize((64, 36))).mean[0] for f in frames]
    same = [
        ImageStat.Stat(ImageChops.difference(a.convert("L").resize((64, 36)), b.convert("L").resize((64, 36)))).mean[0]
        for a, b in zip(frames, frames[1:], strict=False)
    ]
    if any(v < 4 for v in luma):
        out.append("black frame")
    if len(same) >= 2 and sum(v < 0.05 for v in same) >= 2:
        out.append("frozen picture")
    for k in range(1, len(luma) - 1):
        if luma[k] - max(luma[k - 1], luma[k + 1]) > 60:
            out.append("flash frame")
    return out
