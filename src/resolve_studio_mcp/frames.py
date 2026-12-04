"""Small pictures of timeline frames, to prove that a change is really visible (or that something else stayed the same)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from PIL import Image, ImageChops, ImageStat

from .engine import Ctx
from .errors import ResolveError


def shot(c: Ctx, tl: Any, frame: int, size: int = 480) -> Any:
    """Picture of one frame (counted from the start of the timeline), or None if Resolve makes none."""
    from .toolsets.vision import write_frame

    try:
        path = write_frame(c, tl, "Timeline", frame, size)
        with Image.open(path) as img:
            return img.convert("RGB").copy()
    except (ResolveError, OSError):
        return None


def shots(c: Ctx, tl: Any, frames: Iterable[int], size: int = 480) -> dict[int, Any]:
    return {f: shot(c, tl, f, size) for f in frames}


def difference(a: Any, b: Any) -> float | None:
    """Mean difference of two pictures, 0 to 255. None if one is missing."""
    if a is None or b is None:
        return None
    if a.size != b.size:
        b = b.resize(a.size)
    return round(float(sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3), 3)


def changed(a: Any, b: Any, limit: int = 12) -> float | None:
    """Share of the picture that is different, 0 to 1. Two exports of the same frame give exactly 0."""
    if a is None or b is None:
        return None
    if a.size != b.size:
        b = b.resize(a.size)
    mask = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > limit else 0)
    return round(mask.histogram()[255] / (a.size[0] * a.size[1]), 5)


def box_of_change(a: Any, b: Any, limit: int = 24) -> tuple[float, float, float, float] | None:
    """Where two pictures differ: (left, bottom, right, top) from 0 to 1, with 0 at the bottom as in Fusion."""
    if a is None or b is None:
        return None
    mask = ImageChops.difference(a, b.resize(a.size)).convert("L").point(lambda v: 255 if v > limit else 0)
    box = mask.getbbox()
    if box is None:
        return None
    w, h = a.size
    return (round(box[0] / w, 4), round(1 - box[3] / h, 4), round(box[2] / w, 4), round(1 - box[1] / h, 4))


SAME = 0.02  # mean difference below which two exports of the same frame count as equal
VISIBLE = 0.05
SEEN = 0.0001  # share of changed pixels that counts as visible
