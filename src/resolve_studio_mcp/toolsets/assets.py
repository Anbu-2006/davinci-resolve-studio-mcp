"""ingest: stock files with their licences, fonts, LUTs and templates, and the credits at delivery. Every file goes into the ledger
(assets.py) with where it comes from and what its licence allows. The network is only used with ENABLE_NETWORK=1."""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import time
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib import parse

from PIL import Image, ImageDraw
from pydantic import Field

from .. import assets, mediacheck, mediatools, pictures
from ..assets import Ledger, judge
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import track_items
from ..registry import tool
from .common import AsyncCtx, Confirm, missing
from .vision import Picture

ProjectUse = Annotated[Literal["commercial", "personal"], Field(description="commercial: ads, sponsored or sold films (the safe default)")]
ProviderName = Literal["pexels", "pixabay", "freesound", "coverr", "unsplash"]
BADGE = {
    "ok": ((40, 160, 70), "OK"),
    "credit": ((220, 180, 30), "CREDIT"),
    "review": ((230, 110, 30), "REVIEW"),
    "blocked": ((190, 40, 40), "BLOCKED"),
}
# Measured on Resolve 21.2.0.6 (2026-12-04): SetMetadata keeps these keys; Copyright, Rights, Source, Credits, Distributor and Comment are refused.
META_KEYS = ("Description", "Keywords", "Comments")


# ------------------------------------------------------------------------------------ small helpers
def picture(rt: Any, img: Image.Image, name: str, photo: bool = True, **facts: Any) -> Picture:
    """One picture for the AI, also kept as a file."""
    edge = min(rt.selftest.edge(rt.client_key), pictures.EDGE)
    data, mime = pictures.pack(img, edge, photo)
    mark = hashlib.sha256(data).hexdigest()[:8]
    folder = rt.config.subdir("_mcp_vision") / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}_{mark}.{'png' if mime == 'image/png' else 'jpg'}"
    path.write_bytes(data)
    return Picture(data, mime, evidence=f"{mark}-assets-{name}", file=str(path), **facts)


def draft(hit: dict[str, Any]) -> dict[str, Any]:
    """What the ledger would say about a search result, before it is downloaded."""
    rule = assets.rule(hit["license"])
    return {**hit, "commercial_use": rule["commercial"], "credit_needed": rule["credit"], "restrictions": list(rule.get("restrictions", []))}


def has_key(provider: str) -> bool:
    k = os.environ.get(f"{assets.PREFIX}{provider.upper()}_KEY", "")
    on = not assets.PROVIDERS[provider].opt_in or os.environ.get(f"{assets.PREFIX}{provider.upper()}_OK") == "1"
    return bool(k) and not k.startswith("${") and on


def safe_name(text: str, n: int = 50) -> str:
    return re.sub(r"[^\w-]+", "_", text)[:n].strip("_") or "file"


def fit(img: Image.Image, w: int = 320, h: int = 180) -> Image.Image:
    img = img.convert("RGB")
    img.thumbnail((w, h), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (w, h), (24, 26, 30))
    out.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    return out


def thumb(config: Any, hit: dict[str, Any], web: assets.Web) -> Image.Image:
    url = hit.get("thumb") or ""
    p = config.data_subdir("cache") / "thumbs" / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".img")
    try:
        if not p.is_file():
            web.download(url, p, assets.PROVIDERS[hit["provider"]].hosts)
        with Image.open(p) as img:
            return fit(img)
    except Exception:  # noqa: BLE001 - no picture: a grey field with a note
        img = Image.new("RGB", (320, 180), (50, 52, 58))
        pictures.label(ImageDraw.Draw(img), (10, 80), "no picture" if hit.get("kind") != "audio" else "sound", 16)
        return img


def sheet(config: Any, hits: list[dict[str, Any]], verdicts: list[assets.Verdict], title: str, web: assets.Web) -> Image.Image:
    cells = []
    for n, (h, v) in enumerate(zip(hits, verdicts, strict=True), 1):
        img = thumb(config, h, web)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, 34, 26], fill=(0, 0, 0))
        pictures.label(d, (6, 3), str(n), 18, (255, 255, 255), None)
        color, text = BADGE[v.level]
        d.rectangle([img.width - 86, 0, img.width, 22], fill=color)
        pictures.label(d, (img.width - 82, 3), text, 14, (0, 0, 0), None)
        size = f"{h.get('width')}x{h.get('height')}" if h.get("width") else ""
        secs = f"{float(h['seconds']):.0f}s" if h.get("seconds") else ""
        cells.append((img, " ".join(x for x in (h["provider"], secs, size) if x)))
    while len(cells) < 4:
        cells.append((Image.new("RGB", (320, 180), (24, 26, 30)), ""))
    return pictures.grid(cells, 1600, 4, title)


def ffmpeg() -> str:
    return mediacheck.program("ffmpeg")


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=900)


def probe(path: Path) -> dict[str, Any]:
    try:
        tool_ = mediacheck.program("ffprobe")
    except ResolveError:
        return {}
    res = run([tool_, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    try:
        return json.loads(res.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def has_alpha(info: dict[str, Any]) -> bool:
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            fmt = str(s.get("pix_fmt", ""))
            if (
                "a" in fmt.replace("yuvj", "yuv").split("p")[0]
                or fmt in ("rgba", "argb", "bgra", "abgr", "ya8", "pal8")
                or (s.get("tags") or {}).get("alpha_mode") == "1"
            ):
                return True
    return False


def normalise(src: Path, kind: str, fps: float | None) -> tuple[Path, dict[str, Any]]:
    """A file Resolve reads well: CFR video at the timeline rate (ProRes 4444 .mov when it has alpha; never WebM alpha, never ProRes in .mp4),
    48 kHz WAV for sound, photos as they are."""
    if kind == "photo":
        return src, {"changed": False}
    info = probe(src)
    if kind == "audio":
        a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
        if src.suffix.lower() == ".wav" and str(a.get("sample_rate")) == "48000":
            return src, {"changed": False, "audio": "48 kHz WAV"}
        out = src.with_name(src.stem + "_48k.wav")
        res = run([ffmpeg(), "-y", "-v", "error", "-i", str(src), "-vn", "-ar", "48000", "-c:a", "pcm_s24le", str(out)])
        need(res.returncode == 0 and out.is_file(), "CALL_FAILED", f"ffmpeg could not convert the sound: {res.stderr[-300:]}", "Check the file.")
        return out, {"changed": True, "audio": "48 kHz WAV, 24 bit"}
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    alpha = has_alpha(info)
    r, avg = str(v.get("r_frame_rate", "")), str(v.get("avg_frame_rate", ""))

    def rate(x: str) -> float:
        a, _, b = x.partition("/")
        try:
            return float(a) / float(b or 1)
        except (ValueError, ZeroDivisionError):
            return 0.0

    want = fps or rate(r) or 25.0
    cfr = abs(rate(r) - rate(avg)) < 0.01 and abs(rate(r) - want) < 0.01
    good = (v.get("codec_name") in ("h264", "hevc", "prores", "dnxhd")) and src.suffix.lower() in (".mp4", ".mov")
    if cfr and good and not alpha:
        return src, {"changed": False, "fps": want, "codec": v.get("codec_name")}
    if alpha:
        out = src.with_name(src.stem + "_4444.mov")
        video = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-c:a", "pcm_s16le"]
        decoder = ["-c:v", "libvpx-vp9"] if v.get("codec_name") == "vp9" else ["-c:v", "libvpx"] if v.get("codec_name") == "vp8" else []
    else:
        out = src.with_name(src.stem + "_cfr.mp4")
        video = ["-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k"]
        decoder = []
    res = run(
        [
            ffmpeg(),
            "-y",
            "-v",
            "error",
            *decoder,
            "-i",
            str(src),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            f"fps={want}",
            "-fps_mode",
            "cfr",
            *video,
            "-ar",
            "48000",
            str(out),
        ]
    )
    need(res.returncode == 0 and out.is_file(), "CALL_FAILED", f"ffmpeg could not convert the video: {res.stderr[-300:]}", "Check the file.")
    return out, {"changed": True, "fps": want, "codec": "ProRes 4444 with alpha (.mov)" if alpha else "H.264 (.mp4)", "alpha": alpha}


def bin_of(c: Ctx, parts: list[str]) -> Any:
    """The bin root/part/part..., made where it is missing."""
    cur = c.api(c.pool, "MediaPool.GetRootFolder")
    for part in parts:
        subs = [f for f in c.api(cur, "Folder.GetSubFolderList") or [] if c.api(f, "Folder.GetName") == part]
        cur = subs[0] if subs else need(c.api(c.pool, "MediaPool.AddSubFolder", cur, part), "CALL_FAILED", f"The bin '{part}' could not be made.")
    return cur


def tag(c: Ctx, m: Any, record: dict[str, Any], verdict: assets.Verdict) -> dict[str, Any]:
    """Metadata a person can read, keys for programs, and a clip colour by risk. Everything is read back."""
    meta = {
        "Description": str(record.get("title") or Path(record["file"]).stem)[:250],
        "Keywords": ", ".join(x for x in ("rsmcp", record.get("provider") or "", record.get("license") or "", verdict.level) if x),
        "Comments": (f"Licence {record.get('license')} ({record.get('license_url') or '-'}). By {record.get('author') or '-'}. From {record.get('source_url') or '-'}. "
                     f"Credit: {record.get('attribution') or 'not needed'}. Asset {record['asset_id']}.")[:1000],
    }  # fmt: skip
    third = {
        "rsmcp.asset_id": record["asset_id"],
        "rsmcp.license": str(record.get("license")),
        "rsmcp.verdict": verdict.level,
        "rsmcp.source_url": str(record.get("source_url") or ""),
        "rsmcp.author": str(record.get("author") or ""),
        "rsmcp.credit_code": str(record.get("credit_code") or ""),
    }
    c.api(m, "MediaPoolItem.SetMetadata", meta)
    got = c.api(m, "MediaPoolItem.GetMetadata") or {}
    c.api(m, "MediaPoolItem.SetThirdPartyMetadata", third)
    got3 = c.api(m, "MediaPoolItem.GetThirdPartyMetadata") or {}
    color = c.put(m, "MediaPoolItem.SetClipColor", verdict.color)
    return {
        "metadata": {"status": "verified" if all(got.get(k) == v for k, v in meta.items()) else "mismatch", "keys": list(meta)},
        "third_party": {"status": "verified" if all(got3.get(k) == v for k, v in third.items()) else "mismatch", "keys": list(third)},
        "clip_color": {**color, "color": verdict.color},
    }


def media_id(c: Ctx, m: Any) -> str:
    got = c.api(m, "MediaPoolItem.GetMediaId") if c.supported(m, "MediaPoolItem", "GetMediaId") else None
    return str(got or c.api(m, "MediaPoolItem.GetUniqueId"))


def clips_on(c: Ctx, tl: Any) -> list[Any]:
    out, seen = [], set()
    for _, _, it in track_items(tl):
        m = it.GetMediaPoolItem() if c.supported(it, "TimelineItem", "GetMediaPoolItem") else None
        if m is not None:
            key = media_id(c, m)
            if key not in seen:
                seen.add(key)
                out.append(m)
    return out


def assets_on(c: Ctx, tl: Any) -> list[tuple[Any, dict[str, Any]]]:
    """(clip, ledger record) of every clip on the timeline that is in the ledger."""
    ledger = Ledger(c.rt.config)
    found = []
    for m in clips_on(c, tl):
        third = c.api(m, "MediaPoolItem.GetThirdPartyMetadata") or {}
        r = None
        if isinstance(third, dict) and third.get("rsmcp.asset_id"):
            r = next((a for a in ledger.assets() if a["asset_id"] == third["rsmcp.asset_id"]), None)
        r = r or ledger.find(media_id=media_id(c, m), file=str(c.api(m, "MediaPoolItem.GetClipProperty", "File Path") or ""))
        if r:
            found.append((m, r))
    return found


def licence_gate(c: Ctx, tl: Any) -> None:
    """Before a final render: no asset on the timeline may forbid the project's use."""
    use = Ledger(c.rt.config).project_use(c.project_name())
    bad = [(r["asset_id"], Path(r.get("file") or "").name, judge(r, use).reasons) for _, r in assets_on(c, tl) if judge(r, use).level == "blocked"]
    need(
        not bad,
        "LICENSE_BLOCKED",
        f"The project is used '{use}', but these files do not allow it: {bad[:5]}.",
        "Replace them, or if the film is not commercial say so with asset_credits action='check' project_use='personal'.",
    )


# ------------------------------------------------------------------------------------ search, preview, import
@tool("ingest", write=True, tokenless=True, gate="enable_network")
async def asset_search(
    a: AsyncCtx,
    query: str,
    kind: Literal["video", "photo", "audio"] = "video",
    providers: Annotated[list[ProviderName], Field(description="Empty = every provider that has a key and this kind")] = [],  # noqa: B006
    project_use: ProjectUse = "commercial",
    orientation: Literal["", "landscape", "portrait", "square"] = "",
    page: Annotated[int, Field(ge=1, le=20)] = 1,
) -> dict[str, Any]:
    """Search free stock video, photos and sounds (Pexels, Pixabay, Coverr, Freesound; Unsplash only when switched on) with your own free
    keys. Gives ONE picture: up to 12 results in a sheet of 3 rows, each with its number and a licence badge (OK, CREDIT, REVIEW, BLOCKED),
    and a list with licence, author and the credit each provider asks for. Show the user where results come from. Next: asset_preview or
    asset_import with an id."""
    missing(query=query)
    names = list(providers) or [p for p, v in assets.PROVIDERS.items() if kind in v.kinds and has_key(p)]
    need(names, "DEPENDENCY_MISSING", f"No provider with a key gives {kind}.",
         f"Set a free key, for example {assets.PREFIX}PEXELS_KEY (https://www.pexels.com/api/) or {assets.PREFIX}PIXABAY_KEY.")  # fmt: skip
    found: dict[str, list[dict[str, Any]]] = {}
    notes: dict[str, str] = {}
    for p in names:
        try:
            found[p] = await asyncio.to_thread(assets.search, a.config, p, kind, query, page, orientation, assets.WEB)
        except ResolveError as exc:
            if len(names) == 1:
                raise
            notes[p] = exc.message
    hits = (
        [h for group in zip(*[v[:12] + [None] * (12 - len(v[:12])) for v in found.values()], strict=True) for h in group if h][:12] if found else []
    )
    if not hits:
        raise ResolveError("NOT_FOUND", f"Nothing found for '{query}'.", "Try other words.", notes=notes)
    verdicts = [judge(draft(h), project_use) for h in hits]
    for h in hits:
        a.rt.stock[h["id"]] = h
    img = await asyncio.to_thread(sheet, a.config, hits, verdicts, f"{kind}: {query} ({project_use})", assets.WEB)
    rows = [
        {"n": n, "id": h["id"], "title": h.get("title", "")[:80], "author": h.get("author"), "provider": h["provider"], "license": h["license"],
         **v.as_dict(), "seconds": h.get("seconds"), "size": f"{h.get('width')}x{h.get('height')}" if h.get("width") else None, "page": h.get("page")}
        for n, (h, v) in enumerate(zip(hits, verdicts, strict=True), 1)
    ]  # fmt: skip
    return picture(
        a.rt, img, "search", True,
        query=query, results=rows, provider_credit={p: assets.PROVIDER_CREDIT[p] for p in found if p in assets.PROVIDER_CREDIT},
        notes=notes, next="asset_preview id=... to look closer, asset_import id=... to bring one into Resolve.",
    )  # fmt: skip


@tool("ingest", write=True, tokenless=True, gate="enable_network")
async def asset_preview(a: AsyncCtx, id: Annotated[str, Field(description="An id from asset_search, e.g. pexels:video:123")]) -> dict[str, Any]:
    """Look closer at one stock result before you import it: a strip of 4 frames of a video, the photo itself, or the waveform of a sound
    with a short preview file to listen to. Nothing goes into Resolve."""
    h = need(
        a.rt.stock.get(id), "NOT_FOUND", f"'{id}' is not in a search of this session.", "Search first with asset_search, then use an id from it."
    )
    p = assets.PROVIDERS[h["provider"]]
    url = h.get("preview") or h.get("thumb") or ""
    folder = a.config.data_subdir("cache") / "previews"
    ext = Path(parse.urlsplit(url).path).suffix or (".mp4" if h["kind"] == "video" else ".mp3" if h["kind"] == "audio" else ".jpg")
    dest = folder / f"{safe_name(id, 60)}{ext}"
    if not dest.is_file():
        await asyncio.to_thread(assets.WEB.download, url, dest, p.hosts)
    v = judge(draft(h), "commercial")
    facts = {
        "id": id,
        "title": h.get("title"),
        "author": h.get("author"),
        "license": h["license"],
        **v.as_dict(),
        "preview_file": str(dest),
        "page": h.get("page"),
    }

    def strip() -> Image.Image:
        if h["kind"] == "photo":
            with Image.open(dest) as img:
                return fit(img, 1600, 900)
        if h["kind"] == "audio":
            res = subprocess.run(
                [ffmpeg(), "-v", "error", "-i", str(dest), "-ac", "1", "-ar", "2000", "-f", "s16le", "-"],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                check=False,
                timeout=120,
            )
            n = len(res.stdout) // 2
            samples = [x / 32768 for x in struct.unpack(f"<{n}h", res.stdout[: n * 2])] if n else []
            return pictures.waveform(samples, 1600, 240, title=f"{h.get('title', '')[:60]} ({h.get('seconds') or '?'} s)")
        seconds = float(h.get("seconds") or 4)
        frames = []
        for k, part in enumerate((0.1, 0.37, 0.63, 0.9)):
            out = folder / f"{safe_name(id, 60)}_{k}.jpg"
            run([ffmpeg(), "-y", "-v", "error", "-ss", f"{seconds * part:.2f}", "-i", str(dest), "-frames:v", "1", str(out)])
            with Image.open(out) as img:
                frames.append((fit(img), f"{seconds * part:.1f} s"))
        return pictures.grid(frames, 1600, 4, f"{h.get('title', '')[:60]} - {h['provider']}")

    img = await asyncio.to_thread(strip)
    return picture(a.rt, img, "preview", h["kind"] != "audio", **facts)


@tool("ingest", write=True, gate="enable_network", timeout=900)
async def asset_import(
    a: AsyncCtx,
    id: Annotated[str, Field(description="An id from asset_search (pexels:video:123) or of the ledger (a_...)")],
    project_use: ProjectUse = "commercial",
    bin: Annotated[str, Field(description="Empty = AI Assets/<kind>/<provider>")] = "",
    original: Annotated[bool, Field(description="Freesound: the original file instead of the preview (needs asset_login)")] = False,
    proof_file: Annotated[str, Field(description="Licence, invoice or written permission, when the licence needs one")] = "",
    fps: Annotated[float | None, Field(description="Frame rate of the copy; empty = the project's timeline rate")] = None,
) -> dict[str, Any]:
    """Bring one stock file into the media pool, with its licence. Checks the licence for the project's use first (blocked files are
    refused), downloads the original, makes a copy Resolve reads well (constant frame rate, 48 kHz WAV, ProRes 4444 for alpha), imports it
    into the bin AI Assets/<kind>/<provider>, writes licence metadata, colours the clip by risk (green ok, yellow credit, orange needs
    review) and writes the ledger. Unsplash photos need the user's own yes for each one."""
    ledger = Ledger(a.config)
    project = await a.run(lambda c: c.project_name())
    project_use = (
        "commercial" if "commercial" in (project_use, ledger.project_use(project)) and project in ledger.load().get("projects", {}) else project_use
    )
    local = id.startswith("a_")
    h = (
        ledger.get(id)
        if local
        else need(a.rt.stock.get(id), "NOT_FOUND", f"'{id}' is not in a search of this session.", "Search first with asset_search.")
    )
    kind = h["kind"] if not local else assets.kind_of(Path(h["file"]))
    record = {**draft(h), "proof_file": proof_file or h.get("proof_file")} if not local else {**h, "proof_file": proof_file or h.get("proof_file")}
    verdict = judge(record, project_use)
    need(verdict.level != "blocked", "LICENSE_BLOCKED", "; ".join(verdict.reasons), "Choose another file, or use it only in a personal film.")
    provider = h.get("provider") or "own"
    where = [p for p in bin.split("/") if p] if bin else ["AI Assets", kind, provider]
    plan = {
        "file": h.get("title") or h.get("file"),
        "from": h.get("page") or h.get("source_url"),
        "license": h.get("license"),
        **verdict.as_dict(),
        "bin": "/".join(where),
    }
    await a.run(lambda c: c.changing("import a stock file into the media pool", **plan), write=True)
    if provider == "unsplash" and not local:
        answer, words = (
            await a.ask_person(f"Import this Unsplash photo into Resolve?\n\n{h.get('title')}\nby {h.get('author')}\n{h.get('page')}")
            if a.ask_person
            else ("cannot", "")
        )
        need(
            answer == "yes",
            "NOT_APPROVED",
            f"The user did not pick this photo ({words or answer}).",
            "Unsplash photos are imported only when the user picks each one.",
        )
    if local:
        path, extra = Path(h["file"]), {"changed": False}
        need(path.is_file(), "NOT_FOUND", f"The file {path} is gone.")
    else:
        p = assets.PROVIDERS[provider]
        assets.Limits(a.config).take(provider, "download")
        url, headers = h["original"], {}
        if provider == "unsplash" and h.get("download_location"):
            assets.Limits(a.config).take(provider)
            got = await asyncio.to_thread(
                assets.WEB.get_json,
                h["download_location"],
                p.hosts,
                {"Authorization": f"Client-ID {assets.key_of(provider)}", "Accept-Version": "v1"},
            )
            url = (got or {}).get("url") or url
        if provider == "freesound":
            if original:
                headers = {"Authorization": f"Bearer {await asyncio.to_thread(assets.FreesoundLogin(a.config).token)}"}
            else:
                url = h["preview"]
        ext = Path(parse.urlsplit(url).path).suffix or {"video": ".mp4", "audio": ".mp3", "photo": ".jpg"}[kind]
        if provider == "freesound" and original:
            ext = Path(h.get("title") or "").suffix or ".wav"
        folder = a.config.subdir("media") / provider
        dest = folder / f"{safe_name(h.get('title') or '')}_{h['provider_asset_id']}{ext}"
        pinged = None
        if not dest.is_file():
            await asyncio.to_thread(assets.WEB.download, url, dest, p.hosts, headers)
            if provider == "coverr":  # Coverr's licence: count each real download (never a preview); the link itself is not kept
                ping = f"https://api.coverr.co/videos/{h['provider_asset_id']}/stats/downloads"
                pinged = await asyncio.to_thread(assets.WEB.ping, ping, p.hosts, {"x-api-key": assets.key_of(provider) or ""})
        want = fps or await a.run(lambda c: float((c.api(c.project, "Project.GetSettings") or {}).get("timelineFrameRate") or 0) or None)
        path, extra = await asyncio.to_thread(normalise, dest, kind, want)
        record = Ledger.record(
            file=str(path), original=str(dest), kind=kind, provider=provider, provider_asset_id=h["provider_asset_id"], author=h.get("author"),
            author_url=h.get("author_url"), source_url=h.get("page"), license=h["license"], license_url=h.get("license_url"), title=h.get("title"),
            plan_at_download="free API key", proof_file=proof_file or None,
            render={"engine": "ffmpeg", "fps": extra.get("fps"), "alpha": extra.get("alpha", False), "source_hash": assets.sha256(dest)} if extra.get("changed") else None,
        )  # fmt: skip

    def put_in(c: Ctx) -> dict[str, Any]:
        folder = bin_of(c, where)
        c.api(c.pool, "MediaPool.SetCurrentFolder", folder)
        # measured on 21.2.0.6: ImportMedia([{"FilePath": still}]) imports nothing for one still picture; this route works for every kind
        got = c.api(c.storage, "MediaStorage.AddItemListToMediaPool", [{"media": str(path)}]) or []
        if not got:  # already there: Resolve gives nothing back
            got = [m for f in c.all_folders() for m in c.api(f, "Folder.GetClipList") or []
                   if os.path.normcase(str(c.api(m, "MediaPoolItem.GetClipProperty", "File Path") or "")) == os.path.normcase(str(path))]  # fmt: skip
        m = need(got[0] if got else None, "CALL_FAILED", "Resolve did not import the file.", "Check that Resolve can read it (see 'converted').")
        rec = {**record, "project": c.project_name(), "resolve": {"media_pool_id": media_id(c, m), "bin": "/".join(where)}}
        return {"clip": c.ref(m, "MediaPoolItem"), "readback": tag(c, m, rec, verdict), "record": rec}

    done = await a.run(put_in, write=True)
    rec = ledger.add(done.pop("record"))
    if local:
        rec = ledger.update(rec["asset_id"], resolve=rec["resolve"], project=rec["project"])
    if rec.get("project") and rec["project"] not in ledger.load().get("projects", {}):
        ledger.set_project_use(rec["project"], project_use)  # the first use said is kept; asset_credits changes it
    return {**done, "asset_id": rec["asset_id"], **verdict.as_dict(), "credit": rec.get("attribution") or None, "converted": extra, "ledger": str(ledger.path),
            **({"download_counted": pinged} if pinged is not None else {}), "next": "Credits are written at delivery: asset_credits action='deliver'."}  # fmt: skip


@tool("ingest", write=True, tokenless=True, gate="enable_network")
async def asset_login(
    a: AsyncCtx,
    action: Literal["start", "finish", "status", "logout"],
    provider: Literal["freesound"] = "freesound",
    code: Annotated[str, Field(description="finish: the code Freesound shows after the user logged in")] = "",
) -> dict[str, Any]:
    """Log in to Freesound so asset_import can get original sound files (not only previews). start gives a page for the USER to open and
    log in; they copy the code they see; finish with that code. The refresh token is kept in the Windows Credential Manager, never in a file."""
    login = assets.FreesoundLogin(a.config)
    if action == "start":
        return {
            "open_this": login.start(),
            "then": "The user logs in and allows the app; Freesound shows a code. Call asset_login action='finish' code='...'.",
        }
    if action == "finish":
        missing(code=code)
        return await asyncio.to_thread(login.finish, code)
    if action == "logout":
        login.logout()
        return {"logged_in": False}
    return {
        "logged_in": bool(assets.Secrets(a.config).get("freesound_refresh")),
        "token_in_memory": assets.FreesoundLogin.access.get("until", 0) > time.time(),
    }


# ------------------------------------------------------------------------------------ delivery
@tool("ingest", write=True, tokenless=True)
def asset_credits(
    c: Ctx,
    action: Literal["list", "check", "deliver", "record"],
    timeline: Annotated[str, Field(description="check, deliver: timeline handle (tl:...)")] = "",
    project_use: Annotated[Literal["", "commercial", "personal"], Field(description="Say how this project is used (kept for the project)")] = "",
    file: Annotated[str, Field(description="record: a file you already have (own footage, a client's logo, a song without rights)")] = "",
    license: Annotated[
        str, Field(description="record: own, client, licensed, permission, unlicensed (rights not held: private test only), cc-by ...")
    ] = "own",
    title: str = "",
    author: str = "",
    note: Annotated[str, Field(description="record: where it comes from, what was agreed")] = "",
) -> dict[str, Any]:
    """Licences at delivery. list: everything in the ledger. check: the files on a timeline and what their licences allow; a commercial
    final render is refused while a file that forbids it is on the timeline. deliver: writes CREDITS.txt, a licence report and Resolve's
    metadata CSV of the used clips, and reminds you of AI labels on upload platforms."""
    ledger = Ledger(c.rt.config)
    if project_use:
        ledger.set_project_use(c.project_name(), project_use)
    use = ledger.project_use(c.project_name())
    if action == "record":
        missing(file=file)
        path = Path(file)
        need(path.is_file(), "NOT_FOUND", f"There is no file {file}.")
        need(license in assets.LICENSES, "BAD_ARGUMENTS", f"Unknown licence '{license}'.", f"Use one of: {', '.join(assets.LICENSES)}.")
        rec = ledger.add(
            Ledger.record(
                file=str(path),
                kind=assets.kind_of(path),
                provider="user",
                license=license,
                title=title or path.stem[:80],
                author=author or None,
                note=note or None,
            )
        )
        return {
            "recorded": {k: rec.get(k) for k in ("asset_id", "file", "license", "commercial_use", "credit_needed", "restrictions")},
            "verdict_commercial": judge(rec, "commercial").as_dict(),
            "verdict_personal": judge(rec, "personal").as_dict(),
        }
    if action == "list":
        rows = [
            {k: r.get(k) for k in ("asset_id", "kind", "file", "provider", "license", "author", "commercial_use", "credit_needed", "used_in")}
            for r in ledger.assets()
        ]
        return {"ledger": str(ledger.path), "project_use": use, "assets": rows[-200:], "total": len(rows)}
    missing(timeline=timeline)
    tl = c.timeline(timeline)
    found = assets_on(c, tl)
    rows = [
        {"asset_id": r["asset_id"], "file": Path(r.get("file") or "").name, "license": r.get("license"), **judge(r, use).as_dict()} for _, r in found
    ]
    blocked = [r for r in rows if r["verdict"] == "blocked"]
    out: dict[str, Any] = {
        "timeline": c.ref(tl, "Timeline"),
        "project_use": use,
        "assets": rows,
        "blocked": blocked,
        "final_render_allowed": not blocked,
    }
    if action == "check":
        return out
    name = safe_name(str(c.api(tl, "Timeline.GetName")))
    folder = c.rt.config.subdir("delivery") / name
    folder.mkdir(parents=True, exist_ok=True)
    records = [r for _, r in found]
    (folder / "CREDITS.txt").write_text(assets.credits_text(records), encoding="utf-8")
    (folder / "licence_report.md").write_text(assets.report_text(records, use), encoding="utf-8")
    (folder / "licence_report.json").write_text(json.dumps({"project_use": use, "assets": records}, ensure_ascii=False, indent=1), encoding="utf-8")
    csv = folder / "metadata.csv"
    exported = c.api(c.pool, "MediaPool.ExportMetadata", str(csv), [m for m, _ in found] or None) if found else False
    for _, r in found:
        used = sorted({*(r.get("used_in") or []), f"{c.project_name()}/{c.api(tl, 'Timeline.GetName')}"})
        ledger.update(r["asset_id"], used_in=used)
    ai = [r["asset_id"] for r in records if r.get("ai")]
    return {
        **out,
        "files": {
            "credits": str(folder / "CREDITS.txt"),
            "report": str(folder / "licence_report.md"),
            "metadata_csv": str(csv) if exported else None,
        },
        "credits_text": assets.credits_text(records),
        "ai_assets": ai,
        "remember": "Mark realistic AI-made content when you upload (YouTube, TikTok, Instagram and others ask for it)." if ai else None,
    }


# ------------------------------------------------------------------------------------ fonts
FONT_LICENSES = {"ofl": "ofl", "apache": "apache-2.0", "ufl": "ufl"}
GITHUB = ("api.github.com", "raw.githubusercontent.com", "github.com")


def font_names(path: Path) -> dict[str, Any]:
    """Family, style and full name from the font's name table, and whether it is a variable font (fvar table)."""
    data = path.read_bytes()
    need(data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"), "BAD_ARGUMENTS", f"{path.name} is not a TrueType or OpenType font.")
    n = struct.unpack(">H", data[4:6])[0]
    tables = {data[12 + 16 * i : 16 + 16 * i].decode("latin-1"): struct.unpack(">II", data[20 + 16 * i : 28 + 16 * i]) for i in range(n)}
    names: dict[int, str] = {}
    if "name" in tables:
        off, _ = tables["name"]
        count, strings = struct.unpack(">HH", data[off + 2 : off + 6])
        for i in range(count):
            pid, _, lang, nid, length, at = struct.unpack(">HHHHHH", data[off + 6 + 12 * i : off + 18 + 12 * i])
            raw = data[off + strings + at : off + strings + at + length]
            if nid in (1, 2, 4, 16, 17) and (pid == 3 and lang == 0x409 or pid == 1) and nid not in names:
                names[nid] = raw.decode("utf-16-be" if pid == 3 else "latin-1", errors="replace")
    return {
        "family": names.get(16) or names.get(1, ""),
        "style": names.get(17) or names.get(2, ""),
        "full": names.get(4, path.stem),
        "variable": "fvar" in tables,
    }


def user_font_folder() -> Path:
    if platform.system() == "Windows":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Microsoft" / "Windows" / "Fonts"
    return Path.home() / ("Library/Fonts" if platform.system() == "Darwin" else ".local/share/fonts")


FONT_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"


def put_font(src: Path) -> Path:
    """Install for this user only (no administrator needed)."""
    folder = user_font_folder()
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / src.name
    shutil.copy2(src, dest)
    if platform.system() == "Windows":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, FONT_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, f"{font_names(dest)['full']} (TrueType)", 0, winreg.REG_SZ, str(dest))
        ctypes.windll.gdi32.AddFontResourceW(str(dest))  # type: ignore[attr-defined]
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0x0002, 1000, None)  # type: ignore[attr-defined]  # WM_FONTCHANGE to all windows
    return dest


def remove_font(path: Path) -> None:
    if platform.system() == "Windows":
        import winreg

        full = font_names(path)["full"] if path.is_file() else path.stem
        ctypes.windll.gdi32.RemoveFontResourceW(str(path))  # type: ignore[attr-defined]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, FONT_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, f"{full} (TrueType)")
        except OSError:
            pass
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0x0002, 1000, None)  # type: ignore[attr-defined]
    path.unlink(missing_ok=True)


def fusion_fonts(c: Ctx, scan: bool = False) -> dict[str, Any]:
    """Fusion's font list. Fusion.FontManager with GetFontList and ScanDir: Blackmagic's Fusion 8 Scripting Guide (pp. 98, 99, 103) and Fuse examples."""
    fu = c.api(c.app, "Resolve.Fusion")
    try:
        fm = fu.FontManager
        if scan:
            fm.ScanDir()
        fonts = fm.GetFontList()
    except (AttributeError, TypeError):
        fonts = None
    need(isinstance(fonts, dict), "NOT_SUPPORTED_IN_THIS_VERSION", "Fusion gave no font list.")
    return dict(fonts)


def google_font_files(config: Any, family: str, web: assets.Web) -> tuple[str, list[dict[str, Any]], str]:
    slug = re.sub(r"[^a-z0-9]", "", family.lower())
    for folder, lic in FONT_LICENSES.items():
        try:
            assets.Limits(config).take("github")
            rows = web.get_json(
                f"https://api.github.com/repos/google/fonts/contents/{folder}/{slug}", GITHUB, {"Accept": "application/vnd.github+json"}
            )
        except ResolveError:
            continue
        if isinstance(rows, list):
            return lic, rows, f"https://github.com/google/fonts/tree/main/{folder}/{slug}"
    raise ResolveError("NOT_FOUND", f"There is no family '{family}' in google/fonts.", "Check the spelling on https://fonts.google.com.")


@tool("ingest", destructive=True, timeout=300)
async def install_font(
    a: AsyncCtx,
    family: Annotated[str, Field(description="A Google Fonts family, e.g. 'Archivo Black'")],
    action: Literal["install", "check", "uninstall"] = "install",
    styles: Annotated[
        list[str], Field(description="install: file names to take, e.g. ['Regular', 'Bold']; empty = all static styles (8 at most)")
    ] = [],  # noqa: B006
) -> dict[str, Any]:
    """Install a free font from Google Fonts (google/fonts on GitHub) for this Windows user, so titles in Resolve can use it. The licence
    comes from the folder (OFL, Apache, UFL) and is saved with the font. Only static TTF files are taken. check: is it in Fusion's font
    list? Resolve may need a restart first. uninstall removes what was installed here. Needs the user's agreement."""
    ledger = Ledger(a.config)
    if action == "check":
        fonts = await a.run(lambda c: fusion_fonts(c, scan=True))
        got = fonts.get(family)
        return {"family": family, "in_fusion": bool(got), "styles": got or {}, "next": None if got else
                "Restart Resolve and check again. If it is still missing, Resolve may need the font for all users: ask the user (needs an administrator)."}  # fmt: skip
    mine = [r for r in ledger.assets() if r.get("kind") == "font" and (r.get("family") or "").lower() == family.lower()]
    if action == "uninstall":
        need(mine, "NOT_FOUND", f"'{family}' was not installed by this server.", "Remove other fonts in Windows Settings > Fonts.")
        await a.run(lambda c: c.ask("remove a font of this Windows user", family=family, files=[r["file"] for r in mine]), write=True)
        for r in mine:
            remove_font(Path(r["file"]))
            ledger.update(r["asset_id"], removed=time.strftime("%Y-%m-%dT%H:%M:%S"))
        return {"removed": [r["file"] for r in mine]}
    need(a.config.enable_network, "FEATURE_DISABLED", "The network is off.", f"Set {assets.PREFIX}ENABLE_NETWORK=1.")
    lic, rows, page = await asyncio.to_thread(google_font_files, a.config, family, assets.WEB)
    ttf = [r for r in rows if r.get("name", "").lower().endswith(".ttf")]
    static = [r for r in ttf if "[" not in r["name"]]
    need(static, "NOT_SUPPORTED_IN_THIS_VERSION", f"'{family}' is only there as a variable font ({[r['name'] for r in ttf][:3]}).",
         "Fusion may show only one weight of a variable font: choose a family with static files, or install it by hand from fonts.google.com.")  # fmt: skip
    if styles:
        static = [r for r in static if any(s.lower().replace(" ", "") in r["name"].lower() for s in styles)]
        need(static, "NOT_FOUND", f"No file of '{family}' matches {styles}.")
    static = static[:8]
    licence_file = next((r for r in rows if r.get("name") in ("OFL.txt", "LICENSE.txt", "UFL.txt")), None)
    await a.run(
        lambda c: c.ask("install a font for this Windows user", family=family, license=lic, files=[r["name"] for r in static], from_=page), write=True
    )
    folder = a.config.data_subdir("fonts") / safe_name(family)
    snap = ""
    if licence_file:
        lp = await asyncio.to_thread(assets.WEB.download, licence_file["download_url"], folder / licence_file["name"], GITHUB)
        snap = assets.sha256(lp)
    meta = next((r for r in rows if r.get("name") == "METADATA.pb"), None)
    designer = ""
    if meta:
        mp = await asyncio.to_thread(assets.WEB.download, meta["download_url"], folder / "METADATA.pb", GITHUB)
        designer = ", ".join(re.findall(r'designer: "([^"]+)"', mp.read_text(encoding="utf-8", errors="replace")))
    done = []
    for r in static:
        src = await asyncio.to_thread(assets.WEB.download, r["download_url"], folder / r["name"], GITHUB)
        names = font_names(src)
        need(not names["variable"], "NOT_SUPPORTED_IN_THIS_VERSION", f"{r['name']} is a variable font.")
        dest = await asyncio.to_thread(put_font, src)
        rec = ledger.add(Ledger.record(file=str(dest), original=str(src), kind="font", provider="google-fonts", provider_asset_id=r["name"], family=names["family"] or family,
                                       style=names["style"], author=designer, source_url=page, license=lic, license_snapshot_sha256=snap or None, title=names["full"]))  # fmt: skip
        done.append({"file": str(dest), "name": names["full"], "asset_id": rec["asset_id"]})
    fonts = await a.run(lambda c: fusion_fonts(c, scan=True))
    seen = family in fonts
    return {
        "installed": done, "license": lic, "license_file": str(folder / licence_file["name"]) if licence_file else None, "designer": designer,
        "in_fusion": {"status": "verified" if seen else "unverifiable", "styles": fonts.get(family) or {}},
        "next": None if seen else "Restart Resolve, then install_font action='check'. If it is still missing, ask the user about an install for all users.",
    }  # fmt: skip


# ------------------------------------------------------------------------------------ LUTs
def cube_facts(path: Path) -> dict[str, Any]:
    """The header and the number of rows of a .cube file must agree."""
    title, size, kind, rows, domain = "", 0, "", 0, []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        word = s.split()[0].upper()
        if word == "TITLE":
            title = s[5:].strip().strip('"')
        elif word in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
            kind, size = ("3D" if "3D" in word else "1D"), int(s.split()[1])
        elif word in ("DOMAIN_MIN", "DOMAIN_MAX", "LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
            domain.append(s)
        else:
            parts = s.split()
            need(len(parts) == 3, "BAD_ARGUMENTS", f"A row of {path.name} does not have three numbers: '{s[:40]}'.")
            need(all(abs(float(x)) < 1e6 for x in parts), "BAD_ARGUMENTS", f"A row of {path.name} has a number that is too large.")
            rows += 1
    need(kind, "BAD_ARGUMENTS", f"{path.name} has no LUT_3D_SIZE or LUT_1D_SIZE line.")
    want = size**3 if kind == "3D" else size
    need(rows == want, "BAD_ARGUMENTS", f"{path.name} says {kind} size {size} ({want} rows) but has {rows} rows.")
    return {"title": title, "kind": kind, "size": size, "rows": rows, "domain": domain}


@tool("ingest", destructive=True, timeout=120)
def install_lut(
    c: Ctx,
    path: Annotated[str, Field(description="A .cube or .dctl file")] = "",
    url: Annotated[str, Field(description="Or an https address of one (needs ENABLE_NETWORK=1)")] = "",
    input_space: Annotated[str, Field(description="Colour space it expects, e.g. 'S-Log3/S-Gamut3.Cine'")] = "",
    output_space: Annotated[str, Field(description="Colour space it gives, e.g. 'Rec.709 Gamma 2.4'")] = "",
    license: Literal["own", "client", "licensed", "permission", "cc0", "cc-by", "cc-by-sa", "cc-by-nc", "public-domain"] = "own",
    author: str = "",
    source_url: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Install a LUT (.cube) or DCTL into a folder of its own inside Resolve's LUT folder, after checking it: the .cube header must match its
    rows, a DCTL must pass Resolve's check. Refreshes Resolve's LUT list and writes the ledger with the colour spaces in and out. Use it
    with set_grade lut=... Needs the user's agreement."""
    from .color import luts

    need(path or url, "BAD_ARGUMENTS", "Give path or url.")
    if url:
        need(c.rt.config.enable_network, "FEATURE_DISABLED", "The network is off.", f"Set {assets.PREFIX}ENABLE_NETWORK=1.")
        address = mediatools.web_address(url)
        name = Path(parse.urlsplit(address).path).name or "download.cube"
        need(name.lower().endswith((".cube", ".dctl")), "BAD_ARGUMENTS", "The address must end in .cube or .dctl.")
        c.changing("download a LUT", url=address)
        src = assets.WEB.download(address, c.rt.config.data_subdir("cache") / "luts" / name, (parse.urlsplit(address).hostname or "",))
        source_url = source_url or address
    else:
        src = Path(path).expanduser()
        need(src.is_file(), "NOT_FOUND", f"There is no file {path}.")
    facts = cube_facts(src) if src.suffix.lower() == ".cube" else {"kind": "DCTL"}
    need(src.suffix.lower() in (".cube", ".dctl"), "BAD_ARGUMENTS", "Only .cube and .dctl files are installed here; use luts for other kinds.")
    out = luts(c, "install", path=str(src), confirm=confirm)
    dest = Path(out["installed"])
    same = dest.is_file() and assets.sha256(dest) == assets.sha256(src)
    rec = Ledger(c.rt.config).add(Ledger.record(file=str(dest), original=str(src), kind="lut", provider="own" if not url else parse.urlsplit(url).hostname, author=author,
                                                source_url=source_url, license=license, title=facts.get("title") or src.stem, lut={**facts, "input_space": input_space, "output_space": output_space}))  # fmt: skip
    return {
        **out,
        "checked": facts,
        "copy": {"status": "verified" if same else "mismatch"},
        "asset_id": rec["asset_id"],
        "input_space": input_space or "not given",
        "output_space": output_space or "not given",
    }


# ------------------------------------------------------------------------------------ generated media
@tool("ingest", write=True, tokenless=True, timeout=3600)
async def generate_asset(
    a: AsyncCtx,
    engine: Literal["kokoro", "flux-schnell", "sd-3.5", "wan-2.2", "ace-step", "lottie", "flux-dev", "musicgen", "piper-lessac", "hunyuan-video"],
    prompt: Annotated[str, Field(description="What to make (speech: the text to speak)")] = "",
    seed: int = 0,
    seconds: Annotated[float, Field(gt=0, le=60)] = 5,
    width: Annotated[int, Field(ge=256, le=2048)] = 1360,
    height: Annotated[int, Field(ge=256, le=2048)] = 768,
    voice: str = "",
    source: Annotated[str, Field(description="lottie: the .json file")] = "",
    project_use: ProjectUse = "commercial",
    region: Annotated[str, Field(description="Where the film is made or shown, e.g. EU, UK, KR, US")] = "",
) -> dict[str, Any]:
    """Make a picture, a short video, music or speech with a local AI model (FLUX.1 schnell, Wan 2.2, ACE-Step, Kokoro), or a video with
    alpha from a Lottie file. Optional: off until the model is set up (resolve-studio-mcp-setup doctor). Models whose licence forbids the
    use are refused (FLUX.1 dev, MusicGen, lessac Piper voices; HunyuanVideo in the EU, UK and South Korea); unclear ones need the user's
    yes. The file goes into the ledger as AI-made with model, seed and prompt; bring it in with asset_import id=a_..."""
    from .. import generators

    m = assets.MODELS[engine]
    v = judge({"license": "ai-generated", "ai": {"model_id": engine}}, project_use, region)
    need(v.level != "blocked", "LICENSE_BLOCKED", "; ".join(v.reasons), "Use another model: FLUX.1 schnell, Wan 2.2 or Kokoro are Apache-2.0.")
    need(prompt or source, "BAD_ARGUMENTS", "Give prompt (or source for lottie).")
    need(
        engine in generators.ENGINES,
        "DEPENDENCY_MISSING",
        f"There is no runner for {m['name']} here.",
        "Use FLUX.1 schnell, Wan 2.2, ACE-Step or Kokoro.",
    )
    confirmed = False
    if v.level == "review":
        answer, words = (
            await a.ask_person(f"{m['name']}: {m.get('why')}\n\nMay it be used for this {project_use} project?") if a.ask_person else ("cannot", "")
        )
        need(
            answer == "yes",
            "NOT_APPROVED",
            f"The user did not confirm the licence of {m['name']} ({words or answer}).",
            "Use a model with a clear licence.",
        )
        confirmed = True
    if engine == "lottie":
        src = Path(source).expanduser()
        need(src.is_file() and src.suffix.lower() == ".json", "NOT_FOUND", f"There is no Lottie file {source}.")
    folder = a.config.subdir("media") / "generated"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{engine}_{seed}_{hashlib.sha256((prompt or source).encode()).hexdigest()[:8]}{generators.ENGINES[engine]['ext']}"
    args = {"prompt": prompt, "seed": seed, "seconds": seconds, "width": width, "height": height, "voice": voice, "source": source, "out": str(out)}
    got = await asyncio.to_thread(generators.run, a.config, engine, args)
    path = Path(got.get("file") or out)
    need(path.is_file(), "CALL_FAILED", f"{engine} made no file.")
    ai = {"model": m["name"], "model_id": engine, "model_license": m["license"], "version": got.get("version"), "seed": seed, "prompt": prompt[:2000],
          "tool": "generate_asset", "user_confirmed": confirmed or None}  # fmt: skip
    rec = Ledger(a.config).add(Ledger.record(file=str(path), kind=assets.kind_of(path), provider="ai", license="ai-generated", title=(prompt or Path(source).stem)[:60], ai=ai,
                                             render={"engine": engine, "engine_version": got.get("version"), "fps": got.get("fps"), "alpha": bool(got.get("alpha"))}))  # fmt: skip
    return {"file": str(path), "asset_id": rec["asset_id"], "model": m["name"], "license": m["license"], **v.as_dict(),
            "next": f"asset_import id='{rec['asset_id']}' brings it into Resolve. Mark realistic AI content when you upload."}  # fmt: skip
