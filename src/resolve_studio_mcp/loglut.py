"""Camera log to Rec.709, calculated from the formulas and primaries the camera makers publish. A simple tone curve, not a maker's own look."""

from __future__ import annotations

from collections.abc import Callable

RGB = tuple[float, float, float]
Matrix = list[list[float]]


def slog3(x: float) -> float:
    v = x * 1023
    return 10 ** ((v - 420) / 261.5) * 0.19 - 0.01 if v >= 171.2102946929 else (v - 95) * 0.01125 / (171.2102946929 - 95)


def vlog(x: float) -> float:
    return (x - 0.125) / 5.6 if x < 0.181 else 10 ** ((x - 0.598206) / 0.241514) - 0.00873


def logc3(x: float) -> float:
    return (10 ** ((x - 0.385537) / 0.247190) - 0.052272) / 5.555556 if x > 5.367655 * 0.010591 + 0.092809 else (x - 0.092809) / 5.367655


def clog3(x: float) -> float:
    if x < 0.097465473:
        y = -(10 ** ((0.12783901 - x) / 0.36726845) - 1) / 14.98325
    elif x <= 0.15277891:
        y = (x - 0.12512219) / 1.9754798
    else:
        y = (10 ** ((x - 0.12240537) / 0.36726845) - 1) / 14.98325
    return y * 0.9


def davinci(x: float) -> float:
    return x / 10.44426855 if x <= 0.02740668 else 2 ** (x / 0.07329248 - 7.0) - 0.0075


# name: (what, curve, code of 18 % gray, primaries r g b as x, y). White is D65 everywhere.
CAMERAS: dict[str, tuple[str, Callable[[float], float], float, list[tuple[float, float]]]] = {
    "slog3": ("Sony S-Log3, S-Gamut3.Cine", slog3, 420 / 1023, [(0.766, 0.275), (0.225, 0.800), (0.089, -0.087)]),
    "vlog": ("Panasonic V-Log, V-Gamut", vlog, 0.4233, [(0.730, 0.280), (0.165, 0.840), (0.100, -0.030)]),
    "logc3": ("ARRI LogC3 EI 800, Wide Gamut 3", logc3, 0.3910, [(0.6840, 0.3130), (0.2210, 0.8480), (0.0861, -0.1020)]),
    "clog3": ("Canon Log 3, Cinema Gamut", clog3, 0.3434, [(0.740, 0.270), (0.170, 1.140), (0.080, -0.100)]),
    "davinci": ("DaVinci Intermediate, DaVinci Wide Gamut", davinci, 0.3360, [(0.8000, 0.3130), (0.1682, 0.9877), (0.0790, -0.1155)]),
}
REC709 = [(0.640, 0.330), (0.300, 0.600), (0.150, 0.060)]
D65 = (0.3127, 0.3290)


def inverse(m: Matrix) -> Matrix:
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    rows = [
        [e * i - f * h, c * h - b * i, b * f - c * e],
        [f * g - d * i, a * i - c * g, c * d - a * f],
        [d * h - e * g, b * g - a * h, a * e - b * d],
    ]
    return [[v / det for v in r] for r in rows]


def times(a: Matrix, b: Matrix) -> Matrix:
    return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(len(b[0]))] for r in range(3)]


def to_xyz(primaries: list[tuple[float, float]]) -> Matrix:
    m = [[x / y for x, y in primaries], [1.0, 1.0, 1.0], [(1 - x - y) / y for x, y in primaries]]
    white = [[D65[0] / D65[1]], [1.0], [(1 - D65[0] - D65[1]) / D65[1]]]
    s = times(inverse(m), white)
    return [[m[r][c] * s[c][0] for c in range(3)] for r in range(3)]


def display(x: float) -> float:
    """Light to a Rec.709 picture: 18 % gray to 0.44, bright parts roll off softly."""
    if x <= 0:
        return 0.0
    p, top, out = 1.15, 1.02, 0.14
    s = 0.18**p * (top / out - 1)
    return min(1.0, top * x**p / (x**p + s)) ** (1 / 2.4)


def converter(camera: str) -> Callable[[RGB], RGB]:
    _, curve, _, primaries = CAMERAS[camera]
    m = times(inverse(to_xyz(REC709)), to_xyz(primaries))

    def fn(c: RGB) -> RGB:
        lin = [curve(v) for v in c]
        return tuple(display(sum(m[r][k] * lin[k] for k in range(3))) for r in range(3))  # type: ignore[return-value]

    return fn
