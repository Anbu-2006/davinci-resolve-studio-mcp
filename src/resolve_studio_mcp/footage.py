"""Understand footage (v0.5.0 Phase 5.1/5.3): read video as TEXT first, pictures as evidence.

A background job (`python -I -m resolve_studio_mcp.footage <args.json>`, run by the job worker). For every file: ffprobe facts
(fps, size, rotation, HDR), ONE ffmpeg pass for scene cuts, black and frozen parts, silence and loudness; a keyframe per shot with
exposure, sharpness and colour numbers; the words of an existing transcript (transcribe) in each shot. Then shot records
(schemas/shot_record.v1.json), scenes (similar neighbouring shots merged) and a clip summary, so the AI reads a few KB before it
drills down. Results are cached by file hash: a clip is analysed once. Model-based fields (captions, objects, OCR, beats) stay
null until their packages are installed through the package manager (dependency cards, R30); the report says which.

Never changes a source file (R14): it reads, and writes only into its own output folder.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageStat

from . import paths
from .errors import ResolveError

VIDEO = (".mp4", ".mov", ".mxf", ".mkv", ".avi", ".m4v", ".mts", ".webm")
AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac")
SCENE = 0.3  # ffmpeg scene score for a cut
RULE = 1  # goes up when the analysis changes, so old cached records are not used
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_SHOTS = 400
KEYFRAME_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}_s[0-9]{3}\.jpg")


def confined_file(path: Path, base: Path) -> Path:
    """Check a discovered path against the original, resolved directory, not any other root."""
    try:
        parts = path.relative_to(base).parts
        paths.check_parts("/".join(parts))
        real = path.resolve(strict=True)
        if parts and paths.inside(real, base) and real.is_file():
            candidate = base
            for part in parts:
                candidate /= part
                if paths.is_link(candidate):
                    break
            else:
                return real
    except (OSError, ValueError, RuntimeError):
        pass
    raise paths.refuse("A file is not a regular file inside its approved directory.")


def scan_files(base: Path, limit: int) -> list[Path]:
    """Do not descend into linked directories or count rejected entries toward the limit."""
    files = []
    for folder, dirs, names in os.walk(base):
        here = Path(folder)
        dirs[:] = sorted(d for d in dirs if not paths.is_link(here / d))
        for name in sorted(names):
            path = here / name
            if path.suffix.lower() not in VIDEO + AUDIO:
                continue
            try:
                files.append(confined_file(path, base))
            except ResolveError:
                continue
            if len(files) == limit:
                return files
    return files


def cached_keyframe(cache: Path, raw: Any) -> Path | None:
    """A report can refer only to generated JPEGs in the server-managed keyframe cache."""
    base = cache / "keyframes"
    try:
        paths.check_text(raw)
        path = Path(raw)
        if path.parent != base or not KEYFRAME_NAME.fullmatch(path.name) or paths.is_link(cache) or paths.is_link(base):
            return None
        real = confined_file(path, base)
        return real if real.stat().st_nlink == 1 else None
    except (ResolveError, OSError):
        return None


def run(args: list[str], timeout: float = 1800) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=FLAGS
    )


def timecode(seconds: float, fps: float) -> str:
    base = round(fps) or 25
    f = int(round(seconds * fps))
    return f"{f // (base * 3600):02d}:{f // (base * 60) % 60:02d}:{f // base % 60:02d}:{f % base:02d}"


# ------------------------------------------------------------------------------------------------ facts
def probe(ffprobe: str, path: Path) -> dict[str, Any]:
    res = run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 120)
    data = json.loads(res.stdout or "{}")
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    out: dict[str, Any] = {"duration": float((data.get("format") or {}).get("duration") or 0), "video": v is not None, "audio": a is not None}
    if v:
        num, _, den = str(v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1").partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        rot = 0
        for sd in v.get("side_data_list") or []:
            if "rotation" in sd:
                rot = int(sd["rotation"])
        rot = rot or int((v.get("tags") or {}).get("rotate") or 0)
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        shown = (h, w) if abs(rot) % 180 == 90 else (w, h)
        transfer = v.get("color_transfer") or ""
        out.update(fps=round(fps, 3), width=w, height=h, shown=list(shown), rotation=rot, codec=v.get("codec_name"),
                   pix_fmt=v.get("pix_fmt"), transfer=transfer, primaries=v.get("color_primaries") or "",
                   hdr=transfer in ("arib-std-b67", "smpte2084"), vertical=shown[1] > shown[0],
                   vfr=v.get("avg_frame_rate") != v.get("r_frame_rate"))  # fmt: skip
    if a:
        out.update(sample_rate=int(a.get("sample_rate") or 0), channels=int(a.get("channels") or 0), audio_codec=a.get("codec_name"))
    return out


def one_pass(ffmpeg: str, path: Path, facts: dict[str, Any]) -> dict[str, Any]:
    """Scene cuts, black, frozen, silence and loudness in one read of the file (the picture is made small first: fast)."""
    args = [ffmpeg, "-hide_banner", "-nostats", "-i", str(path)]
    if facts.get("video"):
        args += ["-map", "0:v:0", "-vf", f"scale=320:-2,blackdetect=d=0.4:pix_th=0.1,freezedetect=n=-60dB:d=1,select='gt(scene\\,{SCENE})',showinfo",
                 "-f", "null", "-"]  # fmt: skip
    if facts.get("audio"):
        args += ["-map", "0:a:0", "-af", "silencedetect=n=-45dB:d=0.6,ebur128=framelog=quiet", "-f", "null", "-"]
    text = run(args).stderr
    num = r"(-?[\d.]+)"
    cuts = [float(x) for x in re.findall(r"showinfo.*?pts_time:" + num, text)]
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:" + num + r" black_end:" + num, text)]
    fs = [float(x) for x in re.findall(r"freeze_start: " + num, text)]
    fe = [float(x) for x in re.findall(r"freeze_end: " + num, text)]
    frozen = [(s, fe[i] if i < len(fe) else facts["duration"]) for i, s in enumerate(fs)]
    ss = [float(x) for x in re.findall(r"silence_start: " + num, text)]
    se = [float(x) for x in re.findall(r"silence_end: " + num, text)]
    silence = [(s, se[i] if i < len(se) else facts["duration"]) for i, s in enumerate(ss)]
    lufs = re.findall(r"I:\s+" + num + r" LUFS", text)
    peak = re.findall(r"Peak:\s+" + num + r" dBFS", text)
    return {"cuts": sorted(c for c in cuts if c > 0.1), "black": black, "frozen": frozen, "silence": silence,
            "lufs": float(lufs[-1]) if lufs else None, "true_peak": float(peak[-1]) if peak else None}  # fmt: skip


def keyframe(ffmpeg: str, path: Path, t: float, out: Path) -> Path | None:
    res = run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{max(0.0, t):.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            "scale=480:-2",
            str(out),
        ],
        120,
    )
    return out if res.returncode == 0 and out.is_file() and out.stat().st_size else None


def picture_facts(img: Image.Image) -> dict[str, Any]:
    luma = img.convert("L")
    hist = luma.histogram()
    total, run_, pct = sum(hist) or 1, 0, {}
    for value, count in enumerate(hist):
        run_ += count
        for p in (5, 50, 95):
            if p not in pct and run_ >= total * p / 100:
                pct[p] = value
    edges = ImageStat.Stat(luma.filter(ImageFilter.FIND_EDGES)).var[0]
    sat = ImageStat.Stat(img.convert("HSV").split()[1]).mean[0]
    mean = [int(x) for x in ImageStat.Stat(img.convert("RGB")).mean]
    return {"luma_p5": pct.get(5, 0), "luma_p50": pct.get(50, 0), "luma_p95": pct.get(95, 0), "sharpness": round(edges, 1),
            "saturation": round(sat, 1), "colour": mean}  # fmt: skip


def overlap(a: float, b: float, parts: list[tuple[float, float]]) -> float:
    return sum(max(0.0, min(b, e) - max(a, s)) for s, e in parts)


def words_in(segments: list[dict[str, Any]], a: float, b: float) -> list[dict[str, Any]]:
    return [
        {"start": s["start"], "end": s["end"], "text": s["text"], "speaker": s.get("speaker")} for s in segments if s["end"] > a and s["start"] < b
    ]


def find_transcript(folder: Path | None, path: Path) -> list[dict[str, Any]]:
    """The newest transcript of this file that `transcribe` wrote (work:transcripts/<stem>_<language>.json)."""
    if not folder or not folder.is_dir():
        return []
    for f in sorted(folder.glob(f"{path.stem[:60]}_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("segments"), list):
            return data["segments"]
    return []


# ------------------------------------------------------------------------------------------------ one file
def analyse(path: Path, file_hash: str, ffmpeg: str, ffprobe: str, out: Path, transcripts: Path | None) -> dict[str, Any]:
    facts = probe(ffprobe, path)
    passed = one_pass(ffmpeg, path, facts) if facts["duration"] > 0 else {"cuts": [], "black": [], "frozen": [], "silence": []}
    dur, fps = facts["duration"], facts.get("fps") or 25.0
    edges = [0.0, *[c for c in passed["cuts"] if 0.2 < c < dur - 0.2][: MAX_SHOTS - 1], dur]
    segments = find_transcript(transcripts, path)
    clip_id = re.sub(r"[^A-Za-z0-9_-]", "_", path.stem)[:40]
    keys = out / "keyframes"
    keys.mkdir(parents=True, exist_ok=True)
    made = time.strftime("%Y-%m-%dT%H:%M:%S")
    shots = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        if b - a <= 0:
            continue
        rec: dict[str, Any] = {
            "clip_id": clip_id, "file_hash": file_hash, "shot_idx": i, "src_in": timecode(a, fps), "src_out": timecode(b, fps),
            "start_s": round(a, 3), "end_s": round(b, 3), "duration": round(b - a, 3), "keyframes": [], "caption_short": None,
            "caption_action": None, "transcript": words_in(segments, a, b), "entities": [], "ocr": [], "beats": [], "flags": [],
            "motion": {"change": 0.0, "shake": None, "camera_move": None},
            "audio": {"silent_share": round(overlap(a, b, passed["silence"]) / (b - a), 2) if facts.get("audio") else 1.0, "tags": []},
            "evidence": {"media_hash": file_hash, "timeline_version": None, "made": made, "tools": ["ffprobe", "ffmpeg"]},
        }  # fmt: skip
        if facts.get("video"):
            kf = keyframe(ffmpeg, path, (a + b) / 2, keys / f"{clip_id}_s{i:03d}.jpg")
            if kf:
                rec["keyframes"].append(str(kf))
                with Image.open(kf) as img:
                    rec["picture"] = picture_facts(img)
                p = rec["picture"]
                rec["flags"] += (["dark"] if p["luma_p50"] < 40 else []) + (["bright"] if p["luma_p5"] > 200 else [])
                rec["flags"] += ["blurry"] if p["sharpness"] < 60 and p["luma_p95"] - p["luma_p5"] > 30 else []
            if overlap(a, b, passed["black"]) > 0.5 * (b - a):
                rec["flags"].append("black")
            if overlap(a, b, passed["frozen"]) > 0.5 * (b - a):
                rec["flags"].append("frozen")
            rec["flags"] += (["rotated"] if facts.get("rotation") else []) + (["hdr"] if facts.get("hdr") else [])
        if facts.get("audio") and rec["audio"]["silent_share"] > 0.9:
            rec["flags"].append("silent")
        if b - a < 0.5:
            rec["flags"].append("short")
        shots.append(rec)
    for prev, nxt in zip(shots, shots[1:]):  # how much the picture changes at each cut (colour distance of the keyframes)
        if "picture" in prev and "picture" in nxt:
            nxt["motion"]["change"] = round(sum(abs(x - y) for x, y in zip(prev["picture"]["colour"], nxt["picture"]["colour"])) / 765, 3)
    return {"clip_id": clip_id, "file": str(path), "file_hash": file_hash, "rule": RULE, "facts": facts,
            "sound": {k: passed.get(k) for k in ("lufs", "true_peak")}, "black": passed["black"], "frozen": passed["frozen"],
            "silence": passed["silence"], "transcribed": bool(segments), "shots": shots, "scenes": scenes(shots)}  # fmt: skip


def scenes(shots: list[dict[str, Any]], limit: float = 0.12) -> list[dict[str, Any]]:
    """Neighbouring shots that look alike (keyframe colour) form one scene."""
    out: list[dict[str, Any]] = []
    for s in shots:
        if out and s["motion"]["change"] < limit and not ({"black"} & set(s["flags"])):
            out[-1]["shots"].append(s["shot_idx"])
            out[-1]["end_s"] = s["end_s"]
        else:
            out.append({"scene": len(out), "shots": [s["shot_idx"]], "start_s": s["start_s"], "end_s": s["end_s"]})
    return out


def sheet(records: list[dict[str, Any]], out: Path, cells: int = 12) -> Path | None:
    """One contact sheet per clip: up to 12 keyframes, 4 across, the source timecode burned into each cell."""
    shots = [s for s in records if s["keyframes"]]
    if not shots:
        return None
    step = max(1, len(shots) // cells)
    chosen = shots[::step][:cells]
    cw, ch, cols = 320, 180, 4
    rows = (len(chosen) + cols - 1) // cols
    img = Image.new("RGB", (cw * cols, ch * rows), (16, 16, 16))
    d = ImageDraw.Draw(img)
    for n, s in enumerate(chosen):
        with Image.open(s["keyframes"][0]) as k:
            k = k.convert("RGB")
            k.thumbnail((cw - 4, ch - 4))
            x, y = (n % cols) * cw + 2, (n // cols) * ch + 2
            img.paste(k, (x, y))
        d.rectangle((x, y, x + 150, y + 16), fill=(0, 0, 0))
        d.text((x + 3, y + 2), f"#{s['shot_idx']} {s['src_in']}", fill=(255, 255, 255))
    img.save(out, "JPEG", quality=82)
    return out


# ------------------------------------------------------------------------------------------------ the report (text first)
def summary_line(r: dict[str, Any]) -> str:
    f = r["facts"]
    flags: dict[str, int] = {}
    for s in r["shots"]:
        for x in s["flags"]:
            flags[x] = flags.get(x, 0) + 1
    size = f"{f['shown'][0]}x{f['shown'][1]}" if f.get("video") else "audio"
    bits = [f"{f['duration']:.1f}s", size, f"{f.get('fps', '')} fps" if f.get("video") else "",
            "HDR " + f.get("transfer", "") if f.get("hdr") else "", f"rotation {f['rotation']}" if f.get("rotation") else "",
            f"{len(r['shots'])} shots, {len(r['scenes'])} scenes",
            f"{r['sound']['lufs']} LUFS" if r["sound"].get("lufs") is not None else "",
            "transcript yes" if r["transcribed"] else "no transcript",
            ", ".join(f"{k} x{v}" for k, v in sorted(flags.items()) if k not in ("rotated", "hdr"))]  # fmt: skip
    return f"**{r['clip_id']}**: " + "; ".join(b for b in bits if b)


def report_md(results: list[dict[str, Any]], missing: list[str]) -> str:
    lines = ["# Footage report", "", f"{len(results)} file(s). Text first; keyframes and contact sheets are evidence.", ""]
    for r in results:
        lines += [summary_line(r), "", "| shot | in | out | s | flags | words |", "|---|---|---|---|---|---|"]
        for s in r["shots"][:60]:
            words = " ".join(t["text"] for t in s["transcript"])[:70]
            lines.append(f"| {s['shot_idx']} | {s['src_in']} | {s['src_out']} | {s['duration']:.1f} | {','.join(s['flags'])} | {words} |")
        if len(r["shots"]) > 60:
            lines.append(f"| ... | | | | {len(r['shots']) - 60} more shots in footage.json | |")
        lines.append("")
    if missing:
        lines += ["## Not looked at yet (needs a package: dependency card first)", *[f"- {m}" for m in missing], ""]
    return "\n".join(lines)


MISSING = [
    "keyframe captions, objects and on-screen text (Florence-2-large)",
    "what happens in each shot (a video language model, e.g. Qwen3-VL)",
    "music beats (beat_this)",
    "search by meaning: find_moments with pictures (SigLIP/CLIP embeddings)",
]


def understand(a: dict[str, Any]) -> dict[str, Any]:
    from .jobstore import media_hash

    out, cache = Path(a["out_dir"]), Path(a["cache_dir"])
    source_dir = Path(a["source_dir"])
    files = [confined_file(Path(f), source_dir) for f in a["files"]]
    if paths.is_link(cache) or paths.is_link(cache / "keyframes"):
        raise paths.refuse("The footage cache is a link or junction.")
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    progress = out / "progress.json"
    results, reused = [], 0
    for n, path in enumerate(files):
        progress.write_text(json.dumps({"done": n, "of": len(files), "now": path.name}), encoding="utf-8")
        path = confined_file(path, source_dir)
        h = media_hash(path)
        kept = cache / f"{h}.json"
        r = None
        if kept.is_file():
            try:
                r = json.loads(kept.read_text(encoding="utf-8"))
                if r.get("rule") != RULE or any(cached_keyframe(cache, k) is None for s in r["shots"] for k in s["keyframes"]):
                    r = None
            except (OSError, ValueError):
                r = None
        if r is None:
            r = analyse(path, h, a["ffmpeg"], a["ffprobe"], cache, Path(a["transcripts"]) if a.get("transcripts") else None)
            kept.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        else:
            reused += 1
        if a.get("style"):
            (out / f"{r['clip_id']}_style_profile.json").write_text(json.dumps(style_profile(r), indent=1), encoding="utf-8")
        pic = sheet(r["shots"], out / f"{r['clip_id']}_sheet.jpg")
        r["contact_sheet"] = str(pic) if pic else None
        results.append(r)
    data = {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "files": results, "from_cache": reused, "not_yet": MISSING,
            "schema": "shot_record.v1"}  # fmt: skip
    (out / "footage.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    md = report_md(results, MISSING)
    (out / "footage_report.md").write_text(md, encoding="utf-8")
    progress.write_text(json.dumps({"done": len(files), "of": len(files), "now": ""}), encoding="utf-8")
    return {
        "report": str(out / "footage_report.md"),
        "json": str(out / "footage.json"),
        "files": len(results),
        "from_cache": reused,
        "report_kb": round(len(md.encode()) / 1024, 1),
    }


def style_profile(r: dict[str, Any]) -> dict[str, Any]:
    """Style numbers of a reference video (5.6): the plan can copy them. Numbers only: the reference media is never stored."""
    import statistics

    dur = float(r["facts"]["duration"]) or 1.0
    shots = [s["duration"] for s in r["shots"]]
    cuts = [s["start_s"] for s in r["shots"][1:]]
    windows = [sum(1 for c in cuts if w <= c < w + 5) for w in range(0, int(dur) + 1, 5)]
    pics = [s["picture"] for s in r["shots"] if "picture" in s]
    speechless = sum(s["duration"] * s["audio"]["silent_share"] for s in r["shots"]) / dur
    return {
        "source_hash": r["file_hash"], "duration_s": round(dur, 2), "cut_count": len(cuts),
        "cuts_per_minute": round(len(cuts) / (dur / 60), 1), "shot_mean_s": round(statistics.mean(shots), 2) if shots else 0.0,
        "shot_median_s": round(statistics.median(shots), 2) if shots else 0.0,
        "cuts_per_5s": windows, "hook_cuts_per_5s": windows[0] if windows else 0,
        "body_cuts_per_5s": round(statistics.mean(windows[1:]), 2) if len(windows) > 1 else 0.0,
        "luma_median": round(statistics.median(p["luma_p50"] for p in pics), 1) if pics else None,
        "saturation_median": round(statistics.median(p["saturation"] for p in pics), 1) if pics else None,
        "loudness_lufs": r["sound"].get("lufs"), "silent_share": round(speechless, 2),
        "vertical": bool(r["facts"].get("vertical")), "size": r["facts"].get("shown"),
        "not_measured_yet": ["captions (words per page, position, highlight)", "titles and their timing", "transitions", "speed ramps",
                             "music vs speech", "sound effects"],  # these need the Phase 5 models (dependency cards)
    }  # fmt: skip


def validate(record: dict[str, Any]) -> list[str]:
    import jsonschema

    schema = json.loads(resources.files("resolve_studio_mcp").joinpath("schemas/shot_record.v1.json").read_text(encoding="utf-8"))
    return [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(record)]


def main(argv: list[str]) -> int:
    answer = understand(json.loads(Path(argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
