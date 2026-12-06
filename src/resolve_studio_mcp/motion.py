"""Ready animations. Each one gives a graph description (see fusiongraph) that can be shown, changed and built.

Timings are the usual ones from tutorials: 12 frames for something that drops in, 6 for a camera that settles, 4 for a whip. They are starting
points, not rules. Frames count from the start of the clip.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .errors import need

CLEAR = {"UseFrameFormatSettings": 1, "TopLeftRed": 0, "TopLeftGreen": 0, "TopLeftBlue": 0, "TopLeftAlpha": 0}


@dataclass
class Scene:
    """What a preset needs to know about the composition."""

    tools: dict[str, str]  # name -> type
    output: str  # what goes into MediaOut now
    text: str = ""  # the Text+ to animate, if there is one
    size: float = 0.08
    center: tuple[float, float] = (0.5, 0.5)
    words: str = ""
    length: int = 72
    aspect: float = 16 / 9
    taken: set[str] = field(default_factory=set)

    def name(self, base: str) -> str:
        """A free name such as pop_XF, pop_XF2."""
        n, name = 1, base
        while name.lower() in self.taken:
            n += 1
            name = f"{base}{n}"
        self.taken.add(name.lower())
        return name


@dataclass
class Wish:
    start: int = 0
    duration: int = 0
    ease: Any = ""
    amount: float | None = None
    direction: str = ""
    text: str = ""
    role: str = ""
    color: list[float] | None = None
    points: list[list[float]] | None = None
    delay: float | None = None
    end: int | None = None


Spec = dict[str, Any]


def transform(s: Scene, base: str, keys: list[dict[str, Any]], inputs: dict[str, Any] | None = None, source: str = "") -> Spec:
    """A Transform between the picture and MediaOut."""
    n = s.name(base)
    return {
        "nodes": [{"name": n, "type": "Transform", "inputs": inputs or {}}],
        "connections": [{"from": source or s.output, "to": n, "input": "Input"}],
        "keys": [{"node": n, **k} for k in keys],
        "modifiers": [],
        "output": n,
    }


def blend(s: Scene, keys: list[Any], base: str = "fade") -> Spec:
    """The picture over nothing, with a strength that can be keyed."""
    bg, mrg = s.name(f"{base}_BG"), s.name(f"{base}_MRG")
    return {
        "nodes": [{"name": bg, "type": "Background", "inputs": dict(CLEAR)}, {"name": mrg, "type": "Merge"}],
        "connections": [{"from": bg, "to": mrg, "input": "Background"}, {"from": s.output, "to": mrg, "input": "Foreground"}],
        "keys": [{"node": mrg, "input": "Blend", "keys": keys}],
        "modifiers": [],
        "output": mrg,
    }


def join(*specs: Spec) -> Spec:
    """Several parts after each other: each one takes the picture of the one before."""
    out: Spec = {"nodes": [], "connections": [], "keys": [], "modifiers": [], "output": ""}
    for sp in specs:
        for part in ("nodes", "connections", "keys", "modifiers"):
            out[part] = [*out[part], *sp.get(part, [])]
        out["output"] = sp.get("output") or out["output"]
    return out


def then(s: Scene, spec: Spec, more: Callable[[Scene], Spec]) -> Spec:
    """Add another part that works on the result of the first."""
    s.output = spec["output"] or s.output
    return join(spec, more(s))


# ------------------------------------------------------------------------------------ in and out
def fade_in(s: Scene, w: Wish) -> Spec:
    d = w.duration or 12
    return blend(s, [[w.start, 0, w.ease or "ease_out"], [w.start + d, 1]])


def fade_out(s: Scene, w: Wish) -> Spec:
    d = w.duration or 12
    end = w.end if w.end is not None else s.length - 1
    return blend(s, [[end - d, 1, w.ease or "ease_in"], [end, 0]])


def pop(s: Scene, w: Wish) -> Spec:
    """From nothing to a bit too big, and back to its size."""
    d, over = w.duration or 12, 0.08 if w.amount is None else w.amount
    e = w.ease or f"out_back({over})"
    if e in ("out_back", "in_back") and w.amount is not None:  # 'pop, 8 %, out_back' means out_back with that overshoot (seen live, 2026-12-05)
        e = f"{e}({over})"
    if s.text:
        return {
            "nodes": [],
            "connections": [],
            "modifiers": [],
            "output": "",
            "keys": [{"node": s.text, "input": "Size", "keys": [[w.start, 0.0, e], [w.start + d, s.size]]}],
        }
    return transform(s, "pop_XF", [{"input": "Size", "keys": [[w.start, 0.0, e], [w.start + d, 1.0]]}])


SIDES = {"up": (0.0, -1.0), "down": (0.0, 1.0), "left": (1.0, 0.0), "right": (-1.0, 0.0)}


def slide(s: Scene, w: Wish, direction: str) -> Spec:
    """Moves in that direction to its place; it starts outside the picture."""
    d, far = w.duration or 12, 1.0 if w.amount is None else w.amount
    sx, sy = SIDES[direction]
    return transform(
        s, "slide_XF", [{"input": "Center", "keys": [[w.start, [0.5 + sx * far, 0.5 + sy * far], w.ease or "cubic_out"], [w.start + d, [0.5, 0.5]]]}]
    )


def fly_in(s: Scene, w: Wish) -> Spec:
    """From the side, with a small turn that straightens out."""
    d, far = w.duration or 16, 1.2 if w.amount is None else w.amount
    sx, sy = SIDES[w.direction or "right"]
    e = w.ease or "expo_out"
    return transform(
        s,
        "fly_XF",
        [
            {"input": "Center", "keys": [[w.start, [0.5 + sx * far, 0.5 + sy * far], e], [w.start + d, [0.5, 0.5]]]},
            {"input": "Angle", "keys": [[w.start, 12.0 if sx <= 0 else -12.0, e], [w.start + d, 0.0]]},
        ],
    )


def drop_in(s: Scene, w: Wish) -> Spec:
    """Falls from above and bounces."""
    d, far = w.duration or 12, 0.7 if w.amount is None else w.amount
    return transform(s, "drop_XF", [{"input": "Center", "keys": [[w.start, [0.5, 0.5 + far], w.ease or "bounce"], [w.start + d, [0.5, 0.5]]]}])


def mask_reveal(s: Scene, w: Wish) -> Spec:
    """The words come out of an invisible edge. The mask stays, the words move; the last key is flat."""
    need(s.text, "NOT_FOUND", "mask_reveal needs a Text+.", "Use it on a title.")
    d = w.duration or 14
    height = min(0.95, max(0.04, s.size * 1.25 * s.aspect if w.amount is None else w.amount))
    sx, sy = SIDES[w.direction or "up"]
    bg, mask, mrg = s.name("reveal_BG"), s.name("reveal_MSK"), s.name("reveal_MRG")
    x, y = s.center
    hidden = [x + sx * 1.0, y + sy * height]
    return {
        "nodes": [
            {"name": bg, "type": "Background", "inputs": dict(CLEAR)},
            {"name": mask, "type": "RectangleMask", "inputs": {"Center": [0.5, y], "Width": 1.0, "Height": height}},
            {"name": mrg, "type": "Merge"},
        ],
        "connections": [
            {"from": bg, "to": mrg, "input": "Background"},
            {"from": s.output, "to": mrg, "input": "Foreground"},
            {"from": mask, "to": mrg, "input": "EffectMask"},
        ],
        "keys": [{"node": s.text, "input": "Center", "keys": [[w.start, hidden, w.ease or "cubic_out"], [w.start + d, [x, y]]]}],
        "modifiers": [],
        "output": mrg,
    }


# ------------------------------------------------------------------------------------ letter by letter
def letters(s: Scene, w: Wish, keys: list[dict[str, Any]], delay: float) -> Spec:
    need(s.text, "NOT_FOUND", "This animation needs a Text+.", "Use it on a title.")
    n = s.name("letters_FOL")
    words = w.text or s.words
    need(words, "BAD_ARGUMENTS", "The title has no words yet.", "Give text.")
    return {
        "nodes": [],
        "connections": [],
        "modifiers": [
            {
                "node": s.text,
                "input": "StyledText",
                "type": "StyledTextFollower",
                "name": n,
                "settings": {"Text": words, "Order": 0, "DelayType": 1, "Delay": delay},
            }
        ],
        "keys": [{"node": n, **k} for k in keys],
        "output": "",
    }


def cascade(s: Scene, w: Wish) -> Spec:
    """Letter after letter slides up and fades in."""
    d, far = w.duration or 10, 0.06 if w.amount is None else w.amount
    e = w.ease or "cubic_out"
    keys = [
        {"input": "Opacity1", "keys": [[w.start, 0.0, "ease_out"], [w.start + d, 1.0]]},
        {"input": "CharacterOffset", "keys": [[w.start, [0.0, -far], e], [w.start + d, [0.0, 0.0]]]},
    ]
    return letters(s, w, keys, 2.0 if w.delay is None else w.delay)


def typewriter(s: Scene, w: Wish) -> Spec:
    """Letter after letter appears at once."""
    return letters(s, w, [{"input": "Opacity1", "keys": [[w.start, 0.0, "linear"], [w.start + 1, 1.0]]}], 2.0 if w.delay is None else w.delay)


def count_up(s: Scene, w: Wish) -> Spec:
    """A number that counts. text may hold n1 as the place of the number, e.g. '$n1'."""
    need(s.text, "NOT_FOUND", "count_up needs a Text+.", "Use it on a title.")
    n = s.name("count_FRM")
    goal = 100.0 if w.amount is None else w.amount
    d = w.duration or 36
    words = w.text if "n1" in w.text else "n1"
    return {
        "nodes": [],
        "connections": [],
        "modifiers": [
            {
                "node": s.text,
                "input": "StyledText",
                "type": "KD_TextFormula",
                "name": n,
                "settings": {"Text": words, "NumbersPrecision": 0, "NumbersAddSpace": 0},
            }
        ],
        "keys": [{"node": n, "input": "n1", "keys": [[w.start, 0.0, w.ease or "expo_out"], [w.start + d, goal]]}],
        "output": "",
    }


# ------------------------------------------------------------------------------------ movement that stays
def wiggle(s: Scene, w: Wish) -> Spec:
    n = s.name("wiggle_XF")
    return {
        "nodes": [{"name": n, "type": "Transform"}],
        "connections": [{"from": s.output, "to": n, "input": "Input"}],
        "modifiers": [
            {
                "node": n,
                "input": "Center",
                "type": "PerturbPoint",
                "name": s.name("wiggle_PRT"),
                "settings": {"Strength": 0.1 if w.amount is None else w.amount, "Speed": 1.0, "Wobble": 1.0},
            }
        ],
        "keys": [],
        "output": n,
    }


def loop_pingpong(s: Scene, w: Wish) -> Spec:
    """Breathes: a little bigger and smaller, again and again."""
    d, a = w.duration or 24, 0.05 if w.amount is None else w.amount
    end = w.end if w.end is not None else s.length - 1
    keys: list[Any] = []
    f, big = w.start, False
    while f <= end and len(keys) < 60:
        keys.append([f, 1 + a if big else 1.0, w.ease or "sine_io"])
        f, big = f + d, not big
    if len(keys) < 2:
        keys.append([w.start + d, 1 + a])
    return transform(s, "loop_XF", [{"input": "Size", "keys": keys}])


def camera_settle(s: Scene, w: Wish) -> Spec:
    """The picture lands: a little too big, then it rests."""
    d, a = w.duration or 6, 0.06 if w.amount is None else w.amount
    return transform(s, "camera_XF", [{"input": "Size", "keys": [[w.start, 1 + a, w.ease or "cubic_out"], [w.start + d, 1.0]]}])


def punch_in(s: Scene, w: Wish) -> Spec:
    """An eased zoom on a clip, 1.0 to 1.15."""
    d, a = w.duration or 12, 0.15 if w.amount is None else w.amount
    return transform(s, "punch_XF", [{"input": "Size", "keys": [[w.start, 1.0, w.ease or "cubic_io"], [w.start + d, 1 + a]]}])


def whip(s: Scene, w: Wish) -> Spec:
    """A fast swing with blur: 'out' at the end of a clip, 'in' at the start of the next one."""
    d, far = w.duration or 4, 1.0 if w.amount is None else w.amount
    side = w.direction or "out"
    need(side in ("out", "in"), "BAD_ARGUMENTS", "whip: direction is 'out' (end of the clip) or 'in' (start of the next clip).")
    a = (w.end if w.end is not None else s.length - 1) - d if side == "out" else w.start
    path = (
        [[a, [0.5, 0.5], w.ease or "cubic_in"], [a + d, [0.5 - far, 0.5]]]
        if side == "out"
        else [[a, [0.5 + far, 0.5], w.ease or "cubic_out"], [a + d, [0.5, 0.5]]]
    )
    blur = [[a, 0.0, "ease_in"], [a + d, 0.1]] if side == "out" else [[a, 0.1, "ease_out"], [a + d, 0.0]]
    xf, db = s.name("whip_XF"), s.name("whip_BLR")
    return {
        "nodes": [{"name": xf, "type": "Transform", "inputs": {"Edges": 1}}, {"name": db, "type": "DirectionalBlur", "inputs": {"Angle": 0}}],
        "connections": [{"from": s.output, "to": xf, "input": "Input"}, {"from": xf, "to": db, "input": "Input"}],
        "keys": [{"node": xf, "input": "Center", "keys": path}, {"node": db, "input": "Length", "keys": blur}],
        "modifiers": [],
        "output": db,
    }


# ------------------------------------------------------------------------------------ graphics
def lower_third(s: Scene, w: Wish) -> Spec:
    """Bar, name and role, one after the other. Over the picture that is there."""
    d, e, lag = w.duration or 12, w.ease or "cubic_out", 4 if w.delay is None else int(w.delay)
    need(w.text, "BAD_ARGUMENTS", "lower_third needs text (the name).")
    r, g, b = (w.color or [0.07, 0.2, 0.55])[:3]
    bar, box, name, role = s.name("bar_BG"), s.name("bar_MSK"), s.name("name_TXT"), s.name("role_TXT")
    m1, m2, m3, base = s.name("bar_MRG"), s.name("name_MRG"), s.name("role_MRG"), s.name("lower_BG")
    under = s.output if s.output and s.tools.get(s.output) != "TextPlus" else base
    nodes: list[dict[str, Any]] = [
        {
            "name": bar,
            "type": "Background",
            "inputs": {"UseFrameFormatSettings": 1, "TopLeftRed": r, "TopLeftGreen": g, "TopLeftBlue": b, "TopLeftAlpha": 0.92},
        },
        {"name": box, "type": "RectangleMask", "inputs": {"Center": [0.24, 0.16], "Width": 0.36, "Height": 0.13}},
        {
            "name": name,
            "type": "TextPlus",
            "inputs": {
                "UseFrameFormatSettings": 1,
                "StyledText": w.text,
                "Font": "Open Sans",
                "Style": "Bold",
                "Size": 0.042,
                "Center": [0.08, 0.18],
                "HorizontalLeftCenterRight": -1,
            },
        },
        {"name": m1, "type": "Merge"},
        {"name": m2, "type": "Merge"},
    ]
    links = [
        {"from": box, "to": bar, "input": "EffectMask"},
        {"from": under, "to": m1, "input": "Background"},
        {"from": bar, "to": m1, "input": "Foreground"},
        {"from": m1, "to": m2, "input": "Background"},
        {"from": name, "to": m2, "input": "Foreground"},
    ]
    keys: list[dict[str, Any]] = [
        {"node": m1, "input": "Center", "keys": [[w.start, [-0.1, 0.5], e], [w.start + d, [0.5, 0.5]]]},
        {"node": m2, "input": "Center", "keys": [[w.start + lag, [0.4, 0.5], e], [w.start + lag + d, [0.5, 0.5]]]},
        {"node": m2, "input": "Blend", "keys": [[w.start + lag, 0.0, "ease_out"], [w.start + lag + d, 1.0]]},
    ]
    out = m2
    if under == base:
        nodes.insert(0, {"name": base, "type": "Background", "inputs": dict(CLEAR)})
    if w.role:
        nodes += [
            {
                "name": role,
                "type": "TextPlus",
                "inputs": {
                    "UseFrameFormatSettings": 1,
                    "StyledText": w.role,
                    "Font": "Open Sans",
                    "Style": "Regular",
                    "Size": 0.026,
                    "Center": [0.08, 0.13],
                    "HorizontalLeftCenterRight": -1,
                },
            },
            {"name": m3, "type": "Merge"},
        ]
        links += [{"from": m2, "to": m3, "input": "Background"}, {"from": role, "to": m3, "input": "Foreground"}]
        keys += [
            {"node": m3, "input": "Center", "keys": [[w.start + 2 * lag, [0.4, 0.5], e], [w.start + 2 * lag + d, [0.5, 0.5]]]},
            {"node": m3, "input": "Blend", "keys": [[w.start + 2 * lag, 0.0, "ease_out"], [w.start + 2 * lag + d, 1.0]]},
        ]
        out = m3
    return {"nodes": nodes, "connections": links, "keys": keys, "modifiers": [], "output": out}


def logo_reveal(s: Scene, w: Wish) -> Spec:
    """The logo in two halves, cut by one mask, that slide together and settle."""
    d, far = w.duration or 14, 0.5 if w.amount is None else w.amount
    e = w.ease or "cubic_out"
    bg, mask, left, right = s.name("logo_BG"), s.name("logo_MSK"), s.name("left_MRG"), s.name("right_MRG")
    lx, rx, both, cam = s.name("left_XF"), s.name("right_XF"), s.name("logo_MRG"), s.name("logo_XF")
    src = s.output
    return {
        "nodes": [
            {"name": bg, "type": "Background", "inputs": dict(CLEAR)},
            {"name": mask, "type": "RectangleMask", "inputs": {"Center": [0.25, 0.5], "Width": 0.5, "Height": 1.0}},
            {"name": left, "type": "Merge"},
            {"name": right, "type": "Merge", "inputs": {"ApplyMaskInverted": 1}},
            {"name": lx, "type": "Transform"},
            {"name": rx, "type": "Transform"},
            {"name": both, "type": "Merge"},
            {"name": cam, "type": "Transform"},
        ],
        "connections": [
            {"from": bg, "to": left, "input": "Background"},
            {"from": src, "to": left, "input": "Foreground"},
            {"from": mask, "to": left, "input": "EffectMask"},
            {"from": bg, "to": right, "input": "Background"},
            {"from": src, "to": right, "input": "Foreground"},
            {"from": mask, "to": right, "input": "EffectMask"},
            {"from": left, "to": lx, "input": "Input"},
            {"from": right, "to": rx, "input": "Input"},
            {"from": lx, "to": both, "input": "Background"},
            {"from": rx, "to": both, "input": "Foreground"},
            {"from": both, "to": cam, "input": "Input"},
        ],
        "keys": [
            {"node": lx, "input": "Center", "keys": [[w.start, [0.5 - far, 0.5], e], [w.start + d, [0.5, 0.5]]]},
            {"node": rx, "input": "Center", "keys": [[w.start, [0.5 + far, 0.5], e], [w.start + d, [0.5, 0.5]]]},
            {"node": cam, "input": "Size", "keys": [[w.start + d, 1.0, "ease_out"], [w.start + d + 2, 1.05, "ease_in"], [w.start + d + 6, 1.0]]},
        ],
        "modifiers": [],
        "output": cam,
    }


def route_draw(s: Scene, w: Wish) -> Spec:
    """A line that draws itself, for maps and diagrams. points from 0 to 1, x to the right, y up."""
    d = w.duration or 36
    pts = w.points or [[0.2, 0.3], [0.4, 0.6], [0.6, 0.4], [0.8, 0.7]]
    need(len(pts) >= 2 and all(len(p) == 2 for p in pts), "BAD_ARGUMENTS", "points: at least two [x, y].")
    r, g, b = (w.color or [1.0, 0.35, 0.1])[:3]
    line, mask, mrg = s.name("route_BG"), s.name("route_MSK"), s.name("route_MRG")
    base = s.name("route_CLR")
    under = s.output or base
    nodes: list[dict[str, Any]] = [
        {
            "name": line,
            "type": "Background",
            "inputs": {"UseFrameFormatSettings": 1, "TopLeftRed": r, "TopLeftGreen": g, "TopLeftBlue": b, "TopLeftAlpha": 1},
        },
        {
            "name": mask,
            "type": "PolylineMask",
            # points of a polyline are offsets from the middle; y counts in widths of the picture
            "inputs": {
                "Solid": 0,
                "BorderWidth": 0.008 if w.amount is None else w.amount,
                "CapStyle": 1,
                "Polyline": {"polyline": [[p[0] - 0.5, p[1] - 0.5] for p in pts]},
            },
        },
        {"name": mrg, "type": "Merge"},
    ]
    if not s.output:
        nodes.append({"name": base, "type": "Background", "inputs": dict(CLEAR)})
    return {
        "nodes": nodes,
        "connections": [
            {"from": mask, "to": line, "input": "EffectMask"},
            {"from": under, "to": mrg, "input": "Background"},
            {"from": line, "to": mrg, "input": "Foreground"},
        ],
        "keys": [{"node": mask, "input": "WriteLength", "keys": [[w.start, 0.0, w.ease or "in_out"], [w.start + d, 1.0]]}],
        "modifiers": [],
        "output": mrg,
    }


def particles_logo(s: Scene, w: Wish) -> Spec:
    """The picture falls apart into particles (or, with ease and keys of your own, comes together)."""
    em, tu, re_ = s.name("dust_EM"), s.name("dust_TRB"), s.name("dust_RND")
    d = w.duration or 24
    strength = 0.3 if w.amount is None else w.amount
    return {
        "nodes": [
            {"name": em, "type": "pImageEmitter", "inputs": {"XDensity": 0.15, "YDensity": 0.15, "AlphaThreshold": 0.1, "Lifespan": 200}},
            {"name": tu, "type": "pTurbulence", "inputs": {}},
            {"name": re_, "type": "pRender", "inputs": {"OutputMode": "TwoD"}},
        ],
        "connections": [
            {"from": s.output, "to": em, "input": "Input"},
            {"from": em, "to": tu, "input": "Input"},
            {"from": tu, "to": re_, "input": "Input"},
        ],
        "keys": [
            {"node": tu, "input": axis, "keys": [[w.start, 0.0, w.ease or "ease_in"], [w.start + d, strength]]} for axis in ("XStrength", "YStrength")
        ],
        "modifiers": [],
        "output": re_,
    }


def write_on(s: Scene, w: Wish) -> Spec:
    """The words write themselves on, letter by letter from the left (Text+ End). Real hand painting needs the Paint tool by hand."""
    need(s.text, "NOT_FOUND", "write_on needs a Text+.", "Use it on a title.")
    d = w.duration or 24
    return {
        "nodes": [],
        "connections": [],
        "modifiers": [],
        "output": "",
        "keys": [{"node": s.text, "input": "End", "keys": [[w.start, 0.0, w.ease or "linear"], [w.start + d, 1.0]]}],
    }


def extrude_3d(s: Scene, w: Wish) -> Spec:
    """3D letters with depth and bevel, a light, and a slow turn. A logo from an SVG file has to be brought in by hand."""
    words = w.text or s.words or "LOGO"
    d = w.duration or 48
    txt, light, scene, render = s.name("logo3d_TXT"), s.name("logo3d_LGT"), s.name("logo3d_MRG3D"), s.name("logo3d_RND")
    r, g, b = (w.color or [0.9, 0.75, 0.3])[:3]
    return {
        "nodes": [
            {
                "name": txt,
                "type": "Text3D",
                "inputs": {
                    "StyledText": words,
                    "Size": 0.35 if w.amount is None else w.amount,
                    "ExtrusionDepth": 0.08,
                    "BevelDepth": 0.01,
                    "BevelWidth": 0.01,
                    "Red1": r,
                    "Green1": g,
                    "Blue1": b,
                },
            },
            {"name": light, "type": "LightDirectional", "inputs": {"Transform3DOp.Rotate.X": -30, "Transform3DOp.Rotate.Y": -25}},
            {"name": scene, "type": "Merge3D"},
            {"name": render, "type": "Renderer3D", "inputs": {"RendererType": "RendererOpenGL", "RendererOpenGL.LightingEnabled": 1}},
        ],
        "connections": [
            {"from": txt, "to": scene, "input": "SceneInput1"},
            {"from": light, "to": scene, "input": "SceneInput2"},
            {"from": scene, "to": render, "input": "SceneInput"},
        ],
        "keys": [{"node": scene, "input": "Transform3DOp.Rotate.Y", "keys": [[w.start, -35.0, w.ease or "cubic_out"], [w.start + d, 0.0]]}],
        "modifiers": [],
        "output": render,
    }


def pip(s: Scene, w: Wish) -> Spec:
    """Picture in picture: the clip small in a corner with round edges, sliding in. direction: the corner, e.g. right (bottom right) or left."""
    d, size = w.duration or 12, 0.32 if w.amount is None else w.amount
    corner = {"right": (0.78, 0.24), "left": (0.22, 0.24), "up": (0.78, 0.76), "down": (0.22, 0.76)}.get(w.direction or "right", (0.78, 0.24))
    mask, xf = s.name("pip_MSK"), s.name("pip_XF")
    return {
        "nodes": [
            {"name": mask, "type": "RectangleMask", "inputs": {"Width": 1.0, "Height": 1.0, "CornerRadius": 0.08}},
            {"name": xf, "type": "Transform", "inputs": {"Size": size}},
        ],
        "connections": [{"from": s.output, "to": xf, "input": "Input"}, {"from": mask, "to": xf, "input": "EffectMask"}],
        "keys": [
            {
                "node": xf,
                "input": "Center",
                "keys": [[w.start, [corner[0] + (0.5 if corner[0] > 0.5 else -0.5), corner[1]], w.ease or "cubic_out"], [w.start + d, list(corner)]],
            }
        ],
        "modifiers": [],
        "output": xf,
    }


def speed_ramp(s: Scene, w: Wish) -> Spec:
    """Speed ramp inside the clip: normal, then slow (amount = slow speed, 0.25 = a quarter), then normal again, with soft changes."""
    slow, d = 0.25 if w.amount is None else w.amount, w.duration or 24
    need(0.05 <= slow < 1, "BAD_ARGUMENTS", "speed_ramp: amount is the slow speed, from 0.05 to 0.99.")
    st = s.name("ramp_TS")
    a = w.start
    # source frames: 1 per frame before a, slow during the ramp, normal after it
    b = a + d
    keys = [
        *([[0, 0.0, "linear"]] if a > 0 else []),
        [a, float(a), [0.33, 0.33, 0.6, slow]],
        [b, a + d * slow, [0.4, slow, 0.67, 0.67]],
        [b + 24, a + d * slow + 24],
    ]
    return {
        "nodes": [{"name": st, "type": "TimeStretcher"}],
        "connections": [{"from": s.output, "to": st, "input": "Input"}],
        "keys": [{"node": st, "input": "SourceTime", "keys": keys}],
        "modifiers": [],
        "output": st,
    }


def tracker_setup(s: Scene, w: Wish) -> Spec:
    """A Tracker on the clip with its pattern where you say (points: [[x, y]]). The tracking itself is started by hand in Fusion (Track Forward)."""
    at = (w.points or [[0.5, 0.5]])[0]
    t = s.name("track_TRK")
    return {
        "nodes": [{"name": t, "type": "Tracker", "inputs": {"PatternCenter1": at, "TrackedCenter1": at}}],
        "connections": [{"from": s.output, "to": t, "input": "Input"}],
        "keys": [],
        "modifiers": [],
        "output": t,
    }


def planar_setup(s: Scene, w: Wish) -> Spec:
    """A Planar Tracker for a flat surface (a screen, a sign). Draw the shape and track by hand in Fusion."""
    t = s.name("plane_TRK")
    return {
        "nodes": [{"name": t, "type": "Dimension.PlanarTracker", "inputs": {"Operation": "Track"}}],
        "connections": [{"from": s.output, "to": t, "input": "Background"}],
        "keys": [],
        "modifiers": [],
        "output": t,
    }


PRESETS: dict[str, tuple[Callable[[Scene, Wish], Spec], str]] = {
    "fade_in": (fade_in, "fades in"),
    "fade_out": (fade_out, "fades out at the end"),
    "pop": (pop, "pops in: 0 to a bit too big (amount 0.08 = 8 %) and back"),
    "slide_up": (lambda s, w: slide(s, w, "up"), "slides up into place"),
    "slide_down": (lambda s, w: slide(s, w, "down"), "slides down into place"),
    "slide_left": (lambda s, w: slide(s, w, "left"), "slides to the left into place"),
    "slide_right": (lambda s, w: slide(s, w, "right"), "slides to the right into place"),
    "mask_reveal": (mask_reveal, "words come out of an invisible edge"),
    "fly_in": (fly_in, "flies in from the side with a small turn"),
    "drop_in": (drop_in, "falls from above and bounces"),
    "cascade": (cascade, "letter after letter slides up and fades in; delay = frames between letters"),
    "typewriter": (typewriter, "letter after letter appears; delay = frames between letters"),
    "count_up": (count_up, "a number counts from 0 to amount; text may be '$n1'"),
    "wiggle": (wiggle, "small random shaking; amount = strength"),
    "loop_pingpong": (loop_pingpong, "breathes bigger and smaller again and again"),
    "camera_settle": (camera_settle, "lands a little too big and rests"),
    "whip": (whip, "fast swing with blur; direction out (end of a clip) or in (start of the next)"),
    "punch_in": (punch_in, "eased zoom into a clip; amount 0.15 = 15 %"),
    "lower_third": (lower_third, "bar, name (text) and role one after the other"),
    "logo_reveal": (logo_reveal, "two halves slide together and settle"),
    "route_draw": (route_draw, "a line draws itself through points"),
    "particles_logo": (particles_logo, "the picture falls apart into particles"),
    "write_on": (write_on, "the words write themselves on from the left"),
    "extrude_3d": (extrude_3d, "3D letters with depth, light and a slow turn; text = the words"),
    "pip": (pip, "picture in picture in a corner (direction right, left, up, down), sliding in"),
    "speed_ramp": (speed_ramp, "normal, then slow (amount 0.25), then normal, with soft changes; start and duration of the slow part"),
    "tracker_setup": (tracker_setup, "a Tracker with its pattern at points[0]; start the track by hand"),
    "planar_setup": (planar_setup, "a Planar Tracker for a flat surface; draw and track by hand"),
}


def spec_for(name: str, s: Scene, w: Wish) -> Spec:
    need(name in PRESETS, "BAD_ARGUMENTS", f"There is no animation '{name}'.", f"Use: {', '.join(PRESETS)}.")
    need(
        s.output or s.text or name in ("route_draw", "lower_third", "extrude_3d"),
        "NOT_FOUND",
        "Nothing goes into MediaOut yet, so there is nothing to animate.",
    )
    return PRESETS[name][0](s, w)
