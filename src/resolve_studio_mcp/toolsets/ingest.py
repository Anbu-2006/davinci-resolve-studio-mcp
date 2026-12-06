"""analysis, ingest, overlay: work on media files outside Resolve. The network is only used with ENABLE_NETWORK=1."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib import parse

from pydantic import Field

from .. import external, mediacheck, mediatools, overlays, retime
from ..config import PREFIX
from ..errors import ResolveError, need
from ..media_worker import FILLERS
from ..registry import tool
from .common import AsyncCtx, Wait, missing

JobId = Annotated[str, Field(description="Go on waiting for a job from an earlier call")]


async def follow(a: AsyncCtx, job: mediatools.Job, wait_seconds: float, tool_name: str) -> dict[str, Any]:
    """Wait for a job, with progress. If it takes longer the job goes on and can be asked for later."""
    end = time.monotonic() + wait_seconds
    while not await asyncio.to_thread(job.done):
        now = time.monotonic()
        await a.progress(now - job.started, None, f"{job.kind}: {now - job.started:.0f} s")
        if now >= end:
            return {"finished": False, "job_id": job.id, "next": f"Still running: call {tool_name} again with this job_id."}
        await asyncio.sleep(min(0.5, max(0.02, end - now)))
    if job.error:
        raise job.error
    return {"finished": True, "job_id": job.id, **(job.answer or {})}


async def local_file(a: AsyncCtx, source: str) -> Path:
    """A path, or the file of a media pool clip."""
    missing(source=source)
    if source.startswith("mpi:"):
        source = str(await a.run(lambda c: c.api(c.clip(source), "MediaPoolItem.GetClipProperty", "File Path")) or "")
        need(source, "NOT_FOUND", "This clip has no file.", "Use a clip that comes from one file.")
    return mediatools.media_file(source)


def short(data: dict[str, Any], cursor: int, limit: int) -> dict[str, Any]:
    """The long list of a result, page by page."""
    for name in ("segments", "scenes", "beats", "samples", "silence", "fillers", "rows"):
        rows = data.get(name)
        if isinstance(rows, list) and (len(rows) > limit or cursor):
            page = {**data, name: rows[cursor : cursor + limit], "total": len(rows)}
            if name == "beats" and isinstance(data.get("strength"), list):
                page["strength"] = data["strength"][cursor : cursor + limit]
            if cursor + limit < len(rows):
                page["next_cursor"] = cursor + limit
            return page
    return data


def probe(path: Path) -> dict[str, Any]:
    res = mediacheck.run([mediacheck.program("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], 60)
    data = json.loads(res.stdout or "{}")
    need(data.get("streams"), "BAD_ARGUMENTS", "ffprobe cannot read this file.", "Check that it is a media file.")
    out: dict[str, Any] = {
        "file": str(path),
        "seconds": round(float(data["format"].get("duration") or 0), 3),
        "size": int(data["format"].get("size") or 0),
    }
    for s in data["streams"]:
        if s["codec_type"] == "video" and "video" not in out:
            real, avg = s.get("r_frame_rate", ""), s.get("avg_frame_rate", "")
            rotation = next((d["rotation"] for d in s.get("side_data_list", []) if "rotation" in d), 0)
            out["video"] = {
                **{k: s.get(k) for k in ("codec_name", "width", "height", "pix_fmt", "color_space", "color_transfer", "color_primaries")},
                "fps": ratio(avg) or ratio(real),
                "constant_frame_rate": abs(ratio(real) - ratio(avg)) < 0.02,
                "rotation": rotation,
            }
        elif s["codec_type"] == "audio":
            out.setdefault("audio", []).append({k: s.get(k) for k in ("codec_name", "channels", "sample_rate")})
    if "video" in out and not out["video"]["constant_frame_rate"]:
        out["warning"] = (
            "The frame rate changes (phone or screen recording): sound may drift in Resolve. Make a constant copy with analyze action=proxy full_size=true."
        )
    return out


def ratio(text: str) -> float:
    a, _, b = text.partition("/")
    try:
        return round(float(a) / float(b or 1), 3)
    except (ValueError, ZeroDivisionError):
        return 0.0


def quiet_parts(path: Path, noise_db: float = -40.0, shortest: float = 0.08) -> list[tuple[float, float]]:
    """Every silent stretch of a file, also very short ones. Empty if ffmpeg is not there or the file has no sound."""
    if not shutil.which("ffmpeg"):
        return []
    cmd = [
        mediacheck.program("ffmpeg"),
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-map",
        "0:a:0?",
        "-af",
        f"silencedetect=n={noise_db}dB:d={shortest}",
        "-f",
        "null",
        "-",
    ]
    text = mediacheck.run(cmd, 600).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[0-9.]+)", text)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[0-9.]+)", text)]
    return list(zip([max(0.0, s) for s in starts], [*ends, *[1e9] * (len(starts) - len(ends))]))


def sounds_between(a: float, b: float, quiet: list[tuple[float, float]], shortest: float = 0.06) -> list[tuple[float, float]]:
    """The stretches from a to b that are not silent."""
    out, at = [], a
    for s, e in sorted(quiet):
        if e <= at or s >= b:
            continue
        if s - at >= shortest:
            out.append((at, s))
        at = max(at, e)
    if b - at >= shortest:
        out.append((at, b))
    return out


def fillers_of(words: dict[str, Any], language: str, quiet: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Filler words with the times to cut. Speech to text is often wrong about the time of an 'um' (measured: 0.4 seconds late and without a
    length), so the sound between the word before and the word after decides. exact says whether that worked."""
    spoken = [w for s in words["segments"] for w in s["words"]]
    total = float(words.get("seconds") or (spoken[-1]["end"] if spoken else 0))
    found = []
    for n, w in enumerate(spoken):
        if re.sub(r"[^\w]", "", w["word"].lower()) not in FILLERS:
            continue
        a, b = (spoken[n - 1]["end"] if n else 0.0), (spoken[n + 1]["start"] if n + 1 < len(spoken) else total)
        middle = (w["start"] + w["end"]) / 2
        sounds = sounds_between(a, b, quiet or []) if b > a else []
        whole = sounds == [(a, b)]  # nothing silent in between: the sound does not show where the word is
        if sounds and not whole:
            start, end = min(sounds, key=lambda x: max(x[0] - middle, middle - x[1], 0.0))
            row = {"start": round(start, 3), "end": round(end, 3), "word": w["word"], "exact": True}
        elif w["end"] - w["start"] >= 0.08:
            row = {"start": w["start"], "end": w["end"], "word": w["word"], "exact": False}
        else:  # no length: at most 0.3 seconds to both sides, but never into the next words
            row = {"start": round(max(a, w["start"] - 0.3), 3), "end": round(min(b, w["end"] + 0.3), 3), "word": w["word"], "exact": False}
        if row["end"] - row["start"] >= 0.04:
            found.append(row)
    note = "Listen before you cut: a filler word can be wanted. Where exact is false the times are a guess."
    return {"fillers": found, "count": len(found), "seconds": total, "note": note}


@tool("analysis", write=True, tokenless=True)
async def analyze(
    a: AsyncCtx,
    action: Literal["probe", "transcribe", "silence", "fillers", "scenes", "beats", "loudness", "faces", "proxy"],
    source: Annotated[str, Field(description="Full path of a file, or a media pool clip (mpi:...)")] = "",
    language: Annotated[str, Field(description="transcribe, fillers: e.g. en; empty = find out")] = "",
    model: Annotated[Literal["tiny", "base", "small", "medium", "large-v3"], Field(description="transcribe: larger is slower and better")] = "small",
    threshold: Annotated[float | None, Field(description="silence: dB below which it is quiet (-45); scenes: 27")] = None,
    min_silence: Annotated[float, Field(ge=0.1, le=30)] = 0.6,
    per_second: Annotated[float, Field(ge=0.2, le=10, description="faces: pictures per second")] = 2,
    full_size: Annotated[bool, Field(description="proxy: keep the size, only make the frame rate constant")] = False,
    cursor: int = 0,
    limit: Annotated[int, Field(ge=10, le=1000)] = 150,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Look into a media file without Resolve: speech to text with word times, pauses, filler words, scene changes, music beats, loudness,
    faces, or make a proxy. All times are seconds. Results are kept; the original file is never changed. Use them as evidence in an
    edit_plan."""
    config = a.config
    if job_id:
        return short(await follow(a, a.rt.media.get(job_id), wait_seconds, "analyze"), cursor, limit)
    path = await local_file(a, source)
    if action == "probe":
        return await asyncio.to_thread(probe, path)
    options: dict[str, Any] = {
        "transcribe": {"language": language, "model": model},
        "fillers": {"language": language, "model": model},
        "silence": {"threshold": threshold if threshold is not None else -45.0, "min_silence": min_silence},
        "scenes": {"threshold": threshold if threshold is not None else 27.0},
        "faces": {"per_second": per_second},
        "proxy": {"full_size": full_size},
    }.get(action, {})
    # rule: goes up when the way of finding something changes, so that old saved answers are not used
    key = mediatools.key_of(path, action, {**options, "rule": 2} if action == "fillers" else options)
    old = mediatools.kept(config, key)
    if old is not None and (action != "proxy" or Path(old["proxy"]).is_file()):
        return short({"finished": True, "from_memory": True, **old, "file": mediatools.keep(config, key, old)}, cursor, limit)

    def done(data: dict[str, Any]) -> dict[str, Any]:
        data = {"action": action, "source": str(path), **data}
        return {**data, "file": mediatools.keep(config, key, data)}

    if action == "transcribe":
        args = {"path": str(path), "out_dir": str(config.data_subdir("analysis")), "allow_download": config.enable_network, **options}
        job = a.rt.media.worker("transcribe", args, done)
    elif action == "fillers":
        words_key = mediatools.key_of(path, "transcribe", options)
        words = mediatools.kept(config, words_key)
        need(words, "BAD_ARGUMENTS", "Fillers need the words of this file.", "Run analyze action=transcribe with the same language and model first.")
        return short({"finished": True, **done(fillers_of(words, language, await asyncio.to_thread(quiet_parts, path)))}, cursor, limit)
    elif action in ("scenes", "beats", "faces"):
        job = a.rt.media.worker(action, {"path": str(path), **options}, done)
    elif action == "proxy":
        job = proxy_job(a, path, full_size, key, done)
    else:
        job = level_job(a, action, path, options, done)
    return short(await follow(a, job, wait_seconds, "analyze"), cursor, limit)


def level_job(a: AsyncCtx, action: str, path: Path, options: dict[str, Any], done: Any) -> mediatools.Job:
    """silence and loudness: with the ffmpeg-skill script if it is installed, otherwise with ffmpeg's own filters."""
    script = mediatools.ffmpeg_skill(f"{action}.py")
    if script and action == "silence":
        cmd = [
            sys.executable,
            str(script),
            str(path),
            "--threshold",
            str(options["threshold"]),
            "--min-silence",
            str(options["min_silence"]),
            "--list",
            "--json",
        ]
        return a.rt.media.start("silence", cmd, lambda text: done({"made_by": "ffmpeg-skill", **mediatools.json_in(text)}))
    if script and action == "loudness":
        return a.rt.media.start(
            "loudness",
            [sys.executable, str(script), str(path), "--measure-only"],
            lambda text: done({"made_by": "ffmpeg-skill", **mediatools.json_in(text)}),
        )
    mediacheck.program("ffmpeg")
    cmd = [sys.executable, "-m", "resolve_studio_mcp.mediacheck", str(path), str(options.get("threshold", -45)), str(options.get("min_silence", 1.0))]
    wanted = ("seconds", "silence") if action == "silence" else ("seconds", "lufs", "true_peak", "loudness_range", "has_audio")
    return a.rt.media.start(
        action, cmd, lambda text: done({"made_by": "ffmpeg", **{k: v for k, v in mediatools.json_in(text).items() if k in wanted}})
    )


def proxy_job(a: AsyncCtx, path: Path, full_size: bool, key: str, done: Any) -> mediatools.Job:
    out = a.config.data_subdir("proxies") / f"{path.stem[:60]}_{key[:8]}.mp4"
    fps = ratio(
        mediacheck.run(
            [
                mediacheck.program("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=avg_frame_rate",
                "-of",
                "csv=p=0",
                str(path),
            ],
            60,
        )
        .stdout.strip()
        .rstrip(",")
    )
    need(fps, "BAD_ARGUMENTS", "This file has no picture.", "Use a video file.")
    size = [] if full_size else ["scale='min(960,iw)':-2"]
    vf = ",".join([*size, f"fps={fps}"])
    crf = "16" if full_size else "24"
    cmd = [
        mediacheck.program("ffmpeg"),
        "-y",
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        vf,
        "-fps_mode",
        "cfr",
        "-c:v",
        "libx264",
        "-crf",
        crf,
    ]
    cmd += ["-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", str(out)]

    def finish(_: str) -> dict[str, Any]:
        need(out.is_file() and out.stat().st_size, "CALL_FAILED", "ffmpeg made no file.", "Check the source file.")
        return done({"proxy": str(out), "fps": fps, "constant_frame_rate": True})

    return a.rt.media.start("proxy", cmd, finish)


# ------------------------------------------------------------------------------------ ingest
Right = Literal["own", "client", "licensed", "cc0", "cc-by", "cc-by-sa", "cc-by-nc", "public-domain", "permission"]


@tool("ingest", write=True, tokenless=True, gate="enable_network")
async def fetch_media(
    a: AsyncCtx,
    url: Annotated[str, Field(description="Address of one video")] = "",
    action: Literal["check", "download"] = "download",
    license: Annotated[
        Right, Field(description="Not needed for the user's own channel or a Creative Commons video: the check finds those")
    ] = "licensed",
    rights_confirmed: Annotated[bool, Field(description="True only if the user said that they have this licence or permission")] = False,
    proof_file: Annotated[
        str, Field(description="The licence, invoice or written permission (needed unless it is the user's own channel or CC BY)")
    ] = "",
    attribution: Annotated[str, Field(description="Credit text; made by itself for Creative Commons videos")] = "",
    commercial: Annotated[bool, Field(description="Is the film commercial (ads, sponsored, sold)?")] = False,
    codec: Literal["h264", "dnxhr"] = "h264",
    fps: Annotated[float | None, Field(description="Frame rate of the copy; empty = as the source")] = None,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Download one online video the user has the rights for (yt-dlp), make a copy with a constant frame rate, and write it into the
    licence ledger. First action='check': one picture of the thumbnail with title, channel and licence, nothing downloaded; show it to the
    user. Videos of the user's own channels (YOUTUBE_CHANNELS) count as own; YouTube Creative Commons videos get a credit by themselves;
    anything else needs license='licensed' or 'permission', the user's yes and a proof file. It does not remove copy protection."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "fetch_media")
    missing(url=url)
    address = mediatools.web_address(url)
    try:
        project = await a.run(lambda c: c.project_name())
    except ResolveError:
        project = "no_project"
    folder = a.config.subdir("media") / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    if action == "check":
        info_dir = a.config.data_subdir("cache") / "fetch_info"

        def checked(data: dict[str, Any]) -> dict[str, Any]:
            a.rt.stock[f"info:{address}"] = data
            facts = {k: data.get(k) for k in ("title", "channel", "channel_id", "license", "duration", "webpage_url", "thumbnail_file")}
            return {**facts, "rights": rights_of(a.config, data), "next": "Show this to the user, then action='download'."}

        out = await follow(a, a.rt.media.worker("info", {"url": address, "folder": str(info_dir)}, checked), wait_seconds, "fetch_media")
        thumb = out.get("thumbnail_file")
        if out.get("finished") and thumb and Path(thumb).is_file():
            from PIL import Image

            from .assets import picture

            with Image.open(thumb) as img:
                return picture(a.rt, img.convert("RGB"), "fetch_check", True, **out)
        return out
    info = need(
        a.rt.stock.get(f"info:{address}"),
        "BAD_ARGUMENTS",
        "This video was not checked yet.",
        "Call fetch_media action='check' first and show the result to the user.",
    )
    rights = rights_of(a.config, info)
    if rights["license"] in ("own", "cc-by"):
        license, attribution = rights["license"], attribution or rights.get("attribution", "")
    else:
        need(license in ("licensed", "permission", "client") and rights_confirmed, "LICENSE_BLOCKED", "This is not the user's own channel and not a Creative Commons video.",
             "Ask the user. Only with a licence or written permission: license='licensed' or 'permission', rights_confirmed=true and proof_file.")  # fmt: skip
        need(
            proof_file and Path(proof_file).expanduser().is_file(),
            "LICENSE_BLOCKED",
            "There is no proof file.",
            "Give proof_file: the licence, invoice or written permission.",
        )
    rule = mediatools.LICENSES[license]
    need(rule["commercial"] is not False or not commercial, "LICENSE_BLOCKED", f"{license} does not allow commercial use.", "Use other material.")
    need(not rule["credit"] or attribution, "LICENSE_BLOCKED", f"{license} needs a credit text.", "Give attribution.")
    safe = re.sub(r"[^\w-]+", "_", project)[:60]
    archive = a.config.data_subdir("media") / f"downloaded_{safe}.txt"  # yt-dlp --download-archive, one per project
    args = {
        "url": address,
        "folder": str(folder),
        "codec": codec,
        "fps": fps,
        "archive": str(archive),
        "ffmpeg": mediacheck.program("ffmpeg"),
        "ffprobe": mediacheck.program("ffprobe"),
    }

    def done(data: dict[str, Any]) -> dict[str, Any]:
        if data.get("archived"):
            row = mediatools.Licences(a.config).ledger.find(source_url=data.get("page") or address)
            return {"already_downloaded": True, "license": row, "file": (row or {}).get("file"), "next": "It was downloaded before for this project."}
        row = mediatools.Licences(a.config).add(
            Path(data["file"]), license, data.get("page") or address, data.get("author") or info.get("channel") or "", attribution, title=data.get("title"),
            provider=info.get("extractor") or "web", provider_asset_id=info.get("id"), author_url=info.get("channel_url"), proof_file=proof_file or None,
            original=data.get("original"), project=project, site_license=info.get("license"),
        )  # fmt: skip
        out = {**data, "license": row, "next": "Bring it into Resolve with asset_import id=... (the asset_id) or import_media."}
        return {**out, "warning": rule["warning"]} if "warning" in rule else out

    return await follow(a, a.rt.media.worker("fetch", args, done), wait_seconds, "fetch_media")


def rights_of(config: Any, info: dict[str, Any]) -> dict[str, Any]:
    """What the facts of a video say about its rights: own channel, Creative Commons, or ask the user."""
    ids = {str(info.get(k) or "") for k in ("channel_id", "uploader_id", "channel_url", "uploader_url")} - {""}
    if ids & set(config.youtube_channels) or any(x and x in ids for x in config.youtube_channels):
        return {"license": "own", "why": "It is on one of the user's own channels (YOUTUBE_CHANNELS)."}
    if "creative commons" in str(info.get("license") or "").lower():
        return {"license": "cc-by", "why": "The site says: Creative Commons Attribution.",
                "attribution": f'"{info.get("title")}" by {info.get("channel") or info.get("uploader")} ({info.get("webpage_url")}), CC BY'}  # fmt: skip
    return {"license": "ask", "why": "Not the user's channel and not Creative Commons: it needs a licence or written permission, with a proof file."}


HOSTS = {"pexels": ("pexels.com",), "pixabay": ("pixabay.com",), "freesound": ("freesound.org",)}


def stock_key(provider: str) -> str:
    key = os.environ.get(f"{PREFIX}{provider.upper()}_KEY", "")
    need(
        key and not key.startswith("${"),
        "DEPENDENCY_MISSING",
        f"There is no key for {provider}.",
        f"Get a free key from {provider} and set {PREFIX}{provider.upper()}_KEY.",
    )
    return key


def stock_search(config: Any, provider: str, query: str, page: int, orientation: str) -> list[dict[str, Any]]:
    key = stock_key(provider)
    q = parse.urlencode({"query" if provider != "pixabay" else "q": query[:100], "page": page})
    headers: dict[str, str] = {}
    if provider == "pexels":
        url = f"https://api.pexels.com/v1/videos/search?{q}&per_page=20" + (f"&orientation={orientation}" if orientation else "")
        headers["Authorization"] = key
    elif provider == "pixabay":
        url = f"https://pixabay.com/api/videos/?{q}&per_page=20&safesearch=true&key={parse.quote(key)}"
    else:
        url = f"https://freesound.org/apiv2/search/?{q}&page_size=20&fields=id,name,license,username,url,duration,previews"
        headers["Authorization"] = f"Token {key}"
    cache = config.data_subdir("cache") / (mediatools.hashlib.sha256(f"{provider}{q}{orientation}".encode()).hexdigest()[:24] + ".json")
    if cache.is_file() and time.time() - cache.stat().st_mtime < 24 * 3600:  # Pixabay asks for 24 hours
        data = json.loads(cache.read_text(encoding="utf-8"))
    else:
        with mediatools.open_url(url, HOSTS[provider], headers) as r:
            data = json.loads(r.read().decode("utf-8"))
        cache.write_text(json.dumps(data), encoding="utf-8")
    return [x for x in (shape_hit(provider, h) for h in data.get({"pexels": "videos", "pixabay": "hits", "freesound": "results"}[provider], [])) if x]


def shape_hit(provider: str, h: dict[str, Any]) -> dict[str, Any] | None:
    if provider == "pexels":
        files = sorted((f for f in h.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")), key=lambda f: f["width"])
        best = next((f for f in files if f["width"] >= 1920), files[-1] if files else None)
        return best and {"id": f"pexels:{h['id']}", "title": h.get("url", "").rstrip("/").split("/")[-1], "author": h.get("user", {}).get("name", ""), "page": h.get("url", ""),
                         "seconds": h.get("duration"), "width": best["width"], "height": best.get("height"), "file": best["link"], "license": "pexels"}  # fmt: skip
    if provider == "pixabay":
        v = h.get("videos", {})
        best = next((v[k] for k in ("large", "medium", "small") if v.get(k, {}).get("url")), None)
        return best and {"id": f"pixabay:{h['id']}", "title": h.get("tags", ""), "author": h.get("user", ""), "page": h.get("pageURL", ""), "seconds": h.get("duration"),
                         "width": best.get("width"), "height": best.get("height"), "file": best["url"], "license": "pixabay"}  # fmt: skip
    link = h.get("previews", {}).get("preview-hq-ogg") or h.get("previews", {}).get("preview-hq-mp3")
    return link and {"id": f"freesound:{h['id']}", "title": h.get("name", ""), "author": h.get("username", ""), "page": h.get("url") or f"https://freesound.org/s/{h['id']}/",
                     "seconds": h.get("duration"), "file": link, "license": mediatools.cc_kind(str(h.get("license", ""))),
                     "note": "Preview quality; the original needs a login at Freesound."}  # fmt: skip


@tool("ingest", write=True, tokenless=True, gate="enable_network")
async def stock(
    a: AsyncCtx,
    action: Literal["search", "download", "licenses", "credits"],
    provider: Literal["pexels", "pixabay", "freesound"] = "pexels",
    query: str = "",
    item: Annotated[str, Field(description="download: an id from search, e.g. pexels:123")] = "",
    commercial: Annotated[bool, Field(description="Is the film commercial (ads, sponsored, sold)?")] = True,
    orientation: Literal["", "landscape", "portrait", "square"] = "",
    page: Annotated[int, Field(ge=1, le=50)] = 1,
) -> dict[str, Any]:
    """Search and download stock video (Pexels, Pixabay) and sounds (Freesound) with your own free keys. Every file is written to the
    licence list. Non-commercial sounds are refused for commercial films. credits writes CREDITS.txt. Show the user where results come
    from."""
    lic = mediatools.Licences(a.config)
    if action == "licenses":
        return {"ledger": str(lic.path), "files": lic.rows()}
    if action == "credits":
        path = lic.credits()
        return {"file": str(path), "text": path.read_text(encoding="utf-8")}
    found: dict[str, dict[str, Any]] = a.rt.stock
    if action == "search":
        missing(query=query)
        rows = await asyncio.to_thread(stock_search, a.config, provider, query, page, orientation)
        out = []
        for r in rows:
            found[r["id"]] = r
            allowed = mediatools.LICENSES[r["license"]]["commercial"] or not commercial
            out.append({**{k: v for k, v in r.items() if k != "file"}, "allowed": allowed})
        return {"results": out, "from": provider, "page": page}
    missing(item=item)
    r = need(found.get(item), "NOT_FOUND", f"'{item}' is not in a search of this session.", "Search first, then use an id from the results.")
    rule = mediatools.LICENSES[r["license"]]
    need(rule["commercial"] or not commercial, "LICENSE_BLOCKED", "The licence of this file does not allow commercial use.", "Choose another file.")
    name = item.split(":")[0]
    ext = Path(parse.urlsplit(r["file"]).path).suffix or ".mp4"
    safe = re.sub(r"[^\w-]+", "_", r["title"])[:50].strip("_") or "file"
    folder = a.config.subdir("media") / name
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{safe}_{item.split(':')[1]}{ext}"
    await asyncio.to_thread(mediatools.download, r["file"], dest, HOSTS[name])
    credit = f'"{r["title"]}" by {r["author"]} ({r["page"]}, {r["license"]})' if rule["credit"] else ""
    row = lic.add(dest, r["license"], r["page"], r["author"], credit, title=r["title"])
    out = {"file": str(dest), "license": row, "next": "Bring it into Resolve with import_media."}
    if rule["credit"]:
        out["credits_file"] = str(lic.credits())
    return {**out, "warning": rule["warning"]} if "warning" in rule else out


# ------------------------------------------------------------------------------------ overlay
@tool("overlay", write=True, tokenless=True)
async def render_overlay(
    a: AsyncCtx,
    spec: Annotated[
        dict[str, Any] | None,
        Field(
            description="{style: lower_third|title|kinetic_words, text, subtext?, color?, accent?, panel?, width?, height?, fps?, duration?} or {html, width, height, fps, duration}"
        ),
    ] = None,
    format: Literal["mov", "png-sequence"] = "mov",
    file_name: str = "",
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Render transparent motion graphics outside Resolve with HyperFrames (needs Node.js): ProRes 4444 .mov or PNG pictures, both with
    transparency. WebM is not offered, because Resolve on Windows does not read its transparency. Then import the file and put it on
    video track 2 or higher."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "render_overlay")
    missing(spec=spec)
    full = overlays.check_spec(spec or {}, a.config.enable_network)
    project = a.config.data_subdir("overlays") / uuid.uuid4().hex[:10]
    safe = re.sub(r"[^\w-]+", "_", file_name or str(full.get("text", "overlay")))[:50].strip("_") or "overlay"
    out = a.config.subdir("overlays") / f"{safe}_{project.name}{overlays.FORMATS[format]}"
    cmd = overlays.command(a.config, project, out, format, float(full["fps"]))
    project.mkdir()
    (project / "index.html").write_text(full["page"], encoding="utf-8")

    def done(_: str) -> dict[str, Any]:
        need(out.exists(), "CALL_FAILED", "HyperFrames made no file.", "Try again, or check the html.")
        check = overlays.check_alpha(out)
        return {
            "file": str(out),
            "check": check,
            "verify": "verified" if check["transparent"] else "mismatch",
            "next": "import_media, then append_clips with track 2 or higher, media='video' and record_frame.",
        }

    return await follow(a, a.rt.media.start("overlay", cmd, done, cwd=project), wait_seconds, "render_overlay")


# ------------------------------------------------------------------------------------ speed outside Resolve
@tool("analysis", write=True, tokenless=True)
async def retime_media(
    a: AsyncCtx,
    source: Annotated[str, Field(description="Full path of a video, or a media pool clip (mpi:...)")] = "",
    parts: Annotated[
        list[dict[str, Any]] | None,
        Field(
            description=(
                "In order, seconds of the source: {start, end, speed} steady; {start, end, speed, to_speed} a ramp; {start, end, reverse: true} "
                "backwards; {at, hold} freeze one frame"
            )
        ),
    ] = None,
    smooth: Annotated[bool, Field(description="Calculate new frames for slow parts (takes long)")] = False,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Change the speed of a video outside Resolve: speed ramps, slow motion, freeze frames, reverse play. Scripts cannot draw retime curves
    in Resolve. Makes a new ProRes file and counts its frames; the original stays as it is."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "retime_media")
    path = await local_file(a, source)
    info = await asyncio.to_thread(retime.facts, path)
    steady = retime.expand(parts or [], info["seconds"])
    out = a.config.subdir("generated") / f"{path.stem[:40]}_retimed_{uuid.uuid4().hex[:6]}.mov"
    cmd, frames = retime.command(path, out, steady, info, smooth)

    def done(_: str) -> dict[str, Any]:
        need(out.is_file() and out.stat().st_size > 1000, "CALL_FAILED", "ffmpeg made no file.", "Check the parts.")
        return {
            "file": str(out),
            "seconds": round(frames / info["fps"], 3),
            "fps": round(info["fps"], 3),
            **retime.check(out, frames),
            "next": "import_media, then append_clips. The original file was not changed.",
        }

    return await follow(a, a.rt.media.start("retime", cmd, done), wait_seconds, "retime_media")


# ------------------------------------------------------------------------------------ loudness of a finished file
def loudness_of(path: Path, target_lufs: float, true_peak: float) -> dict[str, float]:
    """First pass of ffmpeg's loudnorm: what the file measures now."""
    res = mediacheck.run(
        [mediacheck.program("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af",
         f"loudnorm=I={target_lufs}:TP={true_peak}:LRA=11:print_format=json", "-f", "null", "-"]
    )  # fmt: skip
    found = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr or "")
    need(found, "CALL_FAILED", "ffmpeg did not measure the sound of this file.", "Check that the file has sound.")
    assert found is not None
    data = json.loads(found.group(0))
    return {k: float(data[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


@tool("analysis", write=True, tokenless=True)
async def master_audio(
    a: AsyncCtx,
    source: Annotated[str, Field(description="A rendered video or sound file (path or mpi:)")] = "",
    target_lufs: Annotated[float, Field(ge=-40, le=-5, description="Loudness of the result; -14 for social video")] = -14.0,
    true_peak: Annotated[float, Field(ge=-9, le=0, description="Highest true peak of the result in dBTP")] = -1.0,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Bring a finished file to a loudness target with a true-peak ceiling (ffmpeg loudnorm, two passes), as a new file; the picture is
    copied, not encoded again. For delivery after the render: Resolve's render settings and presets have no loudness target."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "master_audio")
    src = await local_file(a, source)
    m = await asyncio.to_thread(loudness_of, src, target_lufs, true_peak)
    video = src.suffix.lower() in (".mp4", ".mov", ".m4v", ".mkv", ".mxf")
    out = a.config.subdir("masters") / f"{src.stem[:60]}_{target_lufs:g}LUFS_{uuid.uuid4().hex[:6]}{src.suffix if video else '.wav'}"
    # linear (one gain for the whole file) only when that gain keeps the peaks under the ceiling; otherwise loudnorm's own limiter works
    # (a phone clip at -24.9 LUFS with peaks at -2.9 dBTP came out at -15.3 in linear mode, 0.4.1 Phase 3)
    linear = m["input_tp"] + (target_lufs - m["input_i"]) <= true_peak
    graph = (
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear={'true' if linear else 'false'},aresample=48000"
    )
    codec = ["-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-map", "0:v:0?", "-map", "0:a:0"] if video else ["-c:a", "pcm_s24le", "-map", "0:a:0"]
    cmd = [mediacheck.program("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-af", graph, *codec, str(out)]

    def done(_: str) -> dict[str, Any]:
        need(out.is_file() and out.stat().st_size > 100, "CALL_FAILED", "ffmpeg made no file.")
        facts, rounds = mediacheck.measure(out), 0
        # speech with peaks far above its loudness (a phone clip: 22 dB) stays short of the target after loudnorm (-15.6 for -14,
        # measured 0.4.1 Phase 3): the missing gain goes through a fast limiter under the ceiling, measured again, at most twice
        while rounds < 2 and facts["lufs"] is not None and facts["lufs"] < target_lufs - 0.5:
            rounds += 1
            gap, tmp = target_lufs - facts["lufs"], out.with_name(f"{out.stem}_r{rounds}{out.suffix}")
            limit = 10 ** ((true_peak - 0.6) / 20)
            chain = f"volume={gap + 0.2:.2f}dB,alimiter=limit={limit:.4f}:attack=1:release=60:level=false,aresample=48000"
            mediacheck.run([mediacheck.program("ffmpeg"), "-y", "-v", "error", "-i", str(out), "-af", chain, *codec, str(tmp)])
            need(tmp.is_file() and tmp.stat().st_size > 100, "CALL_FAILED", "ffmpeg made no file in the limiter round.")
            tmp.replace(out)
            facts = mediacheck.measure(out)
        ok = (
            facts["lufs"] is not None
            and abs(facts["lufs"] - target_lufs) <= 1.0
            and facts["true_peak"] is not None
            and facts["true_peak"] <= true_peak + 0.1
        )
        return {
            "file": str(out),
            "before": {"lufs": m["input_i"], "true_peak": m["input_tp"]},
            "mode": ("linear" if linear else "limited (dynamic)") + (f", then {rounds} limiter round(s)" if rounds else ""),
            "lufs": facts["lufs"],
            "true_peak": facts["true_peak"],
            "seconds": facts["seconds"],
            "verify": "verified" if ok else "mismatch",
            "note": "" if ok else "Too far from the target: a file with very loud parts needs a limiter first (clip_effects category=audio).",
        }

    return await follow(a, a.rt.media.start("master", cmd, done), wait_seconds, "master_audio")


# ------------------------------------------------------------------------------------ ducking outside Resolve
@tool("analysis", write=True, tokenless=True)
async def audio_premix(
    a: AsyncCtx,
    voice: Annotated[str, Field(description="File or media pool clip with the speech")] = "",
    music: Annotated[str, Field(description="File or media pool clip with the music")] = "",
    music_db: Annotated[float, Field(ge=-40, le=6, description="Level of the music")] = -14,
    duck: Annotated[float, Field(ge=1, le=20, description="How strongly speech lowers the music")] = 8,
    mix: Annotated[bool, Field(description="False: only the lowered music (put it on its own track). True: voice and music in one file")] = False,
    target_lufs: Annotated[float | None, Field(ge=-40, le=-5, description="mix: loudness of the result, e.g. -14")] = None,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Make music that goes down while someone speaks (Resolve's ducker cannot be set by scripts). Makes a new WAV file; the originals stay
    as they are."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "audio_premix")
    v, m = await local_file(a, voice), await local_file(a, music)
    out = a.config.subdir("audio") / f"{m.stem[:40]}_{'mix' if mix else 'ducked'}_{uuid.uuid4().hex[:6]}.wav"
    # apad: silence after the voice. Without it the music stops where the voice ends, or a little earlier (measured 80 times)
    side = f"[1:a]volume={music_db}dB,aresample=48000[m];[0:a]aresample=48000,asplit=2[v][k0];[k0]apad[k];[m][k]sidechaincompress=threshold=0.03:ratio={duck}:attack=20:release=400[d]"
    if mix:
        loud = f",loudnorm=I={target_lufs}:TP=-1:LRA=11,aresample=48000" if target_lufs is not None else ""
        graph, label = f"{side};[v][d]amix=inputs=2:duration=first:normalize=0{loud}[o]", "[o]"
    else:
        graph, label = f"{side};[v]anullsink", "[d]"
    cmd = [
        mediacheck.program("ffmpeg"),
        "-y",
        "-v",
        "error",
        "-i",
        str(v),
        "-i",
        str(m),
        "-filter_complex",
        graph,
        "-map",
        label,
        "-c:a",
        "pcm_s24le",
        str(out),
    ]

    def done(_: str) -> dict[str, Any]:
        need(out.is_file() and out.stat().st_size > 100, "CALL_FAILED", "ffmpeg made no file.", "Check that both files have sound.")
        facts = mediacheck.measure(out)
        return {
            "file": str(out),
            "lufs": facts["lufs"],
            "true_peak": facts["true_peak"],
            "seconds": facts["seconds"],
            "verify": "verified",
            "next": "import_media, then put it on an audio track.",
        }

    return await follow(a, a.rt.media.start("premix", cmd, done), wait_seconds, "audio_premix")


def installed(config: Any) -> dict[str, Any]:
    venv = mediatools.tools_venv(config)
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "tools_python": venv.is_dir(),
        "ffmpeg_skill": mediatools.ffmpeg_skill("silence.py") is not None,
        "hyperframes": bool(shutil.which("hyperframes")),
        "node": bool(shutil.which("node")),
        "network_allowed": config.enable_network,
        "stock_keys": [p for p in HOSTS if os.environ.get(f"{PREFIX}{p.upper()}_KEY")],
    }


# ------------------------------------------------------------------------------------ graphics from outside programs
@tool("overlay", write=True, tokenless=True)
async def external_render(
    a: AsyncCtx,
    engine: Literal["pil", "ffmpeg", "hyperframes", "blender", "manim"] = "pil",
    slot: Annotated[str, Field(description="Name of the place in the edit, e.g. intro_title. Each render of a slot is a new version")] = "",
    spec: Annotated[
        dict[str, Any] | None,
        Field(
            description=(
                "width, height, fps, duration, color, accent; pil: {kind: title|counter|progress_bar|bars|gradient|border, text, from, to, values, "
                "labels}; ffmpeg: {source: color|test|gradient|noise|mandelbrot|life}; hyperframes: {style, text} or {html}; blender: {blend}; "
                "manim: {script, scene}"
            )
        ),
    ] = None,
    job_id: JobId = "",
    wait_seconds: Wait = 45,
) -> dict[str, Any]:
    """Make a graphic outside Resolve with exactly the right size, speed and number of frames, with transparency, as a numbered version of a
    slot (ProRes 4444). Frames are counted and empty pictures are named. Blender and Manim only if they are installed; Manim runs the Python
    script you name, so it also needs RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1."""
    if job_id:
        return await follow(a, a.rt.media.get(job_id), wait_seconds, "external_render")
    missing(slot=slot, spec=spec)
    full = external.clean(spec or {})
    folder = external.slot_folder(a.config.subdir("generated"), slot)
    if engine == "manim" and not a.config.enable_script:
        raise ResolveError("FEATURE_DISABLED", "Manim runs a Python script.", "Set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server.")
    have = external.versions(folder)
    number = (have[-1] if have else 0) + 1
    work = a.config.data_subdir("overlays") / uuid.uuid4().hex[:10]
    out = folder / f"v{number}.mov"
    if engine == "hyperframes":
        checked = overlays.check_spec(full, a.config.enable_network)
        cmd = overlays.command(a.config, work, out, "mov", float(checked["fps"]))
    else:
        cmd = external.command(engine, full, _made(work), out)
    folder.mkdir(parents=True, exist_ok=True)
    work.mkdir(exist_ok=True)
    if engine == "hyperframes":
        (work / "index.html").write_text(checked["page"], encoding="utf-8")

    def done(_: str) -> dict[str, Any]:
        external.collect(engine, work, out, full)
        need(out.is_file() and out.stat().st_size > 500, "CALL_FAILED", f"{engine} made no file.", "Check the spec.")
        facts = external.check(out, full)
        external.write_manifest(folder, number, engine, full, {k: facts[k] for k in ("frames_made", "transparent", "verify")})
        older = str(folder / f"v{have[-1]}.mov") if have else None
        return {
            "file": str(out),
            "slot": slot,
            "version": number,
            "older_version": older,
            **facts,
            "next": "In Resolve already? manage_media action=replace with this file, and every place in the timeline shows the new version."
            if older
            else "import_media folder='Generated', then append_clips on track 2 or higher, media='video'.",
        }

    return await follow(a, a.rt.media.start(f"external {engine}", cmd, done), wait_seconds, "external_render")


def _made(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return folder
