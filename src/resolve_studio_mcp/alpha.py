"""Transparent overlays made outside Resolve (pro upgrade M3): one codec law for every engine.

Every engine renders lossless RGBA PNG pictures; ffmpeg's prores_ks then makes ProRes 4444 with a real alpha channel:
    -c:v prores_ks -profile:v 4444 -pix_fmt yuva444p10le -alpha_bits 16 -qscale:v 9 -vendor ap10
Blocked: WebM VP9/VP8 alpha (Resolve shows it solid black), ProRes 422/HQ (no alpha), and ffmpeg's old 'prores' encoder (alpha bugs).
HyperFrames and Remotion need Node.js 22.19+ on Windows itself (never WSL2). Remotion and Manim run the project's own code, so they
also need RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1; Blender runs with --disable-autoexec and only fixed, checked settings.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import mediacheck
from .errors import ResolveError, need

PRORES_4444 = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16", "-qscale:v", "9", "-vendor", "ap10"]
ENGINES = ("hyperframes", "remotion", "manim", "blender")
NODE_MIN = (22, 19)


FORMAT_KEYS = re.compile(r"codec|format|container|output|out_?path|ext|pix|encoder|file", re.I)
NO_ALPHA_PROFILES = {"422", "hq", "lt", "proxy", "0", "1", "2", "3", "prores_422", "prores_hq"}


def blocked(values: Any) -> str | None:
    """Why the request names a forbidden format, or None. Looked at: format settings (codec, format, output ... keys), any profile
    setting, file names ending .webm, and command-line flags. Words in a title's text are not settings: 'Learn WebM' is fine."""
    found: list[str] = []

    def walk(v: Any, key: str = "") -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, str(k))
        elif isinstance(v, list):
            flat = [str(x) for x in v]
            for a, b in zip(flat, [*flat[1:], ""], strict=False):
                if a.lower() in ("--prores-profile", "-profile:v", "-profile") and b.lower() not in ("4444", "4444xq", "4"):
                    found.append(f"{a} {b}")
            for x in v:
                walk(x, key)
        else:
            s = str(v).strip().lower()
            if re.search(r"\.webm$", s):
                found.append(f"{v} (WebM)")
            if FORMAT_KEYS.search(key) and re.search(r"webm|vp8|vp9|libvpx", s):
                found.append(f"{key}={v}")
            if FORMAT_KEYS.search(key) and key.lower() in ("codec", "vcodec", "encoder") and s == "prores":
                found.append("the old 'prores' encoder (use prores_ks)")
            if "profile" in key.lower() and s in NO_ALPHA_PROFILES:
                found.append(f"{key}={v} (no alpha)")

    walk(values)
    return found[0] if found else None


def windows_native(path: Path) -> None:
    p = str(path).replace("\\", "/").lower()
    need(not (p.startswith("//wsl") or "wsl.localhost" in p or p.startswith("/mnt/")), "BAD_ARGUMENTS",
         "The project is inside WSL; renders run on Windows itself.", "Copy the project to a Windows folder.")  # fmt: skip


def node_version() -> tuple[int, ...] | None:
    node = shutil.which("node")
    if not node:
        return None
    out = mediacheck.run([node, "--version"], 20).stdout.strip().lstrip("v")
    return tuple(int(x) for x in re.findall(r"\d+", out)[:3]) or None


def need_node() -> None:
    v = node_version()
    need(v is not None, "DEPENDENCY_MISSING", "Node.js is not installed.", "Install Node.js 22.19 or newer for Windows (nodejs.org), not inside WSL.")
    need(v[:2] >= NODE_MIN, "DEPENDENCY_MISSING", f"Node.js {'.'.join(map(str, v))} is too old.", "Install Node.js 22.19 or newer for Windows.")  # type: ignore[index]


def command(engine: str, entry: Path, props: dict[str, Any], fps: float, width: int, height: int, frames: int, work: Path, config: Any) -> list[str]:
    """The program call that renders RGBA PNG pictures into work/frames."""
    out = work / "frames"
    out.mkdir(parents=True, exist_ok=True)
    windows_native(entry)
    if engine == "hyperframes":
        need_node()
        from .overlays import command as hyper

        project = entry if entry.is_dir() else entry.parent
        need((project / "index.html").is_file(), "NOT_FOUND", "A HyperFrames project needs an index.html.", "Point entry_path at the project folder.")
        return hyper(config, project, out, "png-sequence", fps)
    if engine == "remotion":
        need(
            config.enable_script,
            "FEATURE_DISABLED",
            "Remotion runs the project's own code.",
            "Set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server.",
        )
        need_node()
        npx = need(shutil.which("npx"), "DEPENDENCY_MISSING", "npx (Node.js) is not installed.", "Install Node.js 22.19 or newer for Windows.")
        need(entry.is_file() and entry.suffix in (".ts", ".tsx", ".js", ".jsx", ".mjs"), "NOT_FOUND", "entry_path must be the Remotion entry file.")
        comp = str(props.get("composition") or "Main")
        need(re.fullmatch(r"[\w-]+", comp), "BAD_ARGUMENTS", "props_json.composition is a composition id.")
        prop_file = work / "props.json"
        prop_file.write_text(
            json.dumps({k: v for k, v in props.items() if k != "composition"} | {"width": width, "height": height, "fps": fps}), encoding="utf-8"
        )
        return [npx, "--no-install", "remotion", "render", str(entry), comp, str(out), "--sequence", "--image-format=png",
                f"--frames=0-{frames - 1}", f"--props={prop_file}"]  # fmt: skip
    if engine == "manim":
        need(
            config.enable_script, "FEATURE_DISABLED", "Manim runs a Python script.", "Set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server."
        )
        exe = need(shutil.which("manim"), "DEPENDENCY_MISSING", "Manim is not installed.", "Install it: uv tool install manim.")
        scene = str(props.get("scene") or "")
        need(
            entry.is_file() and entry.suffix == ".py" and re.fullmatch(r"\w+", scene),
            "NOT_FOUND",
            "entry_path is the .py script and props_json.scene the scene.",
        )
        return [
            exe,
            "render",
            "-qh",
            "-t",
            "--format=png",
            "--fps",
            f"{fps:g}",
            "-r",
            f"{width},{height}",
            "--media_dir",
            str(work),
            str(entry),
            scene,
        ]
    if engine == "blender":
        from .external import command as ext

        spec = {"blend": str(entry), "width": width, "height": height, "fps": fps, "duration": frames / fps, "transparent": True}
        cmd = ext("blender", spec, out, work / "unused.mov")
        return cmd
    raise ResolveError("BAD_ARGUMENTS", f"Unknown engine '{engine}'.", f"Use one of: {', '.join(ENGINES)}.")


def pictures(work: Path) -> list[Path]:
    """The rendered PNG pictures, in order (wherever the engine put them under work)."""
    found = sorted(p for p in work.rglob("*.png") if p.is_file())
    return found


def frame_count(path: Path) -> int:
    res = mediacheck.run([mediacheck.program("ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0",
                          "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)], 120)  # fmt: skip
    digits = "".join(ch for ch in res.stdout if ch.isdigit())
    return int(digits) if digits else 0


def encode(frames: list[Path], fps: float, out: Path) -> Path:
    """RGBA PNG pictures -> ProRes 4444 with alpha, by the one codec law. The file must hold every picture: ffmpeg's exit code and the
    frame count are checked, and a short file is made once more (a one-frame file was seen once, live, and never again)."""
    need(frames, "CALL_FAILED", "The renderer made no pictures.", "Read the job's log.")
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.as_posix()}'\nduration {1 / fps:.9f}\n" for p in frames), encoding="utf-8")
    err = ""
    for _ in range(2):
        out.unlink(missing_ok=True)
        res = mediacheck.run([mediacheck.program("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-r", f"{fps:g}", "-i", str(listing),
                              "-r", f"{fps:g}", "-frames:v", str(len(frames)), *PRORES_4444, "-threads", "2", "-an", str(out)], 1800)  # fmt: skip
        err = res.stderr[-300:]
        if res.returncode == 0 and out.is_file() and frame_count(out) == len(frames):
            break
    else:
        listing.unlink(missing_ok=True)
        raise ResolveError("CALL_FAILED", f"ffmpeg did not make all {len(frames)} frames: {err}", "Try again; check the pictures.")
    listing.unlink(missing_ok=True)
    return out


def verify(out: Path) -> dict[str, Any]:
    """Proof of the law: codec prores, profile 4444, an alpha pixel format, and a first frame that really has transparent pixels."""
    probe = mediacheck.run([mediacheck.program("ffprobe"), "-v", "error", "-select_streams", "v:0", "-count_frames",
                            "-show_entries", "stream=codec_name,profile,pix_fmt,width,height,nb_read_frames,r_frame_rate", "-of", "json", str(out)], 120)  # fmt: skip
    s = (json.loads(probe.stdout or "{}").get("streams") or [{}])[0]
    alpha = subprocess.run([mediacheck.program("ffmpeg"), "-v", "error", "-i", str(out), "-frames:v", "1", "-vf", "alphaextract,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=mediacheck.FLAGS).stdout  # fmt: skip
    see_through = bool(alpha) and min(alpha) < 250
    law = s.get("codec_name") == "prores" and "4444" in str(s.get("profile", "")) and str(s.get("pix_fmt", "")).startswith("yuva444")
    return {
        "codec": s.get("codec_name"),
        "profile": s.get("profile"),
        "pixel_format": s.get("pix_fmt"),
        "size": [s.get("width"), s.get("height")],
        "frames": int(s.get("nb_read_frames") or 0),
        "frame_rate": s.get("r_frame_rate"),
        "transparent_pixels": see_through,
        "status": "verified" if law and see_through else "mismatch",
    }
