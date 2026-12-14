"""Graphics made outside Resolve, each in a slot with versions: <output>/generated/<slot>/v1.mov, v2.mov, ... and a manifest.

Runs as a program of its own: python -m resolve_studio_mcp.external spec.json out.mov  (engine pil)
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .errors import ResolveError, need

ENGINES = ("pil", "ffmpeg", "hyperframes", "blender", "manim")
PIL_KINDS = ("title", "counter", "progress_bar", "bars", "gradient", "border")
FFMPEG_SOURCES = {  # name -> source; only these, because other sources can read files
    "color": "color=c={color}:size={w}x{h}:rate={fps}:duration={d}",
    "test": "testsrc2=size={w}x{h}:rate={fps}:duration={d}",
    "gradient": "gradients=size={w}x{h}:rate={fps}:duration={d}:speed=0.02",
    "noise": "color=c=gray:size={w}x{h}:rate={fps}:duration={d},noise=alls=60:allf=t",
    "mandelbrot": "mandelbrot=size={w}x{h}:rate={fps},trim=duration={d}",
    "life": "life=size={w}x{h}:rate={fps}:mold=10:life_color=#{hex}:death_color=#202020,trim=duration={d}",
}
COLOR = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def clean(spec: dict[str, Any]) -> dict[str, Any]:
    out = {"width": 1920, "height": 1080, "fps": 24, "duration": 4, "color": "#FFFFFF", "accent": "#E0483E", **spec}
    need(16 <= int(out["width"]) <= 8192 and 16 <= int(out["height"]) <= 8192, "BAD_ARGUMENTS", "width and height must be 16 to 8192.")
    need(0 < float(out["fps"]) <= 120 and 0 < float(out["duration"]) <= 120, "BAD_ARGUMENTS", "duration must be 0 to 120 seconds and fps 0 to 120.")
    for k in ("color", "accent"):
        need(COLOR.match(str(out[k])), "BAD_ARGUMENTS", f"{k} must look like #FFAA00.")
    need(len(json.dumps(out)) < 20000, "BAD_ARGUMENTS", "The spec is too long.")
    return out


def frames_of(spec: dict[str, Any]) -> int:
    return max(1, round(float(spec["fps"]) * float(spec["duration"])))


def slot_folder(base: Path, slot: str) -> Path:
    need(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", slot), "BAD_ARGUMENTS", "slot may only have letters, numbers, - and _ (40 at most).")
    return base / slot


def versions(folder: Path) -> list[int]:
    found = [re.fullmatch(r"v(\d+)\.mov", f.name) for f in folder.glob("v*.mov")] if folder.is_dir() else []
    return sorted(int(m[1]) for m in found if m)


def write_manifest(folder: Path, version: int, engine: str, spec: dict[str, Any], facts: dict[str, Any]) -> Path:
    path = folder / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"slot": folder.name, "versions": []}
    data["versions"] = [v for v in data["versions"] if v["version"] != version]
    data["versions"].append(
        {"version": version, "file": f"v{version}.mov", "engine": engine, "spec": spec, "made": time.strftime("%Y-%m-%d %H:%M:%S"), **facts}
    )
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def blender() -> str | None:
    own = os.environ.get("RESOLVE_STUDIO_MCP_BLENDER") or shutil.which("blender")
    if own and Path(own).is_file():
        return own
    base = Path("C:/Program Files/Blender Foundation")
    found = sorted(base.glob("Blender */blender.exe")) if base.is_dir() else []
    return str(found[-1]) if found else None


def manim() -> str | None:
    return shutil.which("manim")


PRORES = [
    "-c:v",
    "prores_ks",
    "-profile:v",
    "4444",
    "-pix_fmt",
    "yuva444p10le",
    "-alpha_bits",
    "16",
    "-qscale:v",
    "9",
    "-vendor",
    "ap10",
]  # the one alpha law (alpha.py)


def command(engine: str, spec: dict[str, Any], work: Path, out: Path) -> list[str]:
    """The program that makes the file."""
    from .mediacheck import program

    if engine == "pil":
        need(spec.get("kind") in PIL_KINDS, "BAD_ARGUMENTS", f"kind must be one of: {', '.join(PIL_KINDS)}.")
        job = work / "spec.json"
        job.write_text(json.dumps(spec), encoding="utf-8")
        program("ffmpeg")
        return [sys.executable, "-m", "resolve_studio_mcp.external", str(job), str(out)]
    if engine == "ffmpeg":
        need(spec.get("source") in FFMPEG_SOURCES, "BAD_ARGUMENTS", f"source must be one of: {', '.join(FFMPEG_SOURCES)}.")
        values = {"w": int(spec["width"]), "h": int(spec["height"]), "fps": float(spec["fps"]), "d": float(spec["duration"]) + 1}
        source = FFMPEG_SOURCES[spec["source"]].format(**values, color=str(spec["color"])[:7], hex=str(spec["color"])[1:7])
        return [program("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", source, "-frames:v", str(frames_of(spec)), *PRORES, str(out)]
    if engine == "blender":
        exe = need(
            blender(),
            "DEPENDENCY_MISSING",
            "Blender is not installed.",
            "Install it: winget install BlenderFoundation.Blender, or set RESOLVE_STUDIO_MCP_BLENDER to blender.exe.",
        )
        scene = Path(str(spec.get("blend", "")))
        need(scene.is_file() and scene.suffix == ".blend", "NOT_FOUND", "spec.blend must be a .blend file.")
        # scripts inside the file are not run; only these fixed settings, made of checked numbers
        fps = float(spec["fps"])
        whole = round(fps) if abs(fps - round(fps)) < 0.001 else math.ceil(fps)
        setup = (
            "import bpy; r = bpy.context.scene.render; "
            f"r.resolution_x = {int(spec['width'])}; r.resolution_y = {int(spec['height'])}; r.resolution_percentage = 100; "
            f"r.fps = {whole}; r.fps_base = {whole / fps:.9f}; r.film_transparent = {bool(spec.get('transparent', True))}; "
            "r.use_sequencer = False; r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGBA'"
        )
        pictures = work / "frame_####"
        return [
            str(exe),
            "-b",
            str(scene),
            "--disable-autoexec",
            "--python-expr",
            setup,
            "-o",
            str(pictures),
            "-s",
            "1",
            "-e",
            str(frames_of(spec)),
            "-a",
        ]
    if engine == "manim":
        exe = need(manim(), "DEPENDENCY_MISSING", "Manim is not installed.", "Install it: uv tool install manim.")
        script, scene_name = Path(str(spec.get("script", ""))), str(spec.get("scene", ""))
        need(script.is_file() and script.suffix == ".py" and re.fullmatch(r"\w+", scene_name), "NOT_FOUND", "spec needs script (.py) and scene.")
        size = f"{int(spec['width'])},{int(spec['height'])}"
        return [
            str(exe),
            "render",
            "-t",
            "--format",
            "mov",
            "--fps",
            f"{float(spec['fps']):g}",
            "-r",
            size,
            "--media_dir",
            str(work),
            "-o",
            out.name,
            str(script),
            scene_name,
        ]
    raise ResolveError("BAD_ARGUMENTS", f"Unknown engine '{engine}'.", f"Use one of: {', '.join(ENGINES)}.")


def collect(engine: str, work: Path, out: Path, spec: dict[str, Any]) -> None:
    """Some programs leave pictures or their own folders: bring them to the one file."""
    from .mediacheck import program, run

    if engine == "blender":
        first = next(iter(sorted(work.glob("frame_*.png"))), None)
        need(first, "CALL_FAILED", "Blender made no pictures.", "Read the log file of the job.")
        digits = len(re.search(r"frame_(\d+)", first.name)[1])  # type: ignore[index]
        run(
            [
                program("ffmpeg"),
                "-y",
                "-v",
                "error",
                "-framerate",
                f"{float(spec['fps']):g}",
                "-i",
                str(work / f"frame_%0{digits}d.png"),
                *PRORES,
                str(out),
            ],
            1800,
        )
    elif engine == "manim" and not out.is_file():
        made = next(iter(sorted(work.rglob("*.mov"), key=lambda f: f.stat().st_mtime, reverse=True)), None)
        need(made, "CALL_FAILED", "Manim made no file.", "Read the log file of the job.")
        shutil.copy2(made, out)


def check(out: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Frames, size, transparency, and whether the first and last picture show anything."""
    from .mediacheck import program, run
    from .overlays import check_alpha

    res = run(
        [
            program("ffprobe"),
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_frames,width,height,r_frame_rate",
            "-of",
            "json",
            str(out),
        ],
        900,
    )
    s = (json.loads(res.stdout or "{}").get("streams") or [{}])[0]
    frames, want = int(s.get("nb_read_frames") or 0), frames_of(spec)
    empty = []
    for label, n in (("first", 0), ("last", max(0, frames - 1))):
        # the raw transparency of the picture, one byte per point; 0 everywhere = nothing to see
        cmd = [
            program("ffmpeg"),
            "-v",
            "error",
            "-i",
            str(out),
            "-vf",
            f"select=eq(n\\,{n}),alphaextract,format=gray",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-",
        ]
        raw = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=300, check=False).stdout
        if raw and max(raw) == 0:
            empty.append(label)
    size_ok = (int(s.get("width") or 0), int(s.get("height") or 0)) == (int(spec["width"]), int(spec["height"]))
    return {
        "frames_wanted": want,
        "frames_made": frames,
        "size_ok": size_ok,
        "empty_pictures": empty,
        **{k: v for k, v in check_alpha(out).items() if k in ("codec", "pixel_format", "transparent")},
        "verify": "verified" if frames == want and size_ok else "mismatch",
    }


# ------------------------------------------------------------------------------------ engine pil (own process)
def font(size: int) -> Any:
    from PIL import ImageFont

    for name in ("segoeuib.ttf", "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def rgba(text: str) -> tuple[int, ...]:
    return tuple(int(text[i : i + 2], 16) for i in range(1, len(text), 2)) + ((255,) if len(text) == 7 else ())


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def draw(spec: dict[str, Any], n: int, total: int) -> Any:
    """One picture."""
    from PIL import Image, ImageDraw

    w, h = int(spec["width"]), int(spec["height"])
    t, fps = n / max(1, total - 1), float(spec["fps"])
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color, accent = rgba(str(spec["color"])), rgba(str(spec["accent"]))
    kind = spec["kind"]
    fade = min(1.0, ease((n + 1) / (fps * 0.4)), ease((total - n) / (fps * 0.4)))
    solid = (*color[:3], int(color[3] * fade))
    if kind == "title":
        f, text = font(int(spec.get("size") or h * 0.1)), str(spec.get("text", "Title"))
        box = d.multiline_textbbox((0, 0), text, font=f, align="center")
        x, y = (w - box[2] + box[0]) / 2, (h - box[3] + box[1]) / 2 + (1 - fade) * h * 0.04
        d.multiline_text((x - box[0], y - box[1]), text, font=f, fill=solid, align="center")
        d.rectangle(
            (w / 2 - w * 0.12 * fade, y + box[3] - box[1] + h * 0.03, w / 2 + w * 0.12 * fade, y + box[3] - box[1] + h * 0.038),
            fill=(*accent[:3], int(255 * fade)),
        )
    elif kind == "counter":
        a, b = float(spec.get("from", 0)), float(spec.get("to", 100))
        f, text = font(int(h * 0.22)), f"{spec.get('before', '')}{a + (b - a) * ease(t):,.{int(spec.get('digits', 0))}f}{spec.get('after', '')}"
        box = d.textbbox((0, 0), text, font=f)
        d.text(((w - box[2]) / 2, (h - box[3]) / 2), text, font=f, fill=solid)
    elif kind == "progress_bar":
        d.rectangle((0, h * 0.97, w, h), fill=(*color[:3], 70))
        d.rectangle((0, h * 0.97, max(1, w * (n + 1) / total), h), fill=accent)
    elif kind == "bars":
        values = [float(v) for v in (spec.get("values") or [3, 5, 2, 8])][:24]
        labels, top, space = list(spec.get("labels") or []), max([*values, 1e-9]), w * 0.8 / len(values)
        for k, v in enumerate(values):
            grow = ease((t * 1.6 - k * 0.08) / 0.8) if n else 0.05
            x0, y1 = w * 0.1 + k * space + space * 0.12, h * 0.85
            d.rectangle((x0, y1 - max(2.0, h * 0.65 * v / top * grow), x0 + space * 0.76, y1), fill=accent)
            if k < len(labels):
                d.text((x0, y1 + h * 0.015), str(labels[k])[:20], font=font(int(h * 0.035)), fill=solid)
    elif kind == "gradient":
        strip = Image.new("RGBA", (1, 256))
        strip.putdata(
            [
                tuple(int(color[c] + (accent[c] - color[c]) * (0.5 + 0.5 * math.sin(y / 255 * math.pi + t * 2 * math.pi))) for c in range(4))
                for y in range(256)
            ]
        )
        img = strip.resize((w, h))
    else:  # border
        e = int(h * 0.03 * max(0.1, fade))
        for box4 in ((0, 0, w, e), (0, h - e, w, h), (0, 0, e, h), (w - e, 0, w, h)):
            d.rectangle(box4, fill=solid)
    return img


def main() -> int:
    spec, out = clean(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))), sys.argv[2]
    total = frames_of(spec)
    size = f"{int(spec['width'])}x{int(spec['height'])}"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", size, "-r", f"{float(spec['fps']):g}", "-i", "-", *PRORES, out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for n in range(total):
        proc.stdin.write(draw(spec, n, total).tobytes())
    proc.stdin.close()
    return proc.wait()


if __name__ == "__main__":
    raise SystemExit(main())
