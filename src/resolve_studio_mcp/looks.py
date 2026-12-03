"""Our own looks, calculated as .cube LUT files (33 points). Nothing is copied from any LUT pack."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

from . import loglut

RGB = tuple[float, float, float]


def clamp(x: float) -> float:
    return min(1.0, max(0.0, x))


def luma(c: RGB) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def s_curve(x: float, strength: float) -> float:
    """Contrast around middle grey; keeps 0 and 1."""
    y = 1 / (1 + math.exp(-strength * (x - 0.5)))
    low, high = 1 / (1 + math.exp(strength / 2)), 1 / (1 + math.exp(-strength / 2))
    return (y - low) / (high - low)


def contrast(c: RGB) -> RGB:
    return tuple(s_curve(x, 4.0) for x in c)  # type: ignore[return-value]


def teal_orange(c: RGB) -> RGB:
    y = luma(c)
    shadow, light = (1 - y) ** 2, y**2
    r = c[0] + 0.07 * light - 0.05 * shadow
    g = c[1] + 0.015 * light + 0.005 * shadow
    b = c[2] - 0.07 * light + 0.06 * shadow
    return tuple(s_curve(clamp(x), 2.5) for x in (r, g, b))  # type: ignore[return-value]


def black_white(c: RGB) -> RGB:
    y = s_curve(clamp(0.35 * c[0] + 0.5 * c[1] + 0.15 * c[2]), 3.0)
    return (y, y, y)


def warm(c: RGB) -> RGB:
    return (clamp(c[0] * 1.05), clamp(c[1] * 1.0), clamp(c[2] * 0.93))


def cool(c: RGB) -> RGB:
    return (clamp(c[0] * 0.94), clamp(c[1] * 1.0), clamp(c[2] * 1.06))


def faded(c: RGB) -> RGB:
    y = luma(c)
    return tuple(clamp(0.06 + 0.9 * (y + 0.82 * (x - y))) for x in c)  # type: ignore[return-value]


LOOKS: dict[str, tuple[str, Callable[[RGB], RGB]]] = {
    "contrast": ("More contrast around middle grey", contrast),
    "teal_orange": ("Warm highlights, cool shadows", teal_orange),
    "black_white": ("Black and white with some contrast", black_white),
    "warm": ("Slightly warmer", warm),
    "cool": ("Slightly cooler", cool),
    "faded": ("Lifted blacks, less color", faded),
}

LOOKS.update({f"{n}_to_rec709": (f"{about} to Rec.709", loglut.converter(n)) for n, (about, *_) in loglut.CAMERAS.items()})


def cube(name: str, size: int = 33) -> str:
    title, fn = LOOKS[name]
    rows = [
        f'TITLE "RSMCP {name}"',
        f"# {title}." + ("" if name.endswith("_to_rec709") else " For Rec.709 pictures; it does not convert log footage."),
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0 0 0",
        "DOMAIN_MAX 1 1 1",
    ]
    n = size - 1
    for b in range(size):
        for g in range(size):
            for r in range(size):
                rows.append(" ".join(f"{clamp(x):.6f}" for x in fn((r / n, g / n, b / n))))
    return "\n".join(rows) + "\n"


def write(folder: Path, names: list[str] | None = None) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n in names or list(LOOKS):
        path = folder / f"{n}.cube"
        path.write_text(cube(n), encoding="ascii", newline="\n")
        out.append(path)
    return out
