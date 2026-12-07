"""Easing: named curves turned into keys with handles for Fusion's Bezier splines.

An ease shapes the piece that LEAVES a key, as in CSS. A curve is [x1, y1, x2, y2]: two handles in a box from (0, 0) to (1, 1). For a piece of D
frames and a change of dV, the right handle of the left key is (x1 * D, y1 * dV) and the left handle of the right key is ((x2 - 1) * D, (y2 - 1) * dV),
both counted from their key. Fusion takes them like that from scripts; .setting and .comp files want absolute places (see setting_keys).
"""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Callable
from typing import Any

from .errors import need

LINEAR = (1 / 3, 1 / 3, 2 / 3, 2 / 3)
CURVES: dict[str, tuple[float, float, float, float]] = {
    "linear": LINEAR,
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease_in": (0.42, 0.0, 1.0, 1.0),
    "ease_out": (0.0, 0.0, 0.58, 1.0),
    "in_out": (0.42, 0.0, 0.58, 1.0),
    "sine_io": (0.37, 0.0, 0.63, 1.0),
    "cubic_in": (0.32, 0.0, 0.67, 0.0),
    "cubic_out": (0.33, 1.0, 0.68, 1.0),
    "cubic_io": (0.65, 0.0, 0.35, 1.0),
    "quart_out": (0.25, 1.0, 0.5, 1.0),
    "expo_out": (0.16, 1.0, 0.3, 1.0),
    "expo_io": (0.87, 0.0, 0.13, 1.0),
    "in_back": (0.36, 0.0, 0.66, -0.56),
}
EXTRA = ("hold", "step", "out_back", "settle", "elastic", "bounce")
NAMES = (*CURVES, *EXTRA)
MEANING = {
    "linear": "constant speed; for spins, scrolls and waypoints",
    "hold": "stays, then jumps at the next key (the same as step)",
    "ease_out": "fast start, soft stop; for things that come in",
    "ease_in": "soft start, fast end; for things that go out",
    "in_out": "soft start and soft stop; for moves inside the picture",
    "cubic_out": "stronger soft stop; the usual choice for titles",
    "expo_out": "very fast start, long soft stop; modern and snappy",
    "out_back": "goes a bit too far and comes back, e.g. out_back(0.08) = 8 % too far",
    "settle": "goes too far, comes back a little too far, rests",
    "elastic": "swings several times like a spring",
    "bounce": "falls and bounces like a ball",
}


def curve_y(c: tuple[float, float, float, float], x: float) -> float:
    """Value of the curve at x from 0 to 1."""
    if x <= 0 or x >= 1:
        return 0.0 if x <= 0 else 1.0
    lo, hi = 0.0, 1.0
    for _ in range(64):
        t = (lo + hi) / 2
        if 3 * (1 - t) ** 2 * t * c[0] + 3 * (1 - t) * t * t * c[2] + t**3 < x:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    return 3 * (1 - t) ** 2 * t * c[1] + 3 * (1 - t) * t * t * c[3] + t**3


@functools.lru_cache(maxsize=64)
def back(amount: float) -> tuple[float, float, float, float]:
    """The out_back curve whose highest point is 1 + amount."""
    lo, hi = 1.0, 12.0
    for _ in range(50):
        y1 = (lo + hi) / 2
        top = max(curve_y((0.34, y1, 0.64, 1.0), n / 200) for n in range(201))
        if top < 1 + amount:
            lo = y1
        else:
            hi = y1
    return (0.34, round((lo + hi) / 2, 5), 0.64, 1.0)


def elastic(t: float) -> float:
    return 0.0 if t <= 0 else 1.0 if t >= 1 else 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * 2 * math.pi / 3) + 1


def bounce(t: float) -> float:
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        return n * (t - 1.5 / d) ** 2 + 0.75
    if t < 2.5 / d:
        return n * (t - 2.25 / d) ** 2 + 0.9375
    return n * (t - 2.625 / d) ** 2 + 0.984375


BOUNCES = (0.0, 1 / 2.75, 2 / 2.75, 2.5 / 2.75, 1.0)


def slope(f: Callable[[float], float], t: float, side: int) -> float:
    """Steepness on one side of t: -1 = before, 1 = after."""
    h = 1e-5 * side
    return (f(t + h) - f(t)) / h


def pieces(f: Callable[[float], float], knots: list[float]) -> list[tuple[float, float, float, float, float, float]]:
    """(x from, x to, y from, y to, height of the right handle, height of the left handle), exact in value and steepness at each knot.
    The handles are a third of the piece long."""
    out = []
    for a, b in zip(knots, knots[1:], strict=False):
        third = (b - a) / 3
        out.append((a, b, f(a), f(b), slope(f, a, 1) * third, -slope(f, b, -1) * third))
    return out


def hermite(part: tuple[float, float, float, float, float, float], x: float) -> float:
    """Value inside a piece, x from 0 to 1. With handles a third long, x is also the parameter of the curve."""
    _, _, ya, yb, up, down = part
    return (1 - x) ** 3 * ya + 3 * (1 - x) ** 2 * x * (ya + up) + 3 * (1 - x) * x * x * (yb + down) + x**3 * yb


@functools.lru_cache(maxsize=8)
def elastic_knots() -> tuple[float, ...]:
    """As few knots as needed for an error below 0.3 %."""
    knots = [0.0, 1.0]
    for _ in range(40):
        worst, at = 0.0, 0.0
        parts = pieces(elastic, knots)
        for part in parts:
            a, b = part[:2]
            for n in range(1, 24):
                x = n / 24
                e = abs(hermite(part, x) - elastic(a + (b - a) * x))
                if e > worst:
                    worst, at = e, a + (b - a) * x
        if worst < 0.003:
            break
        knots = sorted([*knots, at])
    return tuple(knots)


def parse(ease: Any) -> tuple[str, Any]:
    """('curve', (x1, y1, x2, y2)) or ('hold' | 'settle' | 'elastic' | 'bounce', amount)."""
    if isinstance(ease, (list, tuple)):
        need(
            len(ease) == 4 and all(isinstance(v, (int, float)) for v in ease) and 0 <= ease[0] <= 1 and 0 <= ease[2] <= 1,
            "BAD_ARGUMENTS",
            "A curve is [x1, y1, x2, y2]; x1 and x2 from 0 to 1.",
        )
        return "curve", tuple(float(v) for v in ease)
    m = re.fullmatch(r"\s*([a-z_]+)\s*(?:\(\s*([\d.]+)\s*\))?\s*", str(ease or "linear").lower())
    name = m[1] if m else ""
    if name not in NAMES:
        import difflib

        near = difflib.get_close_matches(name or str(ease), NAMES, 1)
        need(False, "BAD_ARGUMENTS", f"There is no ease '{ease}'.", (f"Did you mean {near[0]}? " if near else "") + f"Use: {', '.join(NAMES)}.")
    amount = float(m[2]) if m and m[2] else None
    if name in CURVES:
        return "curve", CURVES[name]
    if name == "out_back":
        a = 0.1 if amount is None else amount
        need(0 < a <= 1, "BAD_ARGUMENTS", "out_back(amount): how far too far, from 0.01 to 1 (0.08 = 8 %).")
        return "curve", back(round(a, 4))
    if name in ("hold", "step"):
        return "hold", None
    return name, (0.08 if amount is None else amount) if name == "settle" else None


def curve_of(ease: Any) -> Callable[[float], float]:
    """The mathematical curve from 0 to 1."""
    kind, arg = parse(ease)
    if kind == "curve":
        return lambda x: curve_y(arg, x)
    if kind == "hold":
        return lambda x: 1.0 if x >= 1 else 0.0
    if kind == "elastic":
        return elastic
    if kind == "bounce":
        return bounce
    parts = settle_parts(arg)

    def f(x: float) -> float:
        for a, b, c, ya, yb in parts:
            if x <= b:
                return ya + (yb - ya) * curve_y(c, (x - a) / (b - a))
        return 1.0

    return f


def settle_parts(a: float) -> list[tuple[float, float, tuple[float, float, float, float], float, float]]:
    io = CURVES["in_out"]
    return [(0.0, 0.55, CURVES["cubic_out"], 0.0, 1 + a), (0.55, 0.8, io, 1 + a, 1 - a / 3), (0.8, 1.0, io, 1 - a / 3, 1.0)]


def table(keys: list[Any]) -> dict[float, dict[Any, Any]]:
    """Keys for a Bezier spline from [[frame, value, ease], ...]. The ease of the last key has no meaning."""
    need(len(keys) >= 1, "BAD_ARGUMENTS", "There are no keys.")
    rows = []
    for k in keys:
        need(
            isinstance(k, (list, tuple)) and 2 <= len(k) <= 3 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in k[:2]),
            "BAD_ARGUMENTS",
            f"A key is [frame, value, ease], not {k}.",
        )
        rows.append((float(k[0]), float(k[1]), k[2] if len(k) == 3 else "linear"))
    rows.sort(key=lambda r: r[0])
    need(len({r[0] for r in rows}) == len(rows), "BAD_ARGUMENTS", "Two keys are at the same frame.")
    out: dict[float, dict[Any, Any]] = {rows[0][0]: {1: rows[0][1]}}

    def piece(f0: float, v0: float, f1: float, v1: float, c: tuple[float, float, float, float]) -> None:
        d, dv = f1 - f0, v1 - v0
        out.setdefault(f0, {1: v0})["RH"] = {1: c[0] * d, 2: c[1] * dv}
        out.setdefault(f1, {1: v1})["LH"] = {1: (c[2] - 1) * d, 2: (c[3] - 1) * dv}

    for (f0, v0, ease), (f1, v1, _) in zip(rows, rows[1:], strict=False):
        kind, arg = parse(ease)
        d, dv = f1 - f0, v1 - v0
        if kind == "curve":
            piece(f0, v0, f1, v1, arg)
        elif kind == "hold":
            if d > 1:
                piece(f0, v0, f1 - 1, v0, LINEAR)
                piece(f1 - 1, v0, f1, v1, LINEAR)
            else:
                piece(f0, v0, f1, v1, LINEAR)
        elif kind == "settle":
            for a, b, c, ya, yb in settle_parts(arg):
                piece(round(f0 + a * d, 4), v0 + ya * dv, round(f0 + b * d, 4), v0 + yb * dv, c)
        else:
            for a, b, ya, yb, up, down in pieces(elastic, list(elastic_knots())) if kind == "elastic" else pieces(bounce, list(BOUNCES)):
                fa, fb = round(f0 + a * d, 4), round(f0 + b * d, 4)
                out.setdefault(fa, {1: v0 + ya * dv})["RH"] = {1: (fb - fa) / 3, 2: up * dv}
                out.setdefault(fb, {1: v0 + yb * dv})["LH"] = {1: -(fb - fa) / 3, 2: down * dv}
    return dict(sorted(out.items()))


def evaluate(keys: dict[float, dict[Any, Any]], frame: float) -> float:
    """Value of a spline at a frame, as Fusion calculates it."""
    ks = sorted(keys)
    if frame <= ks[0]:
        return float(keys[ks[0]][1])
    if frame >= ks[-1]:
        return float(keys[ks[-1]][1])
    a = max(k for k in ks if k <= frame)
    b = min(k for k in ks if k > frame)
    d, va, vb = b - a, float(keys[a][1]), float(keys[b][1])
    dv = vb - va
    rh, lh = keys[a].get("RH"), keys[b].get("LH")
    p1 = (rh[1] / d, rh[2]) if rh else (1 / 3, dv / 3)
    p2 = (1 + lh[1] / d, lh[2]) if lh else (2 / 3, -dv / 3)
    lo, hi, x = 0.0, 1.0, (frame - a) / d
    for _ in range(64):
        t = (lo + hi) / 2
        if 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t**3 < x:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    return va + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * (dv + p2[1]) + t**3 * dv


def setting_keys(keys: dict[float, dict[Any, Any]]) -> str:
    """The same keys as text for a .setting file: there the handles are absolute places."""

    def n(v: float) -> str:
        return f"{v:.6f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))

    rows = []
    for f, k in sorted(keys.items()):
        extra = "".join(f", {h} = {{ {n(f + k[h][1])}, {n(k[1] + k[h][2])} }}" for h in ("LH", "RH") if h in k)
        rows.append(f"[{n(f)}] = {{ {n(k[1])}{extra} }}")
    return ", ".join(rows)


def kind_of(d: float, dv: float, rh: dict[Any, float] | None, lh: dict[Any, float] | None) -> str:
    """What a piece looks like: hold, arc (leaves and comes back), step, linear, ease_in, ease_out, ease_in_out, overshoot or anticipate."""
    if abs(dv) < 1e-9 or d <= 0:
        bulge = max(abs(rh[2]) if rh else 0.0, abs(lh[2]) if lh else 0.0)
        return "arc" if bulge > 1e-6 else "hold"
    if d <= 1:
        return "step"
    x1, y1 = (rh[1] / d, rh[2] / dv) if rh else (1 / 3, 1 / 3)
    x2, y2 = (1 + lh[1] / d, 1 + lh[2] / dv) if lh else (2 / 3, 2 / 3)
    ys = [curve_y((x1, y1, x2, y2), n / 50) for n in range(51)]
    if max(ys) > 1.005:
        return "overshoot"
    if min(ys) < -0.005:
        return "anticipate"
    if max(abs(y - n / 50) for n, y in enumerate(ys)) < 0.02:
        return "linear"
    start, end = ys[5], 1 - ys[45]
    if start < 0.07 and end < 0.07:
        return "ease_in_out"
    return "ease_out" if end < start else "ease_in"


def describe(keys: dict[float, dict[Any, Any]]) -> list[dict[str, Any]]:
    """Every piece between two keys, in words and numbers."""
    ks = sorted(keys)
    out = []
    for a, b in zip(ks, ks[1:], strict=False):
        d, dv = b - a, float(keys[b][1]) - float(keys[a][1])
        ease = kind_of(d, dv, keys[a].get("RH"), keys[b].get("LH"))
        row: dict[str, Any] = {"from": a, "to": b, "frames": d, "value_from": keys[a][1], "value_to": keys[b][1], "ease": ease}
        if ease == "overshoot":
            vals = [evaluate(keys, a + d * n / 100) for n in range(101)]
            far = max(vals) - keys[b][1] if dv > 0 else keys[b][1] - min(vals)
            row["overshoot_percent"] = round(100 * far / abs(dv), 1)
        out.append(row)
    return out


def overshoot(keys: dict[float, dict[Any, Any]]) -> float:
    """How far the whole curve goes beyond its last value, in percent of the way from the first to the last value (0 = not at all)."""
    ks = sorted(keys)
    first, last = float(keys[ks[0]][1]), float(keys[ks[-1]][1])
    vals = [evaluate(keys, ks[0] + (ks[-1] - ks[0]) * n / 400) for n in range(401)]
    way = last - first
    if abs(way) < 1e-9:
        return 0.0
    return round(max(0.0, 100 * ((max(vals) - last) if way > 0 else (last - min(vals))) / abs(way)), 1)
