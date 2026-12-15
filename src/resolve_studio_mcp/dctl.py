"""DCTL code for the Color page tools that scripts cannot reach (curves, RGB mixer, qualifiers, windows), written from numbers.

Resolve has no scripting call for its curves, RGB mixer, HSL qualifier or power windows. A DCTL is Resolve's own documented colour
program (Developer/DaVinciCTL/README.txt): one transform() per pixel that also gets the pixel's place (p_X, p_Y), so a node with a
generated DCTL does the same job. Only numbers from the request go into the code, never text, so nothing can be smuggled into it.

Colours are the node's input values (0..1 in the timeline's colour space); values above 1 pass the curves with the slope of the last
segment, so highlights are not clipped. Coordinates of windows: x from the left, y from the top, both 0..1 of the frame.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from .errors import need

CHANNELS = ("master", "red", "green", "blue")
CORRECTION_KEYS = {"exposure", "gain", "offset", "saturation", "hue_shift", "contrast", "pivot"}
KEY_KEYS = {"hue_center", "hue_width", "sat_min", "sat_max", "lum_min", "lum_max", "softness"}
WINDOW_KEYS = {"shape", "center", "size", "softness", "angle", "invert"}

HEAD = """// Made by resolve-studio-mcp (color_dctl). Kind: {kind}. Settings: {facts}
__DEVICE__ float rs_step(float a, float b, float x) {{
    if (b <= a) return x < a ? 0.0f : 1.0f;
    float t = _saturatef((x - a) / (b - a));
    return t * t * (3.0f - 2.0f * t);
}}
__DEVICE__ float rs_luma(float3 c) {{ return 0.2126f * c.x + 0.7152f * c.y + 0.0722f * c.z; }}
"""


def num(x: float) -> str:
    """A float literal DCTL accepts (no exponent, an f at the end)."""
    v = float(x)
    need(math.isfinite(v), "BAD_ARGUMENTS", "Every number must be finite.")
    return f"{v:.6f}f"


def _number(value: Any, name: str, low: float, high: float) -> float:
    need(isinstance(value, (int, float)) and not isinstance(value, bool), "BAD_ARGUMENTS", f"{name} must be a number.")
    v = float(value)
    need(low <= v <= high, "BAD_ARGUMENTS", f"{name} must be from {low:g} to {high:g} (it is {v:g}).")
    return v


def _triple(value: Any, name: str, low: float, high: float, default: float) -> list[float]:
    if value is None:
        return [default] * 3
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [_number(value, name, low, high)] * 3
    need(isinstance(value, list) and len(value) == 3, "BAD_ARGUMENTS", f"{name} must be one number or [r, g, b].")
    return [_number(v, name, low, high) for v in value]


# ---------------------------------------------------------------------- curves (monotone: no overshoot between points)
def tangents(xs: list[float], ys: list[float]) -> list[float]:
    """Fritsch-Carlson tangents: the curve through the points never swings past them."""
    n = len(xs)
    d = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(n - 1)]
    m = [d[0]] + [0.0 if d[k - 1] * d[k] <= 0 else (d[k - 1] + d[k]) / 2 for k in range(1, n - 1)] + [d[-1]]
    for k in range(n - 1):
        if d[k] == 0:
            m[k] = m[k + 1] = 0.0
            continue
        a, b = m[k] / d[k], m[k + 1] / d[k]
        s = a * a + b * b
        if s > 9:
            t = 3 / math.sqrt(s)
            m[k], m[k + 1] = t * a * d[k], t * b * d[k]
    return m


def curve_value(points: list[list[float]], x: float) -> float:
    """The same curve in Python, for the tests and to tell the person what a value becomes."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    m = tangents(xs, ys)
    if x <= xs[0]:
        return ys[0] + m[0] * (x - xs[0])
    if x >= xs[-1]:
        return ys[-1] + m[-1] * (x - xs[-1])
    k = max(i for i in range(len(xs) - 1) if xs[i] <= x)
    h = xs[k + 1] - xs[k]
    t = (x - xs[k]) / h
    return (2 * t**3 - 3 * t**2 + 1) * ys[k] + (t**3 - 2 * t**2 + t) * h * m[k] + (-2 * t**3 + 3 * t**2) * ys[k + 1] + (t**3 - t**2) * h * m[k + 1]


def check_points(points: Any, name: str) -> list[list[float]]:
    need(isinstance(points, list) and len(points) >= 2, "BAD_ARGUMENTS", f"{name}: give at least 2 points [[x, y], ...].")
    need(len(points) <= 32, "BAD_ARGUMENTS", f"{name}: at most 32 points.")
    out = []
    for p in points:
        need(isinstance(p, list) and len(p) == 2, "BAD_ARGUMENTS", f"{name}: every point is [x, y].")
        out.append([_number(p[0], f"{name} x", 0.0, 1.0), _number(p[1], f"{name} y", -0.5, 1.5)])
    xs = [p[0] for p in out]
    need(all(a < b for a, b in zip(xs, xs[1:])), "BAD_ARGUMENTS", f"{name}: x must grow from point to point.")
    return out


def curve_code(name: str, points: list[list[float]]) -> str:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    m = tangents(xs, ys)
    lines = [f"__DEVICE__ float rs_{name}(float x) {{"]
    lines.append(f"    if (x <= {num(xs[0])}) return {num(ys[0])} + {num(m[0])} * (x - {num(xs[0])});")
    for k in range(len(xs) - 1):
        h = xs[k + 1] - xs[k]
        lines.append(f"    if (x <= {num(xs[k + 1])}) {{")
        lines.append(f"        float t = (x - {num(xs[k])}) / {num(h)};")
        lines.append(
            f"        return (2.0f*t*t*t - 3.0f*t*t + 1.0f) * {num(ys[k])} + (t*t*t - 2.0f*t*t + t) * {num(h * m[k])}"
            f" + (-2.0f*t*t*t + 3.0f*t*t) * {num(ys[k + 1])} + (t*t*t - t*t) * {num(h * m[k + 1])};"
        )
        lines.append("    }")
    lines.append(f"    return {num(ys[-1])} + {num(m[-1])} * (x - {num(xs[-1])});")
    lines.append("}")
    return "\n".join(lines)


# ---------------------------------------------------------------------- one colour correction (used inside and outside a key)
def check_correction(spec: Any, name: str) -> dict[str, Any]:
    spec = spec or {}
    need(isinstance(spec, dict), "BAD_ARGUMENTS", f"{name} must be an object.")
    wrong = sorted(set(spec) - CORRECTION_KEYS)
    need(not wrong, "BAD_ARGUMENTS", f"{name}: unknown {wrong}.", f"Use some of: {', '.join(sorted(CORRECTION_KEYS))}.")
    return {
        "exposure": _number(spec.get("exposure", 0.0), f"{name}.exposure", -6.0, 6.0),
        "gain": _triple(spec.get("gain"), f"{name}.gain", 0.0, 8.0, 1.0),
        "offset": _triple(spec.get("offset"), f"{name}.offset", -1.0, 1.0, 0.0),
        "saturation": _number(spec.get("saturation", 1.0), f"{name}.saturation", 0.0, 4.0),
        "hue_shift": _number(spec.get("hue_shift", 0.0), f"{name}.hue_shift", -180.0, 180.0),
        "contrast": _number(spec.get("contrast", 1.0), f"{name}.contrast", 0.0, 4.0),
        "pivot": _number(spec.get("pivot", 0.435), f"{name}.pivot", 0.0, 1.0),
    }


def hue_matrix(degrees: float) -> list[list[float]]:
    """Rotation about the grey axis: the hue turns, grey stays grey."""
    a = math.radians(degrees)
    c, s, k = math.cos(a), math.sin(a), 1 / 3
    q = math.sqrt(k)
    return [
        [c + (1 - c) * k, k * (1 - c) - q * s, k * (1 - c) + q * s],
        [k * (1 - c) + q * s, c + k * (1 - c), k * (1 - c) - q * s],
        [k * (1 - c) - q * s, k * (1 - c) + q * s, c + k * (1 - c)],
    ]


def correction_code(name: str, c: dict[str, Any]) -> str:
    mult = 2 ** c["exposure"]
    g, o, h = c["gain"], c["offset"], hue_matrix(c["hue_shift"])
    return "\n".join(
        [
            f"__DEVICE__ float3 rs_{name}(float3 c) {{",
            f"    float r = c.x * {num(mult * g[0])} + {num(o[0])};",
            f"    float g = c.y * {num(mult * g[1])} + {num(o[1])};",
            f"    float b = c.z * {num(mult * g[2])} + {num(o[2])};",
            f"    r = (r - {num(c['pivot'])}) * {num(c['contrast'])} + {num(c['pivot'])};",
            f"    g = (g - {num(c['pivot'])}) * {num(c['contrast'])} + {num(c['pivot'])};",
            f"    b = (b - {num(c['pivot'])}) * {num(c['contrast'])} + {num(c['pivot'])};",
            f"    float rr = {num(h[0][0])} * r + {num(h[0][1])} * g + {num(h[0][2])} * b;",
            f"    float gg = {num(h[1][0])} * r + {num(h[1][1])} * g + {num(h[1][2])} * b;",
            f"    float bb = {num(h[2][0])} * r + {num(h[2][1])} * g + {num(h[2][2])} * b;",
            "    float l = 0.2126f * rr + 0.7152f * gg + 0.0722f * bb;",
            f"    return make_float3(l + {num(c['saturation'])} * (rr - l), l + {num(c['saturation'])} * (gg - l), l + {num(c['saturation'])} * (bb - l));",
            "}",
        ]
    )


# ---------------------------------------------------------------------- keys: an HSL qualifier and windows
def check_key(spec: Any) -> dict[str, float]:
    need(isinstance(spec, dict) and spec, "BAD_ARGUMENTS", "qualifier needs key: {hue_center, hue_width, sat_min, ...}.")
    wrong = sorted(set(spec) - KEY_KEYS)
    need(not wrong, "BAD_ARGUMENTS", f"key: unknown {wrong}.", f"Use some of: {', '.join(sorted(KEY_KEYS))}.")
    out = {
        "hue_center": _number(spec.get("hue_center", 0.0), "key.hue_center", 0.0, 360.0),
        "hue_width": _number(spec.get("hue_width", 360.0), "key.hue_width", 1.0, 360.0),
        "sat_min": _number(spec.get("sat_min", 0.0), "key.sat_min", 0.0, 1.0),
        "sat_max": _number(spec.get("sat_max", 1.0), "key.sat_max", 0.0, 1.0),
        "lum_min": _number(spec.get("lum_min", 0.0), "key.lum_min", 0.0, 1.0),
        "lum_max": _number(spec.get("lum_max", 1.0), "key.lum_max", 0.0, 1.0),
        "softness": _number(spec.get("softness", 0.1), "key.softness", 0.0, 0.5),
    }
    need(out["sat_min"] < out["sat_max"] and out["lum_min"] < out["lum_max"], "BAD_ARGUMENTS", "key: each min must be below its max.")
    return out


def key_code(k: dict[str, float]) -> str:
    soft, half = k["softness"], k["hue_width"] / 2
    hue = (
        "    float mx = _fmaxf(c.x, _fmaxf(c.y, c.z)); float mn = _fminf(c.x, _fminf(c.y, c.z)); float d = mx - mn;\n"
        "    float h = 0.0f;\n"
        "    if (d > 0.00001f) {\n"
        "        if (mx == c.x) h = 60.0f * (c.y - c.z) / d; else if (mx == c.y) h = 60.0f * ((c.z - c.x) / d + 2.0f);\n"
        "        else h = 60.0f * ((c.x - c.y) / d + 4.0f);\n"
        "        if (h < 0.0f) h += 360.0f;\n"
        "    }\n"
        "    float s = mx > 0.00001f ? d / mx : 0.0f;\n"
        "    float l = rs_luma(c);\n"
    )
    hue_part = "1.0f" if half >= 180 else (
        f"(1.0f - rs_step({num(half)}, {num(half + soft * 180)}, _fabs(_fmod(h - {num(k['hue_center'])} + 540.0f, 360.0f) - 180.0f)))"
    )  # fmt: skip
    return (
        "__DEVICE__ float rs_key(float3 c) {\n"
        + hue
        + f"    float kh = {hue_part};\n"
        + f"    float ks = rs_step({num(k['sat_min'] - soft)}, {num(k['sat_min'])}, s) * (1.0f - rs_step({num(k['sat_max'])}, {num(k['sat_max'] + soft)}, s));\n"
        + f"    float kl = rs_step({num(k['lum_min'] - soft)}, {num(k['lum_min'])}, l) * (1.0f - rs_step({num(k['lum_max'])}, {num(k['lum_max'] + soft)}, l));\n"
        + "    return kh * ks * kl;\n}"
    )


def check_window(spec: Any) -> dict[str, Any]:
    need(isinstance(spec, dict) and spec, "BAD_ARGUMENTS", "window needs window: {shape, center, size, softness}.")
    wrong = sorted(set(spec) - WINDOW_KEYS)
    need(not wrong, "BAD_ARGUMENTS", f"window: unknown {wrong}.", f"Use some of: {', '.join(sorted(WINDOW_KEYS))}.")
    shape = spec.get("shape", "ellipse")
    need(shape in ("ellipse", "rectangle", "linear"), "BAD_ARGUMENTS", "window.shape is ellipse, rectangle or linear.")
    center = spec.get("center", [0.5, 0.5])
    size = spec.get("size", [0.5, 0.5])
    need(isinstance(center, list) and len(center) == 2, "BAD_ARGUMENTS", "window.center is [x, y] (0..1, y from the top).")
    need(isinstance(size, list) and len(size) == 2, "BAD_ARGUMENTS", "window.size is [width, height] (0..1 of the frame).")
    return {
        "shape": shape,
        "center": [_number(center[0], "window.center x", -0.5, 1.5), _number(center[1], "window.center y", -0.5, 1.5)],
        "size": [_number(size[0], "window.size width", 0.01, 3.0), _number(size[1], "window.size height", 0.01, 3.0)],
        "softness": _number(spec.get("softness", 0.1), "window.softness", 0.0, 1.0),
        "angle": _number(spec.get("angle", 0.0), "window.angle", -360.0, 360.0),
        "invert": bool(spec.get("invert", False)),
    }


def window_code(w: dict[str, Any]) -> str:
    cx, cy, sx, sy, soft = w["center"][0], w["center"][1], w["size"][0] / 2, w["size"][1] / 2, w["softness"]
    lines = [
        "__DEVICE__ float rs_window(int p_Width, int p_Height, int p_X, int p_Y) {",
        "    float u = ((float)p_X + 0.5f) / (float)p_Width;",
        "    float v = ((float)p_Y + 0.5f) / (float)p_Height;",
    ]
    if w["shape"] == "ellipse":
        lines.append(
            f"    float d = _sqrtf(((u - {num(cx)}) / {num(sx)}) * ((u - {num(cx)}) / {num(sx)}) + ((v - {num(cy)}) / {num(sy)}) * ((v - {num(cy)}) / {num(sy)}));"
        )
        lines.append(f"    float k = 1.0f - rs_step({num(1 - soft)}, {num(1 + soft)}, d);")
    elif w["shape"] == "rectangle":
        lines.append(f"    float dx = _fabs(u - {num(cx)}) / {num(sx)}; float dy = _fabs(v - {num(cy)}) / {num(sy)};")
        lines.append(
            f"    float k = (1.0f - rs_step({num(1 - soft)}, {num(1 + soft)}, dx)) * (1.0f - rs_step({num(1 - soft)}, {num(1 + soft)}, dy));"
        )
    else:
        a = math.radians(w["angle"])
        lines.append(f"    float p = (u - {num(cx)}) * {num(math.cos(a))} + (v - {num(cy)}) * {num(math.sin(a))};")
        lines.append(f"    float k = 1.0f - rs_step({num(-max(soft, 0.001))}, {num(max(soft, 0.001))}, p);")
    lines.append("    return 1.0f - k;" if w["invert"] else "    return k;")
    lines.append("}")
    return "\n".join(lines)


# ---------------------------------------------------------------------- the whole program
def make(
    kind: str,
    curves: dict[str, Any] | None = None,
    matrix: list[list[float]] | None = None,
    key: dict[str, Any] | None = None,
    window: dict[str, Any] | None = None,
    inside: dict[str, Any] | None = None,
    outside: dict[str, Any] | None = None,
    show_key: bool = False,
) -> dict[str, Any]:
    """{'code': the DCTL, 'facts': the checked settings, 'name': a short stable name}."""
    facts: dict[str, Any] = {"kind": kind}
    parts: list[str] = []
    if kind == "curves":
        need(isinstance(curves, dict) and curves, "BAD_ARGUMENTS", "curves needs curves: {master|red|green|blue: [[x, y], ...]}.")
        wrong = sorted(set(curves) - set(CHANNELS))
        need(not wrong, "BAD_ARGUMENTS", f"curves: unknown channel {wrong}.", "Channels: master, red, green, blue.")
        pts = {ch: check_points(curves[ch], ch) for ch in CHANNELS if ch in curves}
        facts["curves"] = pts
        parts += [curve_code(ch, p) for ch, p in pts.items()]
        m = (lambda v: f"rs_master({v})") if "master" in pts else (lambda v: v)  # noqa: E731
        ch = {name: (lambda v, n=name: f"rs_{n}({v})") if name in pts else (lambda v: v) for name in ("red", "green", "blue")}
        body = f"    return make_float3({ch['red'](m('p_R'))}, {ch['green'](m('p_G'))}, {ch['blue'](m('p_B'))});"
    elif kind == "mixer":
        need(isinstance(matrix, list) and len(matrix) == 3 and all(isinstance(r, list) and len(r) == 3 for r in matrix), "BAD_ARGUMENTS",
             "mixer needs matrix: [[r from r, g, b], [g from r, g, b], [b from r, g, b]].")  # fmt: skip
        mx = [[_number(v, "matrix", -4.0, 4.0) for v in row] for row in matrix]
        facts["matrix"] = mx
        rows = [f"{num(r[0])} * p_R + {num(r[1])} * p_G + {num(r[2])} * p_B" for r in mx]
        body = f"    return make_float3({rows[0]}, {rows[1]}, {rows[2]});"
    elif kind in ("qualifier", "window"):
        ins, outs = check_correction(inside, "inside"), check_correction(outside, "outside")
        facts |= {"inside": ins, "outside": outs, "show_key": bool(show_key)}
        need(ins != check_correction({}, "x") or outs != check_correction({}, "x") or show_key, "BAD_ARGUMENTS",
             "Nothing would change: give inside or outside corrections (or show_key=true to see the key).")  # fmt: skip
        parts += [correction_code("inside", ins), correction_code("outside", outs)]
        if kind == "qualifier":
            facts["key"] = check_key(key)
            parts.append(key_code(facts["key"]))
            k = "rs_key(c)"
        else:
            facts["window"] = check_window(window)
            parts.append(window_code(facts["window"]))
            k = "rs_window(p_Width, p_Height, p_X, p_Y)"
        body = (
            "    float3 c = make_float3(p_R, p_G, p_B);\n"
            f"    float k = {k};\n"
            + ("    return make_float3(k, k, k);" if show_key else
               "    float3 a = rs_inside(c); float3 b = rs_outside(c);\n"
               "    return make_float3(b.x + (a.x - b.x) * k, b.y + (a.y - b.y) * k, b.z + (a.z - b.z) * k);")
        )  # fmt: skip
    else:
        need(False, "BAD_ARGUMENTS", f"Unknown kind {kind}.", "Use curves, mixer, qualifier or window.")
    stamp = json.dumps(facts, sort_keys=True)
    head = HEAD.format(kind=kind, facts=hashlib.sha256(stamp.encode()).hexdigest()[:12])
    main = "__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)\n{\n" + body + "\n}\n"
    return {
        "code": head + "\n".join(parts) + ("\n" if parts else "") + main,
        "facts": facts,
        "name": f"rsmcp_{kind}_{hashlib.sha256(stamp.encode()).hexdigest()[:10]}",
    }
