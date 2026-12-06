"""Checks of a rendered film against its plan and brief. Reads files only; nothing here needs Resolve.

Every check gives {id, pass, severity, timecode, evidence, fix_hint}. pass None = could not be checked, and why. The limits are defaults;
brief.checks changes them.
"""

from __future__ import annotations

import array
import difflib
import json
import math
import re
import statistics
import subprocess
from pathlib import Path
from typing import Any

from . import brief as briefs
from . import editplan
from .errors import ResolveError
from .mediacheck import FLAGS, measure, program, run

LIMITS: dict[str, Any] = {
    "silence_db": -50.0,
    "silence_seconds": 0.7,
    "black_seconds": 0.1,
    "freeze_noise": 0.001,
    "freeze_seconds": 0.5,
    "scene_score": 10.0,
    "section_db": 6.0,
    "flash_badness": 10.0,
    "legal_percent": 1.0,
    "pop_factor": 6.0,
    "word_drift_frames": 2.0,
    "cut_frames": 1.0,
}
RATE = 16000
Row = dict[str, Any]


def row(check: str, ok: bool | None, severity: str = "high", second: float | None = None, evidence: Any = "", fix: str = "") -> Row:
    return {
        "id": check,
        "pass": ok,
        "severity": severity,
        "timecode": None if second is None else clock(second),
        "evidence": evidence,
        "fix_hint": fix,
    }


def clock(seconds: float) -> str:
    ms = round(max(0.0, seconds) * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def second_of(text: str | None) -> float:
    if not text:
        return 0.0
    h, m, s = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def limits(brief: dict[str, Any]) -> dict[str, Any]:
    return {**LIMITS, **brief.get("checks", {})}


# ------------------------------------------------------------------------------------ reading the file
def probe(path: Path) -> dict[str, Any]:
    res = run([program("ffprobe"), "-v", "error", "-count_packets", "-show_streams", "-show_format", "-of", "json", str(path)], 300)
    data = json.loads(res.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if video is None:
        raise ResolveError("BAD_ARGUMENTS", f"{path} has no picture ffmpeg can read.")
    a, b = (video.get("avg_frame_rate") or "0/1").split("/")
    return {
        "seconds": float(data.get("format", {}).get("duration") or 0),
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": float(a) / (float(b) or 1),
        "frames": int(video.get("nb_read_packets") or 0),
        "codec": video.get("codec_name"),
        "pix_fmt": video.get("pix_fmt"),
        "audio_rate": int(audio["sample_rate"]) if audio else None,
        "audio_channels": int(audio["channels"]) if audio else None,
    }


def picture_facts(path: Path, lim: dict[str, Any], legal: bool) -> dict[str, Any]:
    """Black, frozen and flashing parts, scene changes, color range: one pass over the picture."""
    parts = [
        *(["signalstats=stat=brng"] if legal else []),  # first: photosensitivity works in RGB and would clip the colors
        f"blackdetect=d={lim['black_seconds']}:pix_th=0.10",
        "blackframe=amount=98:threshold=32",
        f"freezedetect=n={lim['freeze_noise']}:d={lim['freeze_seconds']}",
        f"scdet=t={lim['scene_score']}",
        "photosensitivity=bypass=1",
        "metadata=print:file=-",
    ]
    res = run(
        [program("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0", "-vf", ",".join(parts), "-an", "-f", "null", "-"], 3600
    )
    out: dict[str, Any] = {"black": [], "black_frames": [], "freeze": [], "scenes": [], "jumps": [], "flash": [], "brng": []}
    out["black"] = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", res.stderr)]
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", res.stderr)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", res.stderr)]
    out["freeze"] = list(zip(starts, [*ends, *[math.inf] * (len(starts) - len(ends))]))
    now = 0.0
    for line in res.stdout.splitlines():
        if line.startswith("frame:"):
            m = re.search(r"pts_time:([\d.]+)", line)
            now = float(m[1]) if m else now
        elif line.startswith("lavfi.scd.time="):
            out["scenes"].append(float(line.split("=")[1]))
        elif line.startswith("lavfi.scd.mafd="):
            out["jumps"].append((now, float(line.split("=")[1])))
        elif line.startswith("lavfi.blackframe.pblack="):
            out["black_frames"].append(now)
        elif line.startswith("lavfi.photosensitivity.fixed-badness="):
            value = float(line.split("=")[1])
            if value >= lim["flash_badness"]:
                out["flash"].append((now, value))
        elif line.startswith("lavfi.signalstats.BRNG="):
            out["brng"].append((now, float(line.split("=")[1]) * 100))
    return out


def sound(path: Path) -> array.array[int]:
    """The sound as one row of numbers (16 kHz, one channel)."""
    cmd = [program("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:a:0?", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=1800, check=False, creationflags=FLAGS).stdout
    out = array.array("h")
    out.frombytes(raw[: len(raw) // 2 * 2])
    return out


def level(pcm: array.array[int], a: float, b: float, step: int = 4) -> float:
    """RMS in dB, without the silent parts."""
    powers = []
    for start in range(int(a * RATE), int(b * RATE), RATE // 10):
        part = pcm[start : start + RATE // 10 : step]
        if part:
            p = sum(x * x for x in part) / len(part)
            if p > 107:  # about -50 dB
                powers.append(p)
    return 10 * math.log10(statistics.fmean(powers) / 32768**2) if powers else -120.0


# ------------------------------------------------------------------------------------ the checks
def check_format(info: dict[str, Any], want: dict[str, Any], proxy: bool) -> list[Row]:
    out = []

    def same(name: str, found: Any, wanted: Any) -> None:
        if wanted is not None:
            ok = abs(found - wanted) < 0.02 if isinstance(wanted, float) and found is not None else found == wanted
            out.append(row(f"format {name}", ok, "high", None, f"{found}, wanted {wanted}", "Correct the render settings and render again."))

    same("fps", round(info["fps"], 3), float(want["fps"]))
    if proxy:
        return out
    same("width", info["width"], want["width"])
    same("height", info["height"], want["height"])
    same("codec", info["codec"], want.get("video_codec"))
    same("pix_fmt", info["pix_fmt"], want.get("pix_fmt"))
    same("audio rate", info["audio_rate"], want.get("audio_rate"))
    same("audio channels", info["audio_channels"], want.get("audio_channels"))
    return out


def check_length(info: dict[str, Any], plan: dict[str, Any], brief: dict[str, Any]) -> list[Row]:
    fps = float(plan["target"]["fps"])
    want = editplan.total_length(plan)
    frames = info["frames"] or round(info["seconds"] * info["fps"])
    seconds = frames / info["fps"] if info["fps"] else info["seconds"]
    return [
        row("length of the plan", abs(frames / info["fps"] * fps - want) <= 1.01 if info["fps"] else False, "high", None, f"{frames} frames, the plan has {want}", "Compare the timeline with the plan."),
        row("length of the brief", abs(seconds - brief["target_seconds"]) <= brief["tolerance_seconds"] + 1 / fps, "high", None, f"{seconds:.2f} s, wanted {brief['target_seconds']} s +-{brief['tolerance_seconds']}", "Add or remove clips in the plan."),
    ]  # fmt: skip


def check_loudness(m: dict[str, Any], brief: dict[str, Any], silent: bool) -> list[Row]:
    if silent:
        return [row("sound", True, "low", None, "a silent film was asked for")]
    if not m["has_audio"] or m["lufs"] is None:
        return [row("sound", False, "high", None, "the film has no sound", "Check the sound tracks, or set silent=true in the deliverable.")]
    want = brief["loudness"]
    return [
        row("loudness", abs(m["lufs"] - want["lufs"]) <= want["tolerance"], "high", None, f"{m['lufs']} LUFS, wanted {want['lufs']} +-{want['tolerance']}", "audio.target_lufs in the plan, or audio_premix."),
        row("true peak", m["true_peak"] is not None and m["true_peak"] <= want["true_peak"] + 0.05, "high", None, f"{m['true_peak']} dBTP, at most {want['true_peak']}", "Lower the level, or add a limiter."),
    ]  # fmt: skip


def check_sections(pcm: array.array[int], plan: dict[str, Any], lim: dict[str, Any], words: list[dict[str, Any]] | None) -> list[Row]:
    fps = float(plan["target"]["fps"])
    rows = [s for s in briefs.spans(plan, "audio") if s["end"] - s["start"] >= 1.5 * fps]
    if words is not None:
        rows = [s for s in rows if any(w["clip"] == s["id"] for w in words)]
    levels = [(s, level(pcm, s["start"] / fps, s["end"] / fps)) for s in rows]
    levels = [(s, v) for s, v in levels if v > -60]
    if len(levels) < 2:
        return [row("section balance", True, "medium", None, "fewer than two parts to compare")]
    middle = statistics.median(v for _, v in levels)
    bad = [(s, v) for s, v in levels if abs(v - middle) > lim["section_db"]]
    if not bad:
        return [row("section balance", True, "medium", None, f"{len(levels)} parts within {lim['section_db']} dB")]
    return [
        row(
            "section balance",
            False,
            "medium",
            s["start"] / fps,
            f"clip {s['id']} is {v - middle:+.1f} dB from the middle of the film",
            "Level this clip.",
        )
        for s, v in bad[:8]
    ]


def inside(a: float, b: float, parts: list[tuple[float, float]], slack: float) -> bool:
    return any(x - slack <= a and b <= y + slack for x, y in parts)


def check_silence(m: dict[str, Any], plan: dict[str, Any]) -> list[Row]:
    fps = float(plan["target"]["fps"])
    planned = [(a / fps, b / fps) for a, b in briefs.holes(briefs.spans(plan, "audio"), editplan.total_length(plan))]
    bad = [s for s in m["silence"] if not inside(s["from"], s["to"], planned, 0.3)]
    if not bad:
        return [row("dead air", True, "high", None, "no silence that was not planned")]
    return [
        row("dead air", False, "high", s["from"], f"silent for {s['to'] - s['from']:.2f} s", "Cut the pause, or put sound under it.")
        for s in bad[:10]
    ]


def planned_dark(plan: dict[str, Any]) -> list[tuple[float, float]]:
    fps, out = float(plan["target"]["fps"]), []
    for s in briefs.spans(plan):
        if s["fades"].get("in"):
            out.append((s["start"] / fps, (s["start"] + s["fades"]["in"]) / fps))
        if s["fades"].get("out"):
            out.append(((s["end"] - s["fades"]["out"]) / fps, s["end"] / fps))
    return out


def check_black(facts: dict[str, Any], plan: dict[str, Any]) -> list[Row]:
    dark, fps = planned_dark(plan), float(plan["target"]["fps"])
    bad = [(a, b) for a, b in facts["black"] if not inside(a, b, dark, 0.1)]
    single = [t for t in facts["black_frames"] if not inside(t, t, dark, 0.1) and not any(a - 0.01 <= t <= b + 0.01 for a, b in facts["black"])]
    if not bad and not single:
        return [row("black", True, "high", None, "no black that was not planned")]
    return [
        *(row("black", False, "high", a, f"black for {b - a:.2f} s", "Close the hole, or check the clip there.") for a, b in bad[:10]),
        *(row("black", False, "high", t, "one black frame", "Trim the neighbours by a frame.") for t in single[: max(0, 10 - len(bad))] if fps),
    ]


def check_freeze(facts: dict[str, Any], plan: dict[str, Any], info: dict[str, Any]) -> list[Row]:
    fps = float(plan["target"]["fps"])
    stills = [(s["start"] / fps, s["end"] / fps) for s in briefs.spans(plan) if s["still"]]
    titles = [(t["start"] / fps, (t["start"] + t["duration"]) / fps) for t in plan.get("titles", [])]
    bad = [(a, min(b, info["seconds"])) for a, b in facts["freeze"] if not inside(a, min(b, info["seconds"]), [*stills, *titles], 0.15)]
    if not bad:
        return [row("freeze", True, "high", None, "no frozen picture that was not planned")]
    return [
        row("freeze", False, "high", a, f"the picture stands still for {b - a:.2f} s", "Check the clip; it may be too short.") for a, b in bad[:10]
    ]


def check_cuts(facts: dict[str, Any], plan: dict[str, Any], lim: dict[str, Any], known: dict[str, list[float]] | None = None) -> list[Row]:
    fps, out = float(plan["target"]["fps"]), []
    planned = briefs.cuts(plan)
    rates = {s["id"]: float(s.get("fps") or fps) for s in plan["sources"]}
    own: list[float] = []  # scene changes that are in the footage itself
    for s in briefs.spans(plan):
        for t in (known or {}).get(s["source"], []):
            at = s["start"] / fps + (t - s["src_in"] / rates[s["source"]])
            if s["start"] / fps <= at <= s["end"] / fps:
                own.append(at * fps)
    soft = [(s["start"], s["end"]) for s in briefs.spans(plan) if s["transition"]]
    points = sorted({0, editplan.total_length(plan), *planned})
    for a, b in zip(points, points[1:]):
        if b - a < 3:
            out.append(row("flash frame", False, "high", a / fps, f"a shot of {b - a} frames", "Make the shot longer, or remove it."))
    found = [t * fps for t in facts["scenes"]]
    for f in found:
        near = min(planned, key=lambda p: abs(p - f), default=None)
        if near is None or abs(near - f) > 5:
            continue
        if abs(near - f) > lim["cut_frames"] + 0.01 and not any(abs(o - f) <= 1 for o in own) and not any(a - 30 <= near <= b + 30 for a, b in soft):
            out.append(
                row("cut position", False, "high", f / fps, f"the cut is {f - near:+.1f} frames from the plan", "Compare the timeline with the plan.")
            )
    jumps = facts["jumps"]
    for k in range(2, len(jumps) - 2):  # in and out again within one or two frames, with calm before and after
        for size in (1, 2):
            if k + size >= len(jumps) - 1:
                continue
            first, last = jumps[k][1], jumps[k + size][1]
            calm = max(jumps[k - 1][1], jumps[k - 2][1], jumps[k + size + 1][1])
            between = max((jumps[k + n][1] for n in range(1, size)), default=0.0)
            if min(first, last) >= 15 and calm < min(first, last) / 3 and between < min(first, last) / 3:
                out.append(
                    row(
                        "flash frame",
                        False,
                        "high",
                        jumps[k][0],
                        f"a picture of {size} frame{'s' if size > 1 else ''} between two others",
                        "Trim the neighbours.",
                    )
                )
    return out or [row("cuts", True, "high", None, f"{len(planned)} planned cuts, {len(found)} seen, none in a wrong place")]


def check_flashing(facts: dict[str, Any]) -> list[Row]:
    if not facts["flash"]:
        return [row("flashing", True, "high", None, "no dangerous flashing")]
    t, worst = max(facts["flash"], key=lambda x: x[1])
    return [
        row("flashing", False, "high", t, f"strong flashing (value {worst:.1f}); it can harm viewers with epilepsy", "Remove or soften the flashes.")
    ]


def check_legal(facts: dict[str, Any], lim: dict[str, Any]) -> list[Row]:
    bad = [(t, v) for t, v in facts["brng"] if v > lim["legal_percent"]]
    if not bad:
        return [row("legal range", True, "high", None, "colors are legal")]
    t, worst = max(bad, key=lambda x: x[1])
    return [
        row(
            "legal range",
            False,
            "high",
            t,
            f"{worst:.1f} % of the points are outside the legal range, in {len(bad)} frames",
            "Add the Gamut Limiter effect, or render with video levels.",
        )
    ]


def check_interlace(path: Path) -> list[Row]:
    res = run(
        [program("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-vf", "idet=intl_thres=1.3", "-frames:v", "400", "-an", "-f", "null", "-"],
        600,
    )
    rows = re.findall(r"Multi frame detection: TFF:\s*(\d+) BFF:\s*(\d+) Progressive:\s*(\d+)", res.stderr)
    tff, bff, progressive = (int(x) for x in rows[-1]) if rows else (0, 0, 0)
    ok = tff + bff <= max(3, progressive * 0.05)  # 1.3: fine moving patterns only look interlaced at ffmpeg's own limit of 1.04 (measured)
    return [
        row("interlace", ok, "high", None, f"{tff + bff} interlaced and {progressive} full frames", "Render progressive, or deinterlace the source.")
    ]


def check_pops(pcm: array.array[int], plan: dict[str, Any], lim: dict[str, Any]) -> list[Row]:
    """A click at a cut: the sound jumps much more there than anywhere near it, and no fade hides it."""
    fps, out = float(plan["target"]["fps"]), []
    rows = briefs.spans(plan, "audio")
    faded = {s["start"] for s in rows if s["fades"].get("in", 0) / fps >= 0.03} & {s["end"] for s in rows if s["fades"].get("out", 0) / fps >= 0.03}
    for f in sorted({s["start"] for s in rows} | {s["end"] for s in rows}):
        n = int(f / fps * RATE)
        if f in faded or n < RATE // 10 or n > len(pcm) - RATE // 10:
            continue

        def jump(a: int, b: int) -> int:
            part = pcm[a:b]
            return max((abs(y - x) for x, y in zip(part, part[1:])), default=0)

        here = jump(n - RATE // 100, n + RATE // 100)
        around = [jump(k, k + RATE // 50) for k in range(n - RATE // 10, n + RATE // 10, RATE // 50) if abs(k + RATE // 100 - n) > RATE // 50]
        usual = max(statistics.median(around) if around else 0, 200)
        if here > lim["pop_factor"] * usual and here > 2500:
            out.append(
                row(
                    "audio pop",
                    False,
                    "medium",
                    f / fps,
                    f"the sound jumps {here / usual:.0f} times more than around it",
                    "Add fades of a frame or two at this cut.",
                )
            )
    return out[:10] or [row("audio pops", True, "medium", None, "no click at a cut")]


def check_words(heard: dict[str, Any] | None, wanted: list[dict[str, Any]], plan: dict[str, Any], lim: dict[str, Any], why_not: str) -> list[Row]:
    if not wanted:
        return [row("words", True, "low", None, "no speech is planned")]
    if heard is None:
        return [row("words", None, "medium", None, why_not, "Run analyze action=transcribe on the sources, and install the analysis packages.")]
    got = briefs.words_of(heard)
    a = [" ".join(briefs.plain(w["word"])) for w in wanted]
    b = [" ".join(briefs.plain(w["word"])) for w in got]
    fps, out, drift = float(plan["target"]["fps"]), [], []
    for tag, i, j, k, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            drift += [got[k + x]["start"] - wanted[i + x]["start"] for x in range(j - i)]
        elif tag in ("delete", "replace"):
            lost = wanted[i:j]
            # one word heard differently is usually the speech recognition, not the cut
            similar = difflib.SequenceMatcher(None, "".join(a[i:j]), "".join(b[k:n])).ratio() >= 0.6
            if similar or not any(a[i:j]):
                continue
            severity = "high" if len(lost) >= 2 else "low"
            out.append(
                row("words", False, severity, lost[0]["start"], f"not heard: '{' '.join(w['word'] for w in lost)[:120]}'", "Check the cut there.")
            )
    for e in out[:10]:
        e["evidence"] = str(e["evidence"])
    if drift:
        middle = statistics.median(drift) * fps
        ok = abs(middle) <= lim["word_drift_frames"] + 1.5  # speech recognition itself is about a frame and a half off
        out.append(
            row(
                "speech in time",
                ok,
                "high",
                None,
                f"{middle:+.1f} frames from the plan (middle of {len(drift)} words)",
                "Sound and picture may be shifted.",
            )
        )
    return (
        out[:12]
        if any(r["pass"] is False for r in out)
        else [row("words", True, "high", None, f"{len(drift)} of {len(wanted)} planned words heard in time")]
    )


def check_cut_words(plan: dict[str, Any], transcripts: dict[str, dict[str, Any]]) -> list[Row]:
    bad = briefs.edges_in_words(plan, transcripts)
    fps = float(plan["target"]["fps"])
    starts = {c["id"]: c["record"] / fps for c in plan["clips"]}
    if not bad:
        return [row("cut inside a word", True, "high", None, "none")] if transcripts else []
    return [
        row(
            "cut inside a word",
            False,
            "high",
            starts[e["clip"]],
            f"clip {e['clip']}: the {e['edge']} cuts '{e['word']}'",
            "edit_job action=plan snap=true",
        )
        for e in bad[:10]
    ]


def check_overlays(boxes: list[dict[str, Any]] | None, plan: dict[str, Any], brief: dict[str, Any]) -> list[Row]:
    """boxes: where titles and overlays really are, measured with and without their tracks."""
    slots = [t for t in plan.get("titles", [])]
    if not slots and not boxes:
        return []
    if boxes is None:
        return [row("overlays", None, "medium", None, "not measured", "Run edit_qa with the timeline open in Resolve.")]
    fps, out = float(plan["target"]["fps"]), []
    zone = brief["captions"]["safe_zone"]
    left, top, right, bottom = briefs.SAFE[zone]
    for b in boxes:
        at = b["frame"] / fps
        if b.get("black"):
            out.append(
                row(
                    "overlay",
                    False,
                    "high",
                    at,
                    f"{b['name']}: the overlay turns the whole picture black",
                    "Its transparency is missing: ProRes 4444 with alpha.",
                )
            )
        elif b["box"] is None:
            out.append(row("overlay", False, "high", at, f"{b['name']}: nothing is seen at its {b['place']}", "Check the overlay file, or its text."))
        elif zone != "none" and b["box"][2] - b["box"][0] < 0.98:
            x0, y0, x1, y1 = b["box"]
            if x0 < left - 0.005 or y0 < top - 0.005 or x1 > right + 0.005 or y1 > bottom + 0.005:
                out.append(
                    row(
                        "safe zone",
                        False,
                        "high",
                        at,
                        f"{b['name']} is at {[round(v, 2) for v in b['box']]}, the safe part of {zone} is {[left, top, right, bottom]}",
                        "Move or shrink the text.",
                    )
                )
    return out or [
        row(
            "overlays",
            True,
            "high",
            None,
            f"{len(boxes)} pictures of overlays are fine" + (f", inside the safe zone of {zone}" if zone != "none" else ""),
        )
    ]


def all_checks(
    path: Path,
    plan: dict[str, Any],
    brief: dict[str, Any],
    deliverable: dict[str, Any] | None = None,
    proxy: bool = True,
    transcripts: dict[str, dict[str, Any]] | None = None,
    heard: dict[str, Any] | None = None,
    heard_why: str = "not transcribed",
    boxes: list[dict[str, Any]] | None = None,
    scenes: dict[str, list[float]] | None = None,
) -> list[Row]:
    brief, transcripts = briefs.full(brief), transcripts or {}
    lim = limits(brief)
    want = deliverable or brief["deliverables"][0]
    info = probe(path)
    silent = bool(want.get("silent"))
    m = measure(path, lim["silence_db"], lim["silence_seconds"], lim["black_seconds"])
    facts = picture_facts(path, lim, bool(want.get("broadcast")))
    pcm = sound(path) if m["has_audio"] else array.array("h")
    wanted = briefs.planned_words(plan, transcripts)
    out = [*check_format(info, want, proxy), *check_length(info, plan, brief), *check_loudness(m, brief, silent)]
    if pcm and not silent:
        out += check_sections(pcm, plan, lim, wanted if transcripts else None)
        out += check_silence(m, plan)
        out += check_pops(pcm, plan, lim)
    out += [*check_black(facts, plan), *check_freeze(facts, plan, info), *check_cuts(facts, plan, lim, scenes), *check_flashing(facts)]
    if want.get("broadcast"):
        out += check_legal(facts, lim)
    if not proxy:
        out += check_interlace(path)
    out += [*check_cut_words(plan, transcripts), *check_words(heard, wanted, plan, lim, heard_why), *check_overlays(boxes, plan, brief)]
    return out


# ------------------------------------------------------------------------------------ deciding
def problems(checks: list[Row], findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Failed checks and what a person or AI saw, worst first."""
    out = [
        {"from": "check", "what": r["id"], "severity": r["severity"], "timecode": r["timecode"], "detail": r["evidence"], "fix_hint": r["fix_hint"]}
        for r in checks
        if r["pass"] is False
    ]
    out += [
        {
            "from": "eyes",
            "what": f.get("problem", ""),
            "severity": f.get("severity", "medium"),
            "timecode": f.get("timecode"),
            "detail": f.get("detail", ""),
            "fix_hint": f.get("fix", ""),
        }
        for f in findings
        if not f.get("resolved")
    ]
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda p: (order.get(p["severity"], 1), second_of(p["timecode"])))


def decide(history: list[dict[str, Any]], limits_: dict[str, Any], minutes: float, renders: int) -> dict[str, Any]:
    """PASS, REVISE or STOP. history: one entry per pass {problems, checks}, oldest first."""
    if not history:
        return {"verdict": "NOT_CHECKED", "why": "There was no check yet."}
    now = history[-1]
    high = [p for p in now["problems"] if p["severity"] == "high"]
    failed = [r for r in now["checks"] if r["pass"] is False and r["severity"] == "high"]
    if not high and not failed:
        if not now.get("eyes"):
            return {
                "verdict": "LOOK",
                "why": "The measured checks are fine. Now the pictures must be looked at: edit_job action=look, then action=findings.",
            }
        return {"verdict": "PASS", "why": "All hard checks pass and nothing of high severity is open."}
    passes = len(history) - 1
    if passes >= limits_["revise_passes"]:
        return {"verdict": "STOP", "why": f"{passes} revise passes are done."}
    if minutes >= limits_["minutes"]:
        return {"verdict": "STOP", "why": f"The time of the brief ({limits_['minutes']} minutes) is used up."}
    if renders >= limits_["renders"]:
        return {"verdict": "STOP", "why": f"The {limits_['renders']} renders of the brief are used up."}
    if len(history) > 1:
        before = history[-2]
        if len(now["problems"]) >= len(before["problems"]):
            return {"verdict": "STOP", "why": f"The last pass did not help: {len(before['problems'])} problems before, {len(now['problems'])} now."}
        was_ok = {r["id"] for r in before["checks"]} - {r["id"] for r in before["checks"] if r["pass"] is False}
        worse = sorted(was_ok & {r["id"] for r in now["checks"] if r["pass"] is False})
        if worse:
            return {"verdict": "STOP", "why": f"These checks got worse: {', '.join(worse)}."}
    return {"verdict": "REVISE", "why": f"{len(high)} problems of high severity are open."}
