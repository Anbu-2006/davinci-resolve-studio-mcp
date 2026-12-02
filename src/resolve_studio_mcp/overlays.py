"""Transparent motion graphics as HyperFrames compositions (HTML), rendered by the HyperFrames program (Apache-2.0)."""

from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path
from typing import Any

from .errors import ResolveError, need
from .mediacheck import program, run

GSAP = "https://cdn.jsdelivr.net/npm/gsap@3/dist/gsap.min.js"
FORMATS = {"mov": ".mov", "png-sequence": ""}
STYLES = {
    "lower_third": (
        '<div id="box" style="position:absolute;left:6%;bottom:10%;padding:1.2% 2.2%;background:{panel};border-left:0.5vw solid {accent}">'
        '<div style="font-size:4vw;font-weight:800;color:{color}">{text}</div><div style="font-size:2.2vw;color:{color};opacity:.8">{subtext}</div></div>',
        'tl.from("#box",{{x:-80,opacity:0,duration:.5,ease:"power3.out"}},0);tl.to("#box",{{x:-40,opacity:0,duration:.4,ease:"power2.in"}},{end});',
    ),
    "title": (
        '<div id="box" style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center">'
        '<div style="font-size:8vw;font-weight:900;color:{color}">{text}</div><div style="font-size:3vw;color:{accent}">{subtext}</div></div>',
        'tl.from("#box",{{scale:.9,opacity:0,duration:.6,ease:"power3.out"}},0);tl.to("#box",{{opacity:0,duration:.4}},{end});',
    ),
    "kinetic_words": (
        '<div style="position:absolute;left:8%;right:8%;bottom:30%;text-align:center;font-size:7vw;font-weight:900;color:{color};-webkit-text-stroke:.25vw #000">{words}</div>',
        "{word_moves}",
    ),
}


def page(spec: dict[str, Any]) -> str:
    """The composition as one HTML file."""
    w, h, seconds = int(spec["width"]), int(spec["height"]), float(spec["duration"])
    if spec.get("html"):
        text = str(spec["html"])
        need("data-composition-id" in text, "BAD_ARGUMENTS", "The html has no data-composition-id.", "Follow the HyperFrames rules, or use a style.")
        return text
    style = spec.get("style", "title")
    need(style in STYLES, "BAD_ARGUMENTS", f"Unknown style '{style}'.", f"Use one of {sorted(STYLES)}, or give html.")
    body, moves = STYLES[style]
    esc = lambda k, d="": html.escape(str(spec.get(k, d)))  # noqa: E731
    color = lambda k, d: need(
        re.fullmatch(r"#[0-9a-fA-F]{3,8}|rgba?\([\d., ]+\)|[a-zA-Z]+", str(spec.get(k, d))), "BAD_ARGUMENTS", f"{k} is not a color."
    ).group(0)  # noqa: E731
    parts = str(spec.get("text", "")).split()
    words = " ".join(f'<span class="w" id="w{n}" style="display:inline-block">{html.escape(x)}</span>' for n, x in enumerate(parts))
    each = max(0.08, (seconds - 0.5) / max(1, len(parts)))
    word_moves = "".join(f'tl.from("#w{n}",{{y:60,opacity:0,scale:.6,duration:.25,ease:"back.out(2)"}},{n * each:.3f});' for n in range(len(parts)))
    fill = {"text": esc("text"), "subtext": esc("subtext"), "color": color("color", "#ffffff"), "accent": color("accent", "#ffb400"), "panel": color("panel", "rgba(12,14,20,.85)"),
            "words": words}  # fmt: skip
    script = moves.format(end=max(0.0, round(seconds - 0.4, 3)), word_moves=word_moves)
    return (
        '<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:transparent;font-family:Inter,"Open Sans",Arial,sans-serif}</style>'
        f'<script src="{GSAP}"></script></head><body>'
        f'<div id="root" data-composition-id="root" data-start="0" data-duration="{seconds}" data-fps="{float(spec["fps"]):g}" data-width="{w}" data-height="{h}" '
        f'style="position:relative;width:{w}px;height:{h}px;overflow:hidden">'
        f'<div class="clip" data-start="0" data-duration="{seconds}" data-track-index="0" style="position:absolute;inset:0">{body.format(**fill)}</div></div>'
        f"<script>const tl=gsap.timeline({{paused:true}});{script}window.__timelines=window.__timelines||{{}};window.__timelines['root']=tl;</script></body></html>"
    )


def check_spec(spec: dict[str, Any], network: bool) -> dict[str, Any]:
    out = {"width": 1920, "height": 1080, "fps": 24, "duration": 4, **spec}
    need(0 < float(out["duration"]) <= 120 and 0 < float(out["fps"]) <= 120, "BAD_ARGUMENTS", "duration must be 0 to 120 seconds and fps 0 to 120.")
    need(16 <= int(out["width"]) <= 8192 and 16 <= int(out["height"]) <= 8192, "BAD_ARGUMENTS", "width and height must be 16 to 8192.")
    text = page(out)
    if not network and re.search(r"(?:https?:)?//[\w.-]+\.\w", text):
        raise ResolveError("FEATURE_DISABLED", "This overlay loads something from the internet (the ready-made styles load GSAP).",
                           "Set RESOLVE_STUDIO_MCP_ENABLE_NETWORK=1, or give html that loads nothing.")  # fmt: skip
    out["page"] = text
    return out


def command(config: Any, project: Path, out: Path, fmt: str, fps: float) -> list[str]:
    """The HyperFrames call. npx only downloads the program if the network is allowed."""
    args = ["render", str(project), "--format", fmt, "--fps", f"{fps:g}", "--output", str(out)]
    own = shutil.which("hyperframes")
    if own:
        return [own, *args]
    npx = shutil.which("npx")
    if npx and config.enable_network:
        return [npx, "--yes", "hyperframes@0.10.9", *args]
    raise ResolveError("DEPENDENCY_MISSING", "HyperFrames is not installed.", "Install Node.js 22.19 or newer, then run: npm install -g hyperframes.")


def check_alpha(path: Path) -> dict[str, Any]:
    """Is there really transparency? Looks at the pixel format with ffprobe."""
    one = path if path.is_file() else next(iter(sorted(path.glob("*.png"))), None)
    need(one, "CALL_FAILED", "HyperFrames made no picture.", "Read the log file of the job.")
    res = run(
        [
            program("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt,width,height",
            "-of",
            "json",
            str(one),
        ],
        60,
    )
    s = (json.loads(res.stdout or "{}").get("streams") or [{}])[0]
    fmt = str(s.get("pix_fmt", ""))
    return {
        "codec": s.get("codec_name"),
        "pixel_format": fmt,
        "width": s.get("width"),
        "height": s.get("height"),
        "transparent": fmt.startswith(("yuva", "rgba", "bgra", "argb", "gbrap", "ya")),
    }
