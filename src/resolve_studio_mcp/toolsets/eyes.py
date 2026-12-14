"""vision: look at motion, cuts, sound, color and safe areas. Every answer has ONE picture, and its text alone is enough to judge."""

from __future__ import annotations

import array
import hashlib
import json
import math
import re
import subprocess
import tempfile
import time
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio
from PIL import Image
from pydantic import Field

from .. import ease, frames, fusiongraph, mediacheck, pictures, watchdogs
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import timelines as all_timelines
from ..handles import track_items, uid
from ..registry import tool
from .common import AsyncCtx, Wait, rate, timecode_of
from .fusion import comp_of
from .fusion_ops import read_input, reg_id, tools_of
from .render import render_steps
from .titles import moment
from .vision import Picture, write_frame

Target = Annotated[
    str, Field(description="Composition (fc:...) or clip (ti:...) handle, or a part of the timeline: '48-120' (frames) or '00:00:02:00-00:00:05:00'")
]
Timeline = Annotated[str, Field(description="Timeline handle (tl:...); empty = the open one. Not needed for a clip or composition")]
MaxEdge = Annotated[int, Field(ge=0, le=2576, description="Longest side of the picture in pixels; 0 = what the eye test found (1600 if not tested)")]


# ------------------------------------------------------------------------------------ places and evidence
def home(c: Ctx, item: Any) -> Any:
    """The timeline a clip is on."""
    u = uid(item)
    for tl in all_timelines(c.project):
        if any(uid(i) == u for _, _, i in track_items(tl)):
            return tl
    raise ResolveError("NOT_FOUND", "This clip is on no timeline.")


class Place:
    """A part of a timeline: a clip, its composition, or a range."""

    def __init__(self, c: Ctx, target: str, timeline: str = "") -> None:
        self.c, self.comp, self.item, self.handle = c, None, None, target
        if target.startswith(("fc:", "ti:")):
            self.item = c.item("ti:" + target[3:].partition(":")[0])
            self.tl = home(c, self.item)
            self.first = int(self.item.GetStart()) - int(self.tl.GetStartFrame())
            self.length = int(c.api(self.item, "TimelineItem.GetDuration"))
            if int(c.api(self.item, "TimelineItem.GetFusionCompCount") or 0):
                self.comp = comp_of(c, target)
        else:
            self.tl = c.timeline(timeline or None)
            whole = int(c.api(self.tl, "Timeline.GetEndFrame")) - int(c.api(self.tl, "Timeline.GetStartFrame"))
            a, _, b = (target or f"0-{whole}").partition("-")
            self.first = moment(c, self.tl, a)
            self.length = max(1, moment(c, self.tl, b or a) - self.first)
        self.fps, self.drop = rate(c, self.tl)

    def code(self, frame: int) -> str:
        """Timecode of a frame counted from the start of this place."""
        return timecode_of(int(self.c.api(self.tl, "Timeline.GetStartFrame")) + self.first + frame, self.fps, self.drop)


def edge_for(c: Ctx, wanted: int) -> int:
    return min(wanted or c.rt.selftest.edge(c.rt.client_key), pictures.EDGE)


def evidence(c: Ctx, tl: Any, name: str, at: str, img: Image.Image, edge: int, photo: bool = True, **facts: Any) -> Picture:
    """One picture with its file, and an id that later findings can name."""
    data, mime = pictures.pack(img, edge, photo)
    mark = hashlib.sha256(data).hexdigest()[:8]
    u = re.sub(r"\W", "", str(uid(tl) or "file"))[:12]
    folder = c.rt.config.subdir("_mcp_vision") / u
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}_{re.sub('[^0-9A-Za-z]', '', at) or '0'}_{mark}.{'png' if mime == 'image/png' else 'jpg'}"
    path.write_bytes(data)
    from io import BytesIO

    with Image.open(BytesIO(data)) as made:
        w, h = made.size
    return Picture(data, mime, evidence=f"{mark}-{u}-{at}", file=str(path), width=w, height=h, **facts)


def shot(c: Ctx, tl: Any, frame: int, size: int) -> Image.Image:
    with Image.open(write_frame(c, tl, "Timeline", frame, size)) as img:
        return img.convert("RGB").copy()


# ------------------------------------------------------------------------------------ what moves
def animated(comp: Any) -> dict[str, dict[str, Any]]:
    """{'Tool.Input': {tool, input, axes: {'' or X, Y: keys}}} of every animated input."""
    out: dict[str, dict[str, Any]] = {}
    for name, t in tools_of(comp).items():
        if reg_id(t) in fusiongraph.CURVE_TOOLS:
            continue
        for i, row in (fusiongraph.saved(t).get("Inputs") or {}).items():
            if isinstance(row, dict) and row.get("SourceOp"):
                axes = {a: k for a, k in fusiongraph.read_keys(t, i).items() if len(k) > 1}
                if axes:
                    out[f"{name}.{i}"] = {"tool": t, "input": i, "axes": axes}
    return out


def numeric(keys: dict[float, Any]) -> bool:
    """Keys with a number as value ({1: value, LH, RH}). A path or a polyline is keyed with shapes, not numbers (a route line, live 2026-12-05)."""
    return all(isinstance(k, dict) and isinstance(k.get(1), (int, float)) and not isinstance(k.get(1), bool) for k in keys.values())


def shapes_of(moving: dict[str, dict[str, Any]]) -> list[str]:
    """Animated inputs whose keys are shapes, not numbers: they move, but have no curve to draw."""
    return [f"{name}{'.' + axis if axis else ''}" for name, row in moving.items() for axis, keys in row["axes"].items() if not numeric(keys)]


def lines_of(moving: dict[str, dict[str, Any]]) -> dict[str, dict[float, dict[Any, Any]]]:
    """One line per curve; an axis that never changes is left out, and so is one keyed with shapes (see shapes_of)."""
    out = {}
    for name, row in moving.items():
        for axis, keys in row["axes"].items():
            if not numeric(keys):
                continue
            if len({round(float(k[1]), 6) for k in keys.values()}) > 1 or any(
                abs(float(k.get(h, {2: 0})[2])) > 1e-6 for k in keys.values() for h in ("LH", "RH") if h in k
            ):
                out[f"{name}{'.' + axis if axis else ''}"] = keys
    return out


NO_BOX = (
    "The title's box was not measured live: that needs a render inside Fusion, which crashed Resolve 21.2 (quirk fusion-getvalue-crash), "
    "so it is blocked on every 21.2.x. Measure it offline with vision_title_bbox (Pillow/FreeType, the same font), and look at the picture."
)


def boxes(c: Ctx, comp: Any, at: list[int]) -> dict[int, tuple[float, float, float, float] | None]:
    """Where the picture of a composition has content, per frame: (left, bottom, right, top) from 0 to 1. None for every frame unless the
    setting fusion_boxes is on: Output.GetValue renders the frame in Fusion, and on 2026-12-05 that killed Resolve 21.2.0.6 (frame 0 of a
    lower third on a 1080x1920 timeline; reproduced three times). A tool that only looks must never crash the app.

    GetValue is in Blackmagic's reference. Image.DataWindow is not in the Resolve .pyi but in Blackmagic's Fusion 8 Scripting Guide (p. 144,
    read-only, pixels left, bottom, right, top): it is read here, never written, and if it is missing the answer is None."""
    out: dict[int, tuple[float, float, float, float] | None] = dict.fromkeys(at)
    if not c.rt.config.fusion_boxes or watchdogs.live_title_box_blocked(c.rt.conn.version):  # hard block on 21.2.x (M1)
        return out
    media = next((t for t in tools_of(comp).values() if reg_id(t) == "MediaOut"), None)
    src = fusiongraph.driver(media, "Input") if media is not None else None
    for f in at:
        try:
            img = src.Output.GetValue(f) if src is not None else None
            win = img.DataWindow if img is not None else None
            if isinstance(win, dict) and len(win) >= 4:
                w, h = float(img.Width), float(img.Height)
                if win[3] > win[1] and win[4] > win[2]:
                    out[f] = (round(win[1] / w, 4), round(win[2] / h, 4), round(win[3] / w, 4), round(win[4] / h, 4))
        except Exception:  # noqa: BLE001 - no box is an answer, too
            out[f] = None
    return out


def clipped(b: tuple[float, float, float, float] | None) -> tuple[float, float, float, float] | None:
    if b is None:
        return None
    c = (max(0.0, b[0]), max(0.0, b[1]), min(1.0, b[2]), min(1.0, b[3]))
    return c if c[2] > c[0] and c[3] > c[1] else None


def pick(place: Place, lines: dict[str, dict[float, dict[Any, Any]]], n: int, spacing: str) -> list[int]:
    """Which frames to show."""
    last = place.length - 1
    ks = sorted({float(f) for k in lines.values() for f in k})
    if place.item is None or not ks:
        a, b = 0, last
    else:
        a, b = max(0, int(ks[0]) - 1), min(last, math.ceil(ks[-1]) + 3)
        if b - a > 90 and spacing != "keys":  # keys far apart (in and out): show the whole clip
            a, b = 0, last
    n = min(n, b - a + 1)
    if spacing == "keys" and ks:
        spots = {min(last, max(0, round(x))) for x in [*ks, *((p + q) / 2 for p, q in zip(ks, ks[1:], strict=False))]}
        return sorted(spots)[:n]
    if spacing == "ease" and lines:
        steps = []
        for f in range(a, b):
            steps.append(
                0.02
                + sum(abs(ease.evaluate(k, f + 1) - ease.evaluate(k, f)) / (max(abs(float(v[1])) for v in k.values()) + 1e-9) for k in lines.values())
            )
        total, seen, spots_, goal = sum(steps), 0.0, [a], 1
        for f, s in zip(range(a, b), steps, strict=True):
            seen += s
            while goal < n and seen >= total * goal / (n - 1):
                spots_.append(f + 1)
                goal += 1
        return sorted({*spots_, b})[: n + 1]
    return sorted({a + round((b - a) * k / max(1, n - 1)) for k in range(n)})


ZONES = json.loads(resources.files("resolve_studio_mcp.data").joinpath("safe_zones.json").read_text(encoding="utf-8"))["zones"]
OVERLAY = {"none": "", "safe_tiktok": "tiktok", "safe_reels": "reels", "safe_shorts": "shorts", "title_safe": "title_safe"}


def zone_check(box: tuple[float, float, float, float] | None, zone: dict[str, Any]) -> bool | None:
    if box is None:
        return None
    return pictures.inside(box, zone["safe"]) and not any(pictures.overlap(box, e) for e in zone["covered"])


@tool("vision", timeout=60)
def preview_animation(
    c: Ctx,
    target: Target,
    n: Annotated[int, Field(ge=2, le=24, description="How many frames")] = 12,
    spacing: Annotated[Literal["even", "keys", "ease"], Field(description="ease: more frames where it moves")] = "even",
    crop: Annotated[list[float], Field(description="[left, bottom, right, top] from 0 to 1; empty = the whole picture")] = [],  # noqa: B006
    title_box: Annotated[bool, Field(description="Crop to where the title moves")] = False,
    overlay: Literal["none", "safe_tiktok", "safe_reels", "safe_shorts", "title_safe"] = "none",
    panels: Annotated[list[Literal["grid", "onion", "diff", "curve"]], Field(description="Parts of the picture")] = [
        "grid",
        "onion",
        "diff",
        "curve",
    ],  # noqa: B006
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """See motion over time in ONE picture: look at an animation, a title or a part of the timeline as a grid of frames, all moments in one (onion), the
    change from frame to frame, and the curves. The text has every frame with timecode, values, place, safe area and change, the ease of each piece
    and the overshoot in percent, so it works without the picture, too. Changes nothing."""
    t0 = time.perf_counter()
    place = Place(c, target, timeline)
    moving = animated(place.comp) if place.comp is not None else {}
    lines = lines_of(moving)
    at = pick(place, lines, n, spacing)
    edge = edge_for(c, max_edge)
    columns = len(at) if len(at) <= 4 else 4 if len(at) <= 16 else 6
    size = max(320, min(960, edge // columns + 80))
    shots = [shot(c, place.tl, place.first + f, size) for f in at]
    per_frame = round((time.perf_counter() - t0) * 1000 / max(1, len(at)))
    where = boxes(c, place.comp, at) if place.comp is not None else dict.fromkeys(at)
    zone = ZONES.get(OVERLAY[overlay])
    cut: tuple[float, float, float, float] | None = None
    if crop:
        need(len(crop) == 4 and crop[0] < crop[2] and crop[1] < crop[3], "BAD_ARGUMENTS", "crop is [left, bottom, right, top].")
        cut = clipped((crop[0], crop[1], crop[2], crop[3]))
    elif title_box:
        known = [b for b in (clipped(b) for b in where.values()) if b]
        if known:
            x = (min(b[0] for b in known), min(b[1] for b in known), max(b[2] for b in known), max(b[3] for b in known))
            cut = clipped((x[0] - 0.05, x[1] - 0.05, x[2] + 0.05, x[3] + 0.05))
    rows, changes = [], [0.0]
    for a, b in zip(shots, shots[1:], strict=False):
        changes.append(frames.difference(a, b) or 0.0)
    cells = []
    for k, (f, img) in enumerate(zip(at, shots, strict=True)):
        box = where.get(f)
        row: dict[str, Any] = {
            "frame": f,
            "timecode": place.code(f),
            "percent": round(100 * (f - at[0]) / max(1, at[-1] - at[0])),
            "change": changes[k],
        }
        row["values"] = {name: round(ease.evaluate(keys, f), 4) for name, keys in lines.items()}
        if box is not None:
            row["box"] = [round(v, 3) for v in box]
        if zone is not None:
            row["safe"] = zone_check(clipped(box), zone)
        rows.append(row)
        if zone is not None:
            img = pictures.zone(img, tuple(zone["safe"]), {"": box} if box else {}, extra=zone["covered"])  # type: ignore[arg-type]
        if cut is not None:
            w, h = img.size
            img = img.crop(
                (
                    int(cut[0] * w),
                    int((1 - cut[3]) * h),
                    max(int(cut[0] * w) + 8, int(cut[2] * w)),
                    max(int((1 - cut[3]) * h) + 8, int((1 - cut[1]) * h)),
                )
            )
        cells.append((img, f"{place.code(f)[-5:]}  f{f}  {row['percent']}%"))
    width = edge if cells[0][0].width >= cells[0][0].height else min(edge, 1400)
    parts = []
    if "grid" in panels:
        parts.append(pictures.grid(cells, width, columns))
    shown = [img for img, _ in cells]
    if "onion" in panels and len(shown) >= 3:
        parts.append(pictures.onion(shown[:12], width // 2))
    if "diff" in panels and len(shown) >= 2:
        parts.append(pictures.differences(shown, [f"f{f}" for f in at], width))
    smooth = {
        name: [(at[0] + (at[-1] - at[0]) * k / 160, ease.evaluate(keys, at[0] + (at[-1] - at[0]) * k / 160)) for k in range(161)]
        for name, keys in lines.items()
    }
    if "curve" in panels and smooth:
        parts.append(pictures.curves(smooth, {name: sorted(k) for name, k in lines.items()}, width, now=at))
    img = pictures.stack(parts or [pictures.grid(cells, width, columns)])
    if img.height > edge:  # one picture, not higher than the limit
        img = img.resize((max(1, img.width * edge // img.height), edge), Image.Resampling.LANCZOS)
    pieces = {name: ease.describe(k) for name, k in lines.items()}
    facts: dict[str, Any] = {
        "target": target,
        "frames_per_second": place.fps,
        "frames": rows,
        "curves": {name: pictures.sparkline([v for _, v in pts[::4]]) for name, pts in smooth.items()},
        "eases": {
            name: [f"{p['from']:g} to {p['to']:g}: {p['ease']}" + (f" {p['overshoot_percent']} %" if "overshoot_percent" in p else "") for p in ps]
            for name, ps in pieces.items()
        },
        "max_overshoot_percent": max((p.get("overshoot_percent", 0.0) for ps in pieces.values() for p in ps), default=0.0),
        "moves_between": [f"f{at[k - 1]} and f{at[k]}" for k in range(1, len(at)) if changes[k] > frames.VISIBLE],
        "visible_motion": max(changes) > frames.VISIBLE,
        "ms_per_frame": per_frame,
    }
    if zone is not None:
        safe = [r["safe"] for r in rows if r.get("safe") is not None]
        facts["safe_zone"] = {
            "platform": OVERLAY[overlay],
            "all_frames_inside": all(safe) if safe else None,
            "outside_at": [r["frame"] for r in rows if r.get("safe") is False],
        }
    if where and any(where.values()):
        facts["box_note"] = (
            "box = where the composition has content; read from the picture's data window (Fusion 8 Scripting Guide p. 144, read only)"
        )
    return evidence(c, place.tl, "preview", place.code(at[0]), img, edge, True, **facts)


# ------------------------------------------------------------------------------------ numbers about motion
def audit(place: Place, boxes_: dict[int, Any], words: str, blur: dict[str, float]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Measured facts and findings. The limits are defaults to tune, not standards."""
    moving = animated(place.comp)
    facts: dict[str, Any] = {}
    found: list[dict[str, str]] = []

    def finding(severity: str, problem: str, fix: str) -> None:
        found.append({"severity": severity, "problem": problem, "fix": fix})

    starts = {}
    for name, keys in lines_of(moving).items():
        ps = ease.describe(keys)
        ks = sorted(keys)
        d, dv = ks[-1] - ks[-2], float(keys[ks[-1]][1]) - float(keys[ks[-2]][1])
        lh = keys[ks[-1]].get("LH")
        steep = abs(lh[2] / lh[1]) * d / abs(dv) if lh and lh[1] and abs(dv) > 1e-9 else 0.0
        flat = steep < 0.2
        gap = next((k for k in range(len(ks) - 1) if ks[k + 1] - ks[k] > 24 and abs(float(keys[ks[k]][1]) - float(keys[ks[k + 1]][1])) < 1e-6), None)
        rest = ks[gap] if gap is not None else ks[-1]
        facts[name] = {
            "in_frames": rest - ks[0],
            "out_frames": ks[-1] - ks[gap + 1] if gap is not None else 0,
            "pieces": [f"{p['from']:g} to {p['to']:g} {p['ease']}" for p in ps],
            "overshoot_percent": ease.overshoot(keys) if gap is None else max((p.get("overshoot_percent", 0) for p in ps), default=0),
            "last_key_flat": flat,
        }
        starts[name.split(".")[0]] = min(ks[0], starts.get(name.split(".")[0], ks[0]))
        way = rest - ks[0]
        if way and way < 4:
            finding("medium", f"{name}: the move takes only {way:g} frames", "Most titles need 8 to 16 frames; whips 4.")
        if way > 40 and "Size" not in name and gap is None and len(ks) == 2:
            finding("low", f"{name}: the move takes {way:g} frames", "Slow moves feel heavy; try 12 to 20.")
        if all(p["ease"] == "linear" for p in ps) and not name.endswith(("Angle", "WriteLength")) and len(ps) == 1:
            finding("medium", f"{name}: constant speed", "Use an ease such as cubic_out for things that come in.")
        leaves = ks[-1] >= place.length - 2  # it goes out at the end of the clip: a fast end is right there
        if not flat and not leaves and ps[-1]["ease"] not in ("overshoot", "hold", "step", "arc"):
            finding("low", f"{name}: it stops hard, the last key is not flat", "Use an ease that ends soft (ease_out, cubic_out, in_out).")
        if facts[name]["overshoot_percent"] > 25:
            finding("medium", f"{name}: goes {facts[name]['overshoot_percent']} % too far", "5 to 15 % is usual; more looks like a cartoon.")
        if ".Center" in name and len(ks) > 2 and any(p["ease"] not in ("linear", "hold") for p in ps[1:-1]):
            finding(
                "low",
                f"{name}: it slows down at waypoints in the middle",
                "Keep the pieces between waypoints linear and ease only the first and the last.",
            )
        fast = max((abs(ease.evaluate(keys, f + 1) - ease.evaluate(keys, f)) for f in range(int(ks[0]), int(ks[-1]))), default=0.0)
        if ".Center" in name and fast > 0.08 and not blur.get(name.split(".")[0]):
            finding(
                "low",
                f"{name}: moves {fast:.0%} of the picture in one frame without motion blur",
                "Set MotionBlur = 1 on the tool, or add a directional blur.",
            )
    if words:
        still = [
            f
            for f in range(place.length)
            if not any(min(k) < f < max(k) and abs(ease.evaluate(k, f) - ease.evaluate(k, f - 1)) > 1e-4 for k in lines_of(moving).values())
        ]
        seconds = len(still) / place.fps
        wanted = max(1.0, len(words.split()) * 0.35)
        facts["readable_seconds"] = round(seconds, 2)
        if seconds < wanted:
            finding(
                "medium", f"The words rest for {seconds:.1f} s, reading takes about {wanted:.1f} s", "Make the title longer or the moves shorter."
            )
    order = sorted(starts.values())
    facts["stagger_frames"] = [b - a for a, b in zip(order, order[1:], strict=False)]
    if len(order) >= 3 and max(order) == min(order) and len({n.split("_")[0] for n in starts}) >= 3:
        finding("low", "Everything starts at the same frame", "Let the parts start 2 to 5 frames after each other.")
    outside = [f for f, b in boxes_.items() if b is not None and clipped(b) is None]
    if outside:
        facts["outside_the_picture_at"] = outside
    return facts, found


@tool("vision", timeout=60)
def audit_motion(c: Ctx, target: Annotated[str, Field(description="Composition (fc:...) or clip (ti:...) handle")]) -> dict[str, Any]:
    """Judge an animation by numbers, without a picture: how long it comes in and goes out, the ease of every piece, overshoot in percent, soft or hard
    stop, reading time, stagger, motion blur, with findings and how to fix them. The limits are defaults to tune, not standards."""
    place = Place(c, target)
    need(place.comp is not None, "NOT_FOUND", "This clip has no Fusion composition.", "Look at it with preview_animation.")
    tools = tools_of(place.comp)
    words = " ".join(str(read_input(t, "StyledText") or "") for t in tools.values() if reg_id(t) == "TextPlus").strip()
    blur = {n: float(read_input(t, "MotionBlur") or 0) for n, t in tools.items() if reg_id(t) in ("Transform", "Merge", "TextPlus")}
    spots = sorted({0, place.length // 2, place.length - 1})
    facts, found = audit(place, boxes(c, place.comp, spots), words, blur)
    if not c.rt.config.fusion_boxes or watchdogs.live_title_box_blocked(c.rt.conn.version):
        facts["box"] = NO_BOX
    moving = animated(place.comp)
    if shapes_of(moving):
        facts["shapes_animated"] = shapes_of(moving)  # keyed shapes (paths, polylines): they move; judge them in preview_animation
    if not lines_of(moving) and not shapes_of(moving):
        found.append({"severity": "high", "problem": "Nothing is animated in this composition", "fix": "Use animate or set_keys."})
    return {
        "target": target,
        "frames": place.length,
        "frames_per_second": place.fps,
        "measured": facts,
        "findings": found,
        "passed": not [f for f in found if f["severity"] != "low"],
    }


# ------------------------------------------------------------------------------------ cuts and sound
def cuts_of(c: Ctx, tl: Any) -> list[dict[str, Any]]:
    """Cuts of the lowest video track with clips: where one clip follows another."""
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    out = []
    items = sorted(c.api(tl, "Timeline.GetItemListInTrack", "video", 1) or [], key=lambda i: i.GetStart())
    for a, b in zip(items, items[1:], strict=False):
        out.append({"frame": int(b.GetStart()) - start, "from": a.GetName(), "to": b.GetName(), "gap": int(b.GetStart() - a.GetEnd())})
    return out


def edges_of(c: Ctx, tl: Any) -> list[dict[str, Any]]:
    """Without a cut between two clips: the start of the first clip and the end of the last one (sound that starts hard, no fade)."""
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    items = sorted(c.api(tl, "Timeline.GetItemListInTrack", "video", 1) or [], key=lambda i: i.GetStart())
    if not items:
        return []
    a, b = items[0], items[-1]
    return [
        {"frame": int(a.GetStart()) - start, "from": "(start)", "to": a.GetName(), "gap": int(a.GetStart()) - start, "side": "start"},
        {"frame": int(b.GetEnd()) - start, "from": b.GetName(), "to": "(end)", "gap": 0, "side": "end"},
    ]


def source_sound(c: Ctx, tl: Any, first: int, count: int, fps: float, hz: int = 8000) -> tuple[list[float] | None, list[str]]:
    """The sound of the files under a part of the timeline, added up. Without faders, effects and fades of the mix."""
    start, total, mix, used = int(c.api(tl, "Timeline.GetStartFrame")), int(count / fps * hz), None, []
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "audio") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "audio", n) or []:
            a, b = int(it.GetStart()) - start, int(it.GetEnd()) - start
            if a >= first + count or b <= first:
                continue
            mp = c.api(it, "TimelineItem.GetMediaPoolItem")
            path = str((mp.GetClipProperty("File Path") if mp else "") or "")
            if not path or not Path(path).is_file():
                continue
            inside = max(first, a)
            src = (float(c.api(it, "TimelineItem.GetSourceStartFrame") or 0) + (inside - a)) / fps
            span = (min(first + count, b) - inside) / fps
            raw = subprocess.run(
                [mediacheck.program("ffmpeg"), "-v", "error", "-ss", f"{src:.4f}", "-t", f"{span:.4f}", "-i", path, "-vn", "-ac", "1", "-ar", str(hz), "-f", "s16le", "-"],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=30, creationflags=mediacheck.FLAGS, check=False,
            ).stdout  # fmt: skip
            pcm = array.array("h", raw[: len(raw) // 2 * 2])
            mix = mix or [0.0] * total
            off = int((inside - first) / fps * hz)
            for k, v in enumerate(pcm[: max(0, total - off)]):
                mix[off + k] += v / 32768
            used.append(Path(path).name)
    return mix, used


def decibel(samples: list[float]) -> float:
    if not samples:
        return -99.0
    rms = math.sqrt(sum(v * v for v in samples) / len(samples))
    return round(20 * math.log10(rms), 1) if rms > 1e-5 else -99.0


@tool("vision", timeout=60)
def cut_review(
    c: Ctx,
    cut: Annotated[int, Field(ge=1, description="Which cut, from 1. One picture per call")] = 1,
    frames_each_side: Annotated[int, Field(ge=1, le=6)] = 3,
    audio: bool = True,
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """Look at a cut: the frames before and after it in one row, with the sound below. Flags black, frozen and flash frames, gaps, loudness jumps and
    hard sound cuts. Go through all cuts with cut=1, 2, 3 until there are no more. With one clip only, cut 1 is its start and cut 2 its end.
    Changes nothing."""
    tl = c.timeline(timeline or None)
    cuts = cuts_of(c, tl) or edges_of(c, tl)  # one clip only: look at where it starts and ends
    need(cuts, "NOT_FOUND", "There is no clip on V1 of this timeline.", "Put a clip on V1 first, or name another timeline.")
    need(cut <= len(cuts), "NOT_FOUND", f"There are {len(cuts)} cuts.")
    k = cuts[cut - 1]
    fps, drop = rate(c, tl)
    first = int(c.api(tl, "Timeline.GetStartFrame"))
    whole = int(c.api(tl, "Timeline.GetEndFrame")) - first
    at = [f for f in range(k["frame"] - frames_each_side, k["frame"] + frames_each_side) if 0 <= f < whole]
    edge = edge_for(c, max_edge)
    shots = [shot(c, tl, f, max(320, edge // len(at) + 60)) for f in at]
    out_side = [s for s, f in zip(shots, at, strict=True) if f < k["frame"]]
    in_side = [s for s, f in zip(shots, at, strict=True) if f >= k["frame"]]
    found = [f"{x} before the cut" for x in pictures.flags(out_side)] + [f"{x} after the cut" for x in pictures.flags(in_side)]
    if k["gap"] > 0:
        found.append(f"gap of {k['gap']} frames")
    cells = [(img, f"{'A' if f < k['frame'] else 'B'} {timecode_of(first + f, fps, drop)[-5:]}") for img, f in zip(shots, at, strict=True)]
    parts = [pictures.grid(cells, edge, len(cells), f"cut {cut} of {len(cuts)}: {k['from']} | {k['to']}")]
    sound: dict[str, Any] = {}
    if audio:
        wide = round(fps)
        a = max(0, k["frame"] - wide)
        count = min(whole, k["frame"] + wide) - a
        try:
            mix, used = source_sound(c, tl, a, count, fps)
        except (ResolveError, OSError, subprocess.SubprocessError) as exc:
            mix, used = None, []
            sound["why_not"] = str(exc)[:120]
        if mix:
            spot = int((k["frame"] - a) / count * len(mix))
            half = int(0.5 * 8000)
            left, right = decibel(mix[max(0, spot - half) : spot]), decibel(mix[spot : spot + half])
            edge_now = max((abs(v) for v in mix[max(0, spot - 40) : spot + 40]), default=0.0)
            sound = {"before_db": left, "after_db": right, "files": sorted(set(used)), "note": "sound of the files, before the mixer"}
            if left > -60 and right > -60 and abs(left - right) > 6:
                found.append(f"loudness jumps by {abs(left - right):.0f} dB")
            if edge_now > 0.05 and abs(left - right) > 3:
                found.append("hard sound cut: no fade at the cut")
            parts.append(pictures.waveform(mix, edge, max(90, edge // 14), {spot / len(mix): "cut"}, f"{left} dB before, {right} dB after"))
        elif "why_not" not in sound:
            sound["why_not"] = "no sound files at this place"
    return evidence(
        c,
        tl,
        "cut",
        timecode_of(first + k["frame"], fps, drop),
        pictures.stack(parts),
        edge,
        True,
        cut=cut,
        cuts=len(cuts),
        timecode=timecode_of(first + k["frame"], fps, drop),
        **k,
        flags=found,
        passed=not found,
        sound=sound,
        shown_frames=at,
        next_cut=cut + 1 if cut < len(cuts) else None,
    )


@tool("vision", timeout=60)
def audio_view(
    c: Ctx,
    target: Annotated[str, Field(description="'0-240' frames or a timecode range of the timeline, or a sound or video file with its full path")] = "",
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """See sound: waveform and spectrogram in one picture, with loudness numbers (integrated LUFS, range, true peak). For a file it is the real mix; for
    a part of the timeline it is the sound of the files before the mixer."""
    edge = edge_for(c, max_edge)
    ff = mediacheck.program("ffmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        if target and Path(target).is_file():
            wav, tl, name, note = Path(target), None, Path(target).name, "the file itself"
        else:
            place = Place(c, target, timeline)
            tl, name = place.tl, place.code(0)
            mix, used = source_sound(c, place.tl, place.first, place.length, place.fps, 16000)
            need(mix, "NOT_FOUND", "There is no sound file at this place.")
            raw = Path(tmp) / "x.raw"
            raw.write_bytes(array.array("h", [max(-32767, min(32767, int(v * 32767))) for v in mix or []]).tobytes())
            wav, note = Path(tmp) / "x.wav", f"sound of the files before the mixer: {', '.join(sorted(set(used)))}"
            mediacheck.run([ff, "-v", "error", "-y", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", str(raw), str(wav)], 30)
        w = min(edge, 1600)
        png = Path(tmp) / "o.png"
        res = mediacheck.run(
            [
                ff,
                "-v",
                "error",
                "-y",
                "-i",
                str(wav),
                "-filter_complex",
                f"[0:a]aformat=channel_layouts=mono,asplit[a][b];[a]showwavespic=s={w}x220:colors=0x5ac8ff[x];[b]showspectrumpic=s={w}x300:legend=0[y];[x][y]vstack",
                "-frames:v",
                "1",
                str(png),
            ],
            40,
        )
        need(png.is_file(), "CALL_FAILED", f"ffmpeg made no picture: {res.stderr.strip()[-160:]}")
        loud = mediacheck.run([ff, "-hide_banner", "-nostats", "-i", str(wav), "-af", "ebur128=peak=true", "-f", "null", "-"], 60).stderr

        def number(label: str) -> float | None:
            hits = re.findall(label + r":?\s+(-?[\d.]+|-inf)", loud[loud.rfind("Summary:") :])
            return float(hits[-1]) if hits and hits[-1] != "-inf" else None

        with Image.open(png) as img:
            pic = img.convert("RGB").copy()
    numbers = {
        "integrated_lufs": number("I"),
        "range_lu": number("LRA"),
        "true_peak_dbtp": number("Peak"),
        "seconds": round(mediacheck.length(wav), 2) if wav.is_file() else None,
    }
    return evidence(c, tl, "audio", str(name), pic, edge, False, loudness=numbers, note=note)


# ------------------------------------------------------------------------------------ color, safe areas, comparing
@tool("vision", timeout=60)
def scopes(
    c: Ctx,
    at: Annotated[str, Field(description="Frame or timecode of the timeline")] = "0",
    kinds: Annotated[list[Literal["waveform", "vectorscope", "histogram", "parade"]], Field(min_length=1)] = ["waveform", "vectorscope", "histogram"],  # noqa: B006
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """Scopes of a frame: waveform, vectorscope, histogram, RGB parade beside the picture, to judge exposure and color. Measured on the exported frame
    (grade and Fusion included), with mean color and brightness in numbers. Changes nothing."""
    tl = c.timeline(timeline or None)
    frame = moment(c, tl, at)
    path = write_frame(c, tl, "Timeline", frame, 960)
    edge = edge_for(c, max_edge)
    ff = mediacheck.program("ffmpeg")
    filters = {
        "waveform": "format=yuv444p,waveform=mode=column:intensity=0.12:graticule=green:flags=numbers,scale=640:360",
        "vectorscope": "format=yuv444p,vectorscope=mode=color3:graticule=green,scale=360:360,pad=640:360:140:0",
        "histogram": "format=yuv444p,histogram=levels_mode=linear,scale=640:360",
        "parade": "format=gbrp,waveform=mode=column:display=parade:components=7:intensity=0.12,scale=640:360",
    }
    with Image.open(path) as img:
        pic = img.convert("RGB").copy()
    cells = [(pic.resize((640, 360)) if pic.width >= pic.height else pic, "picture")]
    with tempfile.TemporaryDirectory() as tmp:
        for k in kinds:
            png = Path(tmp) / f"{k}.png"
            res = mediacheck.run([ff, "-v", "error", "-y", "-i", str(path), "-vf", filters[k], "-frames:v", "1", str(png)], 30)
            need(png.is_file(), "CALL_FAILED", f"ffmpeg made no {k}: {res.stderr.strip()[-160:]}")
            with Image.open(png) as s:
                cells.append((s.convert("RGB").copy(), k))
    fps, drop = rate(c, tl)
    code = timecode_of(int(c.api(tl, "Timeline.GetStartFrame")) + frame, fps, drop)
    numbers = pictures.stats(pic)
    r, g, b = numbers["mean_rgb"]
    notes = []
    if numbers["luma_p1"] > 25:
        notes.append("no real black: the darkest parts are lifted")
    if numbers["luma_p99"] < 190:
        notes.append("no bright parts: the picture is dark or flat")
    if numbers["luma_p99"] >= 254:
        notes.append("the brightest parts may be clipped")
    if max(r, g, b) - min(r, g, b) > 25:
        notes.append(f"color cast towards {'red' if r == max(r, g, b) else 'green' if g == max(r, g, b) else 'blue'}")
    return evidence(c, tl, "scopes", code, pictures.grid(cells, edge, 2), edge, False, timecode=code, frame=frame, numbers=numbers, notes=notes)


@tool("vision", timeout=60)
def safe_zone(
    c: Ctx,
    target: Annotated[str, Field(description="Frame or timecode of the timeline, or a title (ti:..., fc:...)")],
    platform: Literal["tiktok", "reels", "shorts", "title_safe"],
    frame: Annotated[int, Field(ge=-1, description="Only for a title: frame from its start; -1 = its middle")] = -1,
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """Check the safe area of TikTok, Reels or Shorts: lines on the picture where buttons and texts of the app cover it, and whether a title is inside, with
    numbers. The areas are defaults with source and date; the apps change them."""
    zone = ZONES[platform]
    box, title = None, target.startswith(("ti:", "fc:"))
    if title:
        place = Place(c, target)
        f = frame if frame >= 0 else place.length // 2
        tl, at, code = place.tl, place.first + f, place.code(f)
        box = clipped(boxes(c, place.comp, [f])[f]) if place.comp is not None else None
    else:
        tl = c.timeline(timeline or None)
        at = moment(c, tl, target)
        fps, drop = rate(c, tl)
        code = timecode_of(int(c.api(tl, "Timeline.GetStartFrame")) + at, fps, drop)
    edge = edge_for(c, max_edge)
    pic = shot(c, tl, at, min(edge, 1280))
    shape_ok = abs(pic.width / pic.height - zone["size"][0] / zone["size"][1]) < 0.03
    img = pictures.zone(pic, tuple(zone["safe"]), {"title": box} if box else {}, f"{platform}: {zone['pixels']}", zone["covered"])
    ok = zone_check(box, zone)
    facts: dict[str, Any] = {
        "platform": platform,
        "timecode": code,
        "safe_area": zone["safe"],
        "covered": zone["covered"],
        "source": zone["source"],
        "date": zone["date"],
        "box": box,
        "inside": ok,
        "status": "unverifiable" if ok is None else "verified" if ok else "mismatch",
    }
    if title and (not c.rt.config.fusion_boxes or watchdogs.live_title_box_blocked(c.rt.conn.version)):
        facts["why_no_box"] = NO_BOX
    if not shape_ok:
        facts["note"] = f"The timeline is {pic.width}:{pic.height}, this area is for {zone['size'][0]}x{zone['size'][1]}."
    if ok is False and box:
        s = zone["safe"]
        facts["move_by"] = {
            "x": round(max(0, s[0] - box[0]) - max(0, box[2] - s[2]), 3),
            "y": round(max(0, s[1] - box[1]) - max(0, box[3] - s[3]), 3),
        }
    facts.pop("status")
    return evidence(c, tl, "safe", code, img, edge, True, **facts)


@tool("vision", timeout=60)
def compare(
    c: Ctx,
    reference: Annotated[str, Field(description="A picture file, an evidence id of an earlier picture, or the handle of another timeline (tl:...)")],
    at: Annotated[str, Field(description="Frame or timecode of the timeline to look at")] = "0",
    mode: Literal["side", "wipe", "diff"] = "side",
    max_edge: MaxEdge = 0,
    timeline: Timeline = "",
) -> Any:
    """Compare a frame with a reference: side by side, half and half, or the difference, with numbers (MAE, PSNR, SSIM, mean color, brightness). For
    before and after, matching a look, or checking that nothing else changed."""
    tl = c.timeline(timeline or None)
    frame = moment(c, tl, at)
    now = shot(c, tl, frame, 1280)
    if reference.startswith("tl:"):
        other = c.rt.handles.get(reference, c.project)
        ref, name = shot(c, other, frame, 1280), other.GetName()
    else:
        path = Path(reference)
        if not path.is_file():
            mark = reference.split("-", 1)[0]
            hits = sorted((c.rt.config.output_dir / "_mcp_vision").glob(f"*/*_{mark}.*")) if re.fullmatch(r"[0-9a-f]{8}", mark) else []
            need(hits, "NOT_FOUND", f"There is no picture '{reference}'.", "Give a file, an evidence id, or a timeline handle.")
            path = hits[0]
        need(path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"), "BAD_ARGUMENTS", "The reference must be a picture.")
        with Image.open(path) as img:
            ref, name = img.convert("RGB").copy(), path.name
    edge = edge_for(c, max_edge)
    numbers = {**pictures.compare(ref, now), "reference": pictures.stats(ref), "now": pictures.stats(now)}
    ref2 = ref.resize(now.size)
    if mode == "side":
        img = pictures.grid([(ref2, f"reference: {name[:40]}"), (now, "now")], edge, 2)
    elif mode == "wipe":
        img = now.copy()
        img.paste(ref2.crop((0, 0, now.width // 2, now.height)), (0, 0))
    else:
        img = pictures.differences([ref2, now], ["", "difference x4"], edge)
    fps, drop = rate(c, tl)
    code = timecode_of(int(c.api(tl, "Timeline.GetStartFrame")) + frame, fps, drop)
    m = numbers["mae"]
    return evidence(
        c,
        tl,
        "compare",
        code,
        img,
        edge,
        True,
        timecode=code,
        mode=mode,
        numbers=numbers,
        verdict="the same" if m < 0.3 else "almost the same" if m < 3 else "different" if m < 20 else "very different",
    )


# ------------------------------------------------------------------------------------ small render to look at
@tool("vision", write=True, timeout=120, session=True)
async def start_preview_render(
    a: AsyncCtx,
    first: Annotated[int, Field(ge=0, description="Frame from the start of the timeline")] = 0,
    last: Annotated[int, Field(ge=0, description="Last frame; 0 = the end")] = 0,
    width: Literal[540, 720] = 540,
    timeline: str = "",
) -> dict[str, Any]:
    """Start a small test render of a part of the timeline, to watch it with watch_render. Only for looking: it is written to the preview folder, never
    over another file, and it is not the final render."""

    def facts(c: Ctx) -> dict[str, Any]:
        tl = c.pinned or c._pin(timeline)
        st = c.api(tl, "Timeline.GetSettings") or {}
        w, h = float(st.get("timelineResolutionWidth") or 1920), float(st.get("timelineResolutionHeight") or 1080)
        start, end = int(c.api(tl, "Timeline.GetStartFrame")), int(c.api(tl, "Timeline.GetEndFrame"))
        size = (width, int(width * h / w) // 2 * 2) if w <= h else (int(width * w / h) // 2 * 2, width)
        return {
            "handle": f"tl:{uid(tl)}",
            "in": start + first,
            "out": min(end - 1, start + last) if last else end - 1,
            "size": size,
            "fps": rate(c, tl)[0],
            "start": start,
        }

    f = await a.run(facts, write=True)
    need(f["out"] > f["in"], "BAD_ARGUMENTS", "last must be after first.")
    folder = a.config.subdir("_mcp_vision") / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"RSMCP_preview_{time.strftime('%Y%m%d_%H%M%S')}"
    out = await render_steps(
        a,
        f["handle"],
        format="mp4",
        codec="H264",
        folder=str(folder),
        file_name=name,
        mark_in=f["in"],
        mark_out=f["out"],
        settings={"FormatWidth": f["size"][0], "FormatHeight": f["size"][1]},
        wait_seconds=1,
    )
    a.rt.jobs[f"preview {out.get('job_id')}"] = {
        "file": str(folder / str(out.get("file") or f"{name}.mp4")),
        "first": first,
        "fps": f["fps"],
        "start": f["start"],
        "folder": str(folder),
        "name": name,
    }
    return {
        "job_id": out.get("job_id"),
        "folder": str(folder),
        "name": name,
        "frames": f["out"] - f["in"] + 1,
        "size": list(f["size"]),
        "finished": out.get("finished"),
        "next": "watch_render with this job_id",
    }


def frame_at(path: Path, second: float, width: int) -> Image.Image | None:
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "f.png"
        mediacheck.run(
            [
                mediacheck.program("ffmpeg"),
                "-v",
                "error",
                "-y",
                "-ss",
                f"{second:.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                f"scale={width}:-2",
                str(png),
            ],
            20,
        )
        if not png.is_file():
            return None
        with Image.open(png) as img:
            return img.convert("RGB").copy()


@tool("vision", timeout=60)
async def watch_render(
    a: AsyncCtx,
    job_id: Annotated[str, Field(description="From start_preview_render or render_timeline")],
    sample: Annotated[Literal["even", "every_second"], Field(description="Which frames to show")] = "even",
    n: Annotated[int, Field(ge=4, le=24)] = 16,
    wait_seconds: Wait = 20,
) -> Any:
    """Look at a small test render from start_preview_render: how far it is; when it is ready, one picture with frames of the file (with timecode) and measured numbers
    (length, loudness, peak, silence, black parts)."""
    job = a.rt.jobs.get(f"preview {job_id}")

    def look(c: Ctx) -> tuple[bool, float | None, Any]:
        st = c.json(c.api(c.project, "Project.GetRenderJobStatus", job_id)) or {}
        busy = bool(c.api(c.project, "Project.IsRenderingInProgress"))
        percent = float(st.get("CompletionPercentage") or 0)
        return percent >= 100 or bool(st.get("Error")) or (not busy and percent > 0), percent, st

    finished, st = await a.wait(look, min(wait_seconds, 45), "Preview")
    if not finished:
        return {"job_id": job_id, "finished": False, "percent": st.get("CompletionPercentage"), "next": "Call watch_render again."}
    need(not st.get("Error"), "CALL_FAILED", f"The render failed: {st.get('Error')}")

    def file_of(c: Ctx) -> str:
        row = next((j for j in c.api(c.project, "Project.GetRenderJobList") or [] if j.get("JobId") == job_id), None)
        return str(Path(str(row.get("TargetDir", "")), str(row.get("OutputFilename", "")))) if row else ""

    name = await a.run(file_of) or (job or {}).get("file", "")
    path = Path(name)
    if not path.is_file() and job:
        path = next(iter(sorted(Path(job["folder"]).glob(job["name"] + "*"))), path)
    need(path.is_file(), "NOT_FOUND", "The rendered file was not found.", "Is the job still in the render queue?")

    def collect() -> tuple[Image.Image, dict[str, Any]]:
        seconds = mediacheck.length(path)
        count = min(n, max(1, int(seconds) + 1)) if sample == "every_second" else n
        times = (
            [min(seconds - 0.05, k * 1.0) for k in range(count)]
            if sample == "every_second"
            else [max(0.0, (seconds - 0.08) * k / max(1, count - 1)) for k in range(count)]
        )
        fps = float((job or {}).get("fps") or 24)
        offset = int((job or {}).get("start") or 0) + int((job or {}).get("first") or 0)
        cells = []
        for t in times:
            img = frame_at(path, t, 480)
            if img is not None:
                cells.append((img, timecode_of(offset + round(t * fps), fps)))
        need(cells, "CALL_FAILED", "ffmpeg read no frames of the file.")
        changes = [frames.difference(x[0], y[0]) for x, y in zip(cells, cells[1:], strict=False)]
        return pictures.grid(cells, 1600), {
            "seconds": round(seconds, 2),
            "shown": [x for _, x in cells],
            "change_between": changes,
            "frozen": bool(changes) and max(x or 0 for x in changes) < 0.05,
        }

    img, facts = await anyio.to_thread.run_sync(collect)
    measured = await anyio.to_thread.run_sync(lambda: mediacheck.measure(path))
    return await a.run(
        lambda c: evidence(
            c, None, "render", str(job_id), img, edge_for(c, 0), True, finished=True, render_file=str(path), **facts, measured=measured
        )
    )


# ------------------------------------------------------------------------------------ a second opinion (off unless the user wants it)
GEMINI = ("generativelanguage.googleapis.com",)


@tool("vision", timeout=120, gate="enable_network")
async def gemini_watch(
    a: AsyncCtx,
    file: Annotated[str, Field(description="A small video file, best from start_preview_render (at most 15 MB)")],
    prompt: Annotated[
        str, Field(max_length=2000, description="What to watch for")
    ] = "Watch this edit. Note pacing problems, cuts that jump, unreadable text and bad timing, each with its timestamp.",
    fps: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Second opinion on pacing: sends a small video to Google Gemini and returns its notes with timestamps. OFF unless the user set a Gemini key AND
    RESOLVE_STUDIO_MCP_GEMINI_OK=1, because the footage leaves this computer."""
    import base64
    import os
    from urllib import request

    from ..config import PREFIX
    from ..mediatools import check_host

    key, ok = os.environ.get(f"{PREFIX}GEMINI_KEY", ""), os.environ.get(f"{PREFIX}GEMINI_OK", "") == "1"
    need(
        key and ok,
        "FEATURE_DISABLED",
        "Sending footage to Google is off.",
        f"Only if the user wants it: set {PREFIX}GEMINI_KEY and {PREFIX}GEMINI_OK=1, then restart the server.",
    )
    path = Path(file)
    need(path.is_file() and path.suffix.lower() in (".mp4", ".mov", ".webm"), "NOT_FOUND", f"There is no video file {file}.")
    need(
        path.stat().st_size <= 15 * 1024 * 1024,
        "BAD_ARGUMENTS",
        "The file is larger than 15 MB.",
        "Make a smaller one with start_preview_render width=540.",
    )
    model = os.environ.get(f"{PREFIX}GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    check_host(url, GEMINI)
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": "video/mp4" if path.suffix.lower() == ".mp4" else "video/quicktime",
                            "data": base64.b64encode(path.read_bytes()).decode(),
                        },
                        "video_metadata": {"fps": fps},
                    },
                    {"text": prompt},
                ]
            }
        ],
    }
    req = request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")

    def send() -> dict[str, Any]:
        try:
            with request.urlopen(req, timeout=100) as r:
                return dict(json.loads(r.read()))
        except OSError as exc:
            raise ResolveError(
                "CALL_FAILED", f"Gemini answered: {getattr(exc, 'code', None) or exc}", "Check the key and the internet connection."
            ) from None

    a.rt.safety.audit(event="footage_sent", to="Google Gemini", file=str(path), bytes=path.stat().st_size, model=model)
    data = await anyio.to_thread.run_sync(send)
    text = "".join(p.get("text", "") for c in data.get("candidates", []) for p in c.get("content", {}).get("parts", []))
    return {
        "model": model,
        "notes": text,
        "sent": str(path),
        "note": "An opinion of another AI, not a measurement. Check each note with preview_animation or cut_review.",
    }
