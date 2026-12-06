"""Stock, installed and generated assets: the licence ledger (version 2), the licence rules, the providers, their rate limits and the
secret store. Nothing here talks to Resolve; the tools in toolsets/assets.py do that."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib import parse, request

from .config import PREFIX, Config
from .errors import ResolveError, need

APP = "resolve_studio_mcp"  # utm_source for Unsplash, and the name of the secrets
RESTRICTIONS = ("no_standalone_resale", "no_ai_training", "no_trademark", "content_id_registered", "platform_youtube_only", "rights_not_held")

# ------------------------------------------------------------------------------------ licence rules
# commercial: True | False | "check" (the terms are unclear: a person must look). Checked on 2026-12-04 against the pages in "url".
LICENSES: dict[str, dict[str, Any]] = {
    "own": {"commercial": True, "credit": False},
    "client": {"commercial": True, "credit": False},
    # a file the user has but holds no rights to (a commercial film song for a private test): never for publishing
    "unlicensed": {
        "commercial": False,
        "credit": True,
        "restrictions": ["rights_not_held"],
        "warning": "Rights are not held: a private test only. Do not post it; platforms mute or block such music.",
    },
    "licensed": {
        "commercial": True,
        "credit": False,
        "proof": True,
        "warning": "Keep the invoice or licence text: it may limit platforms, time or countries.",
    },
    "permission": {"commercial": True, "credit": True, "proof": True, "warning": "Keep the written permission."},
    "cc0": {"commercial": True, "credit": False, "url": "https://creativecommons.org/publicdomain/zero/1.0/"},
    "public-domain": {"commercial": True, "credit": False},
    "cc-by": {"commercial": True, "credit": True, "url": "https://creativecommons.org/licenses/by/4.0/"},
    "cc-by-sa": {
        "commercial": True,
        "credit": True,
        "share_alike": True,
        "url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "warning": "Share-alike: your video may have to carry the same licence.",
    },  # fmt: skip
    "cc-by-nc": {"commercial": False, "credit": True, "url": "https://creativecommons.org/licenses/by-nc/4.0/"},
    "pexels": {
        "commercial": True,
        "credit": False,
        "restrictions": ["no_standalone_resale", "no_trademark"],
        "url": "https://www.pexels.com/license/",
        "warning": "Do not sell it unchanged, and do not suggest that people or brands in it support you.",
    },  # fmt: skip
    "pixabay": {
        "commercial": True,
        "credit": False,
        "restrictions": ["no_standalone_resale", "no_trademark"],
        "url": "https://pixabay.com/service/license-summary/",
        "warning": "Do not sell it unchanged. People, brands and music in it may need extra permission.",
    },  # fmt: skip
    "unsplash": {
        "commercial": True,
        "credit": True,
        "restrictions": ["no_standalone_resale"],
        "url": "https://unsplash.com/license",
        "warning": "Do not sell it unchanged or use it to build a similar photo service.",
    },  # fmt: skip
    # Coverr's licence (last updated 4 Nov 2026, read 2026-12-04) has a part on the API: every API tier may be used commercially, also in
    # video editors; free (Demo) keys must credit Coverr; a download ping is a condition; nothing may train AI. An older, undated line of the
    # API docs still says the free access is not for commercial use: the newer, dated licence is followed, and the clip keeps a credit.
    "coverr": {
        "commercial": True,
        "credit": True,
        "restrictions": ["no_standalone_resale", "no_ai_training"],
        "url": "https://coverr.co/license",
        "warning": "Credit Coverr (needed with a free key). Do not sell the clip unchanged, and never use it to train or test AI. AI-made Coverr clips are marked.",
    },  # fmt: skip
    "ofl": {"commercial": True, "credit": False, "restrictions": ["no_standalone_resale"], "url": "https://openfontlicense.org/"},
    "apache-2.0": {"commercial": True, "credit": False, "url": "https://www.apache.org/licenses/LICENSE-2.0"},
    "ufl": {"commercial": True, "credit": False, "url": "https://ubuntu.com/legal/font-licence"},
    "ai-generated": {"commercial": True, "credit": False},  # the model's own licence is checked separately (MODELS)
}
NONCOMMERCIAL = {k for k, v in LICENSES.items() if v["commercial"] is False}

# Models of the optional generators. "check": the user must say yes first (why says what to check).
MODELS: dict[str, dict[str, Any]] = {
    "resolve-speech": {"kind": "speech", "license": "DaVinci Resolve Studio licence", "commercial": True, "name": "Resolve AI Speech Generator"},
    "kokoro": {
        "kind": "speech",
        "license": "Apache-2.0",
        "commercial": True,
        "name": "Kokoro-82M",
        "url": "https://huggingface.co/hexgrad/Kokoro-82M",
    },
    "flux-schnell": {
        "kind": "image",
        "license": "Apache-2.0",
        "commercial": True,
        "name": "FLUX.1 [schnell]",
        "url": "https://huggingface.co/black-forest-labs/FLUX.1-schnell",
    },
    "flux-dev": {
        "kind": "image",
        "license": "FLUX.1 [dev] Non-Commercial License",
        "commercial": False,
        "name": "FLUX.1 [dev]",
        "why": "Its weights are for non-commercial use: never for production.",
    },  # fmt: skip
    "sd-3.5": {
        "kind": "image",
        "license": "Stability AI Community License",
        "commercial": "check",
        "name": "Stable Diffusion 3.5",
        "why": "Free only for people and companies with less than 1 million US dollars revenue a year: the user must confirm this.",
    },  # fmt: skip
    "wan-2.2": {
        "kind": "video",
        "license": "Apache-2.0",
        "commercial": True,
        "name": "Wan 2.2",
        "url": "https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B",
    },
    "hunyuan-video": {
        "kind": "video",
        "license": "Tencent Hunyuan Community License",
        "commercial": "check",
        "name": "HunyuanVideo",
        "not_in": ["EU", "UK", "KR"],
        "why": "The licence does not apply in the EU, the UK and South Korea.",
    },  # fmt: skip
    "ace-step": {
        "kind": "music",
        "license": "Apache-2.0 (code)",
        "commercial": "check",
        "name": "ACE-Step",
        "why": "Read the licence of the weights you downloaded before a paid job; the code licence does not cover them.",
    },  # fmt: skip
    "musicgen": {
        "kind": "music",
        "license": "CC-BY-NC-4.0 (weights)",
        "commercial": False,
        "name": "MusicGen",
        "why": "The weights are non-commercial.",
    },
    "piper-lessac": {
        "kind": "speech",
        "license": "lessac data set terms",
        "commercial": False,
        "name": "Piper voices made from lessac",
        "why": "The lessac recordings are not licensed for commercial use.",
    },  # fmt: skip
    # Resolve 21.2.0.6 imports a Lottie .json as a "Geometry" clip without frames (measured), so it is rendered to ProRes 4444 first.
    "lottie": {"kind": "motion", "license": "the licence of the .json file", "commercial": True, "name": "Lottie animation"},
}


VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".mxf", ".m4v"}
AUDIO = {".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff", ".m4a"}
PHOTO = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".exr", ".dpx"}


def kind_of(path: Path) -> str:
    s = path.suffix.lower()
    return (
        "video"
        if s in VIDEO
        else "audio"
        if s in AUDIO
        else "photo"
        if s in PHOTO
        else "font"
        if s in (".ttf", ".otf")
        else "lut"
        if s in (".cube", ".dctl")
        else "other"
    )


def rule(kind: str) -> dict[str, Any]:
    return need(LICENSES.get(kind), "BAD_ARGUMENTS", f"'{kind}' is not a known licence.", f"Use one of: {', '.join(LICENSES)}.")


def cc_kind(text: str) -> str:
    """Our name for a Creative Commons text or address (Freesound, YouTube)."""
    t = text.lower().replace(" ", "")
    if "zero" in t or "cc0" in t or "creativecommons0" in t or "publicdomain" in t:
        return "cc0"
    if "noncommercial" in t or "by-nc" in t or "sampling" in t:
        return "cc-by-nc"
    return "cc-by-sa" if "by-sa" in t or "sharealike" in t else "cc-by"


@dataclass
class Verdict:
    """What the licence allows for one use: ok, credit (allowed with a credit), review (a person must look) or blocked."""

    level: str
    reasons: list[str] = field(default_factory=list)

    @property
    def color(self) -> str:
        # Resolve's clip colours (DaVinciResolveScript.pyi, ClipColor) have no red: Orange is the closest.
        return {"ok": "Green", "credit": "Yellow", "review": "Orange", "blocked": "Orange"}[self.level]

    def as_dict(self) -> dict[str, Any]:
        return {"verdict": self.level, "clip_color": self.color, "reasons": self.reasons}


def judge(record: dict[str, Any], project_use: str = "commercial", region: str = "") -> Verdict:
    """The licence gate for one record and one use of the project."""
    r = rule(record.get("license") or "own")
    reasons: list[str] = []
    level = "ok"
    commercial = project_use == "commercial"
    allowed = record.get("commercial_use", r["commercial"])
    if commercial and allowed is False:
        return Verdict("blocked", [f"{record.get('license')} does not allow commercial use."])
    ai = record.get("ai") or {}
    model = MODELS.get(ai.get("model_id") or "")
    if model:
        if commercial and model["commercial"] is False:
            return Verdict("blocked", [f"{model['name']}: {model.get('why') or 'not for commercial use'}"])
        if region and region.upper() in model.get("not_in", []):
            return Verdict("blocked", [f"{model['name']}: {model.get('why')}"])
        if model["commercial"] == "check" and not ai.get("user_confirmed"):
            level, reasons = "review", [*reasons, f"{model['name']}: {model.get('why')}"]
    if commercial and allowed == "check":
        level, reasons = "review", [*reasons, r.get("warning", "The terms are unclear for commercial use.")]
    if r.get("proof") and not (record.get("proof_file") and Path(record["proof_file"]).is_file()):
        level, reasons = "review", [*reasons, "There is no proof file (licence, invoice or written permission)."]
    if "rights_not_held" in (record.get("restrictions") or []):
        level, reasons = "review", [*reasons, r.get("warning") or "Rights are not held: a private test only."]
    if "content_id_registered" in (record.get("restrictions") or []):
        level, reasons = "review", [*reasons, "Registered with Content ID: platforms may claim the video."]
    if level == "ok" and (record.get("credit_needed") or r["credit"]):
        level, reasons = "credit", ["Needs a credit: it goes into CREDITS.txt at delivery."]
    return Verdict(level, reasons)


# ------------------------------------------------------------------------------------ the ledger, version 2
FIELDS = (
    "asset_id", "kind", "file", "sha256", "bytes", "source_url", "provider", "provider_asset_id", "author", "author_url", "license", "license_url",
    "license_snapshot_sha256", "retrieved_at", "commercial_use", "credit_needed", "attribution", "share_alike", "restrictions", "plan_at_download",
    "credit_code", "consent_file", "proof_file", "ai", "render", "resolve", "used_in", "project",
)  # fmt: skip


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def snapshot_hash(kind: str) -> str:
    """The hash of the licence rule this server used (its text, its address and its date), so a later change can be seen."""
    return hashlib.sha256(json.dumps({"license": kind, **LICENSES.get(kind, {})}, sort_keys=True).encode()).hexdigest()


class Ledger:
    """ledger.json in the media folder: one record per file, where it comes from, what the licence allows, and where it is used."""

    _lock = threading.Lock()

    def __init__(self, config: Config) -> None:
        self.path = config.output_dir / "media" / "ledger.json"

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {"version": 2, "assets": [], "projects": {}}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if isinstance(data, list):  # version 1: a list of rows
            data = self._migrate(data)
        return data

    def _migrate(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        self.path.with_name("ledger.v1.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        assets = []
        for r in rows:
            kind = r.get("license") or "own"
            assets.append(
                self.record(
                    file=r.get("file", ""),
                    license=kind,
                    source_url=r.get("source_url", ""),
                    author=r.get("author", ""),
                    attribution=r.get("attribution", ""),
                    sha256=r.get("sha256", ""),
                    retrieved_at=r.get("added", ""),
                    title=r.get("title", ""),
                    migrated_from=1,
                )  # fmt: skip
            )
        data = {"version": 2, "assets": assets, "projects": {}}
        self._write(data)
        return data

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def record(**values: Any) -> dict[str, Any]:
        """A full record with every field of version 2; unknown keys are kept."""
        kind = values.get("license") or "own"
        r = rule(kind)
        file = Path(values["file"]) if values.get("file") else None
        out: dict[str, Any] = {k: None for k in FIELDS}
        out.update(
            asset_id="a_" + uuid.uuid4().hex[:12],
            kind="other",
            bytes=file.stat().st_size if file and file.is_file() else None,
            sha256=sha256(file) if file and file.is_file() else "",
            license_url=r.get("url", ""),
            license_snapshot_sha256=snapshot_hash(kind),
            retrieved_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            commercial_use=r["commercial"],
            credit_needed=r["credit"],
            share_alike=bool(r.get("share_alike")),
            restrictions=list(r.get("restrictions", [])),
            used_in=[],
            ai=None,
            render=None,
            resolve=None,
        )
        out.update({k: v for k, v in values.items() if v is not None and v != ""})
        if file:
            out["file"] = str(file)
        if out["credit_needed"] and not out.get("attribution"):
            out["attribution"] = credit_line(out)
        out["credit_code"] = out.get("credit_code") or "C" + hashlib.sha256((out["sha256"] or out["asset_id"]).encode()).hexdigest()[:6].upper()
        bad = [x for x in out["restrictions"] if x not in RESTRICTIONS]
        need(not bad, "BAD_ARGUMENTS", f"Unknown restrictions: {bad}.", f"Use: {', '.join(RESTRICTIONS)}.")
        return out

    def assets(self) -> list[dict[str, Any]]:
        return list(self.load()["assets"])

    def add(self, record: dict[str, Any]) -> dict[str, Any]:
        """Add or replace (same file, or same hash and source) one record."""
        with self._lock:
            data = self.load()
            same = [
                a for a in data["assets"]
                if (record.get("file") and a.get("file") == record["file"]) or (record.get("sha256") and a.get("sha256") == record["sha256"] and a.get("source_url") == record.get("source_url"))
            ]  # fmt: skip
            if same:
                record = {**record, "asset_id": same[0]["asset_id"], "used_in": same[0].get("used_in") or record.get("used_in") or []}
            data["assets"] = [a for a in data["assets"] if a not in same] + [record]
            self._write(data)
        return record

    def update(self, asset_id: str, **values: Any) -> dict[str, Any]:
        with self._lock:
            data = self.load()
            for a in data["assets"]:
                if a["asset_id"] == asset_id:
                    a.update(values)
                    self._write(data)
                    return a
        raise ResolveError("NOT_FOUND", f"There is no asset {asset_id} in the ledger.")

    def get(self, asset_id: str) -> dict[str, Any]:
        found = next((a for a in self.assets() if a["asset_id"] == asset_id), None)
        return need(found, "NOT_FOUND", f"There is no asset {asset_id} in the ledger.", "List them with asset_credits action=list.")

    def find(self, *, file: str = "", media_id: str = "", source_url: str = "") -> dict[str, Any] | None:
        norm = os.path.normcase(os.path.abspath(file)) if file else ""
        for a in reversed(self.assets()):
            if media_id and (a.get("resolve") or {}).get("media_pool_id") == media_id:
                return a
            if norm and a.get("file") and os.path.normcase(os.path.abspath(a["file"])) == norm:
                return a
            if norm and a.get("original") and os.path.normcase(os.path.abspath(a["original"])) == norm:
                return a
            if source_url and a.get("source_url") == source_url:
                return a
        return None

    def project_use(self, project: str) -> str:
        """commercial (the default, the safe one) or personal."""
        return str(self.load().get("projects", {}).get(project, "commercial"))

    def set_project_use(self, project: str, use: str) -> None:
        with self._lock:
            data = self.load()
            data.setdefault("projects", {})[project] = use
            self._write(data)


def credit_line(r: dict[str, Any]) -> str:
    title = r.get("title") or Path(r.get("file") or "file").stem
    who = r.get("author") or r.get("provider") or "unknown author"
    where = r.get("source_url") or ""
    lic = r.get("license", "")
    if r.get("provider") == "unsplash":
        u = r.get("author_url") or "https://unsplash.com"
        return f"Photo by {who} ({u}?utm_source={APP}&utm_medium=referral) on Unsplash (https://unsplash.com/?utm_source={APP}&utm_medium=referral)"
    if r.get("provider") == "coverr":
        return f'"{title}", video from Coverr (https://coverr.co)'
    return f'"{title}" by {who}' + (f" ({where})" if where else "") + (f", {lic.upper()}" if lic.startswith("cc") else f", {lic}" if lic else "")


PROVIDER_CREDIT = {
    "pexels": "Videos and photos provided by Pexels (https://www.pexels.com)",
    "pixabay": "Images and videos from Pixabay (https://pixabay.com)",
    "freesound": "Sounds from Freesound (https://freesound.org)",
    "coverr": "Videos from Coverr (https://coverr.co)",
    "unsplash": f"Photos from Unsplash (https://unsplash.com/?utm_source={APP}&utm_medium=referral)",
}


def credits_text(records: list[dict[str, Any]]) -> str:
    lines = ["CREDITS", ""]
    needed = [r for r in records if r.get("credit_needed") or LICENSES.get(r.get("license") or "", {}).get("credit")]
    lines += [f"{r['attribution'] or credit_line(r)}  [{r.get('credit_code')}]" for r in needed]
    providers = sorted({r["provider"] for r in records if r.get("provider") in PROVIDER_CREDIT})
    if providers:
        lines += ["", *[PROVIDER_CREDIT[p] for p in providers]]
    ai = [r for r in records if r.get("ai")]
    if ai:
        lines += ["", "Made with AI: " + ", ".join(sorted({(r["ai"] or {}).get("model") or "a model" for r in ai}))]
    return "\n".join(lines) + "\n"


def report_text(records: list[dict[str, Any]], project_use: str) -> str:
    rows = ["# Licence report", "", f"Use of the project: {project_use}. Made {time.strftime('%Y-%m-%d %H:%M')}.", "",
            "| Asset | File | Licence | Commercial | Credit | Verdict | Why |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in records:
        v = judge(r, project_use)
        rows.append(
            f"| {r['asset_id']} | {Path(r.get('file') or '').name} | {r.get('license')} | {r.get('commercial_use')} | {r.get('credit_needed')} | {v.level} | {'; '.join(v.reasons)} |"
        )
    if any(r.get("ai") for r in records):
        rows += ["", "Some assets were made with AI. YouTube, TikTok, Instagram and others ask you to mark realistic AI content when you upload."]
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------------------------ rate limits, shared by all calls
LIMITS: dict[str, list[tuple[int, int]]] = {  # provider -> [(seconds, most requests in that time)]
    "pexels": [(3600, 200), (30 * 86400, 20000)],
    "pixabay": [(60, 100)],
    "freesound": [(60, 60), (86400, 2000)],
    "coverr": [(3600, 50), (30 * 86400, 1000)],
    "unsplash": [(3600, 50)],
    "github": [(3600, 50)],
}
DOWNLOADS_PER_DAY = 50  # never bulk-download a library


class Limits:
    _lock = threading.Lock()

    def __init__(self, config: Config, clock: Callable[[], float] = time.time) -> None:
        self.path = config.data_subdir("cache") / "rate_limits.json"
        self.clock = clock

    def take(self, provider: str, what: str = "request") -> None:
        now = self.clock()
        rules = LIMITS.get(provider, []) if what == "request" else [(86400, DOWNLOADS_PER_DAY)]
        key = f"{provider}:{what}"
        with self._lock:
            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            longest = max((s for s, _ in rules), default=0)
            seen = [t for t in data.get(key, []) if now - t < longest]
            for seconds, most in rules:
                recent = [t for t in seen if now - t < seconds]
                if len(recent) >= most:
                    wait = int(seconds - (now - min(recent))) + 1
                    raise ResolveError(
                        "RATE_LIMITED",
                        f"{provider}: {most} {'downloads' if what != 'request' else 'requests'} in {seconds // 60} minutes is the limit.",
                        f"Wait {wait} seconds, or use the files you have.",
                        wait_seconds=wait,
                    )
            data[key] = [*seen, now]
            self.path.write_text(json.dumps(data), encoding="utf-8")


# ------------------------------------------------------------------------------------ secrets (Windows: the Credential Manager)
class Secrets:
    """Keeps refresh tokens out of files. Windows: Credential Manager of the user. Elsewhere: a file only the user can read."""

    memory: dict[str, str] | None = None  # tests put a dict here

    def __init__(self, config: Config) -> None:
        self.file = config.data_dir / "secrets.json"

    def _target(self, name: str) -> str:
        return f"{APP}/{name}"

    def put(self, name: str, value: str) -> None:
        if self.memory is not None:
            self.memory[name] = value
        elif platform.system() == "Windows":
            _cred_write(self._target(name), value)
        else:
            data = json.loads(self.file.read_text(encoding="utf-8")) if self.file.is_file() else {}
            data[name] = value
            self.file.write_text(json.dumps(data), encoding="utf-8")
            self.file.chmod(0o600)

    def get(self, name: str) -> str:
        if self.memory is not None:
            return self.memory.get(name, "")
        if platform.system() == "Windows":
            return _cred_read(self._target(name))
        data = json.loads(self.file.read_text(encoding="utf-8")) if self.file.is_file() else {}
        return str(data.get(name, ""))

    def delete(self, name: str) -> None:
        if self.memory is not None:
            self.memory.pop(name, None)
        elif platform.system() == "Windows":
            ctypes.windll.advapi32.CredDeleteW(self._target(name), 1, 0)  # type: ignore[attr-defined]
        elif self.file.is_file():
            data = json.loads(self.file.read_text(encoding="utf-8"))
            data.pop(name, None)
            self.file.write_text(json.dumps(data), encoding="utf-8")


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [  # noqa: RUF012
        ("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p), ("Comment", ctypes.c_wchar_p),
        ("LastWritten", ctypes.c_uint64), ("CredentialBlobSize", ctypes.c_uint32), ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
        ("Persist", ctypes.c_uint32), ("AttributeCount", ctypes.c_uint32), ("Attributes", ctypes.c_void_p), ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    ]  # fmt: skip


def _cred_write(target: str, value: str) -> None:
    blob = value.encode("utf-8")
    cred = _CREDENTIAL()
    cred.Type, cred.TargetName, cred.Persist, cred.UserName = 1, target, 2, APP  # generic, local machine
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(ctypes.create_string_buffer(blob, len(blob)), ctypes.POINTER(ctypes.c_char))
    ok = ctypes.windll.advapi32.CredWriteW(ctypes.byref(cred), 0)  # type: ignore[attr-defined]
    need(ok, "CALL_FAILED", "The token could not be kept in the Windows Credential Manager.", "Try again.")


def _cred_read(target: str) -> str:
    p = ctypes.POINTER(_CREDENTIAL)()
    if not ctypes.windll.advapi32.CredReadW(target, 1, 0, ctypes.byref(p)):  # type: ignore[attr-defined]
        return ""
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode("utf-8")
    finally:
        ctypes.windll.advapi32.CredFree(p)  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------ the web (tests put their own HTTP here)
class Web:
    """GET json, POST a form and download, only to the hosts of one provider (mediatools.open_url checks them)."""

    def get_json(self, url: str, hosts: tuple[str, ...], headers: dict[str, str] | None = None) -> Any:
        from .mediatools import open_url

        with open_url(url, hosts, headers) as r:
            return json.loads(r.read().decode("utf-8"))

    def post_form(self, url: str, hosts: tuple[str, ...], form: dict[str, str]) -> Any:
        from .mediatools import SameHosts, check_host

        check_host(url, hosts)
        req = request.Request(url, data=parse.urlencode(form).encode(), headers={"User-Agent": APP}, method="POST")
        try:
            with request.build_opener(SameHosts(hosts)).open(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except OSError as exc:
            raise ResolveError(
                "CALL_FAILED", f"{parse.urlsplit(url).hostname} answered: {getattr(exc, 'code', exc)}", "Check the code and try again."
            ) from None

    def ping(self, url: str, hosts: tuple[str, ...], headers: dict[str, str]) -> bool:
        """PATCH without a body (Coverr counts a real download this way). True if the server said yes."""
        from .mediatools import SameHosts, check_host

        check_host(url, hosts)
        req = request.Request(url, data=b"", headers={"User-Agent": APP, **headers}, method="PATCH")
        try:
            with request.build_opener(SameHosts(hosts)).open(req, timeout=20) as r:
                return 200 <= r.status < 300
        except OSError:
            return False

    def download(self, url: str, dest: Path, hosts: tuple[str, ...], headers: dict[str, str] | None = None) -> Path:
        from .mediatools import download

        dest.parent.mkdir(parents=True, exist_ok=True)
        return download(url, dest, hosts, headers)


WEB = Web()


# ------------------------------------------------------------------------------------ providers
@dataclass(frozen=True)
class Provider:
    name: str
    kinds: tuple[str, ...]
    hosts: tuple[str, ...]
    license: str
    key_hint: str
    opt_in: bool = False


PROVIDERS: dict[str, Provider] = {
    "pexels": Provider(
        "pexels",
        ("video", "photo"),
        ("pexels.com", "api.pexels.com", "images.pexels.com", "videos.pexels.com", "player.vimeo.com", "vimeo.com"),
        "pexels",
        "https://www.pexels.com/api/",
    ),  # fmt: skip
    "pixabay": Provider(
        "pixabay", ("video", "photo"), ("pixabay.com", "cdn.pixabay.com", "i.vimeocdn.com"), "pixabay", "https://pixabay.com/api/docs/"
    ),
    "freesound": Provider("freesound", ("audio",), ("freesound.org", "cdn.freesound.org"), "", "https://freesound.org/apiv2/apply/"),
    "coverr": Provider(
        "coverr", ("video",), ("api.coverr.co", "storage.coverr.co", "coverr.co", "cdn.coverr.co"), "coverr", "https://coverr.co/developers"
    ),
    "unsplash": Provider(
        "unsplash",
        ("photo",),
        ("api.unsplash.com", "images.unsplash.com", "unsplash.com"),
        "unsplash",
        "https://unsplash.com/developers",
        opt_in=True,
    ),
}


def key_of(provider: str) -> str:
    key = os.environ.get(f"{PREFIX}{provider.upper()}_KEY", "")
    need(
        bool(key) and not key.startswith("${"),
        "DEPENDENCY_MISSING",
        f"There is no key for {provider}.",
        f"Get a free key at {PROVIDERS[provider].key_hint} and set {PREFIX}{provider.upper()}_KEY.",
    )
    return key


def search(
    config: Config, provider: str, kind: str, query: str, page: int = 1, orientation: str = "", web: Web | None = None
) -> list[dict[str, Any]]:
    """Normalised hits of one provider. Answers are kept for 24 hours (Pixabay asks for this; it also saves requests)."""
    p = PROVIDERS[provider]
    need(kind in p.kinds, "BAD_ARGUMENTS", f"{provider} has no {kind}.", f"It has: {', '.join(p.kinds)}.")
    if p.opt_in:
        need(os.environ.get(f"{PREFIX}{provider.upper()}_OK") == "1", "FEATURE_DISABLED", f"{provider} is off.",
             f"Set {PREFIX}{provider.upper()}_OK=1: then the user picks each image in an approval window.")  # fmt: skip
    key = key_of(provider)
    url, headers, pick = request_for(provider, kind, query, page, orientation, key)
    cache = config.data_subdir("cache") / ("stock_" + hashlib.sha256(url.split("key=")[0].encode()).hexdigest()[:24] + ".json")
    if cache.is_file() and time.time() - cache.stat().st_mtime < 24 * 3600:
        data = json.loads(cache.read_text(encoding="utf-8"))
    else:
        Limits(config).take(provider)
        data = (web or WEB).get_json(url, p.hosts, headers)
        cache.write_text(json.dumps(data), encoding="utf-8")
    return [h for h in (shape(provider, kind, x) for x in pick(data)) if h]


def request_for(
    provider: str, kind: str, query: str, page: int, orientation: str, key: str
) -> tuple[str, dict[str, str], Callable[[Any], list[Any]]]:
    q = query[:100]
    if provider == "pexels":
        o = {"landscape": "landscape", "portrait": "portrait", "square": "square"}.get(orientation, "")
        base = "https://api.pexels.com/videos/search" if kind == "video" else "https://api.pexels.com/v1/search"
        url = f"{base}?{parse.urlencode({'query': q, 'page': page, 'per_page': 12, **({'orientation': o} if o else {})})}"
        return url, {"Authorization": key}, lambda d: d.get("videos" if kind == "video" else "photos", [])
    if provider == "pixabay":
        o = {"landscape": "horizontal", "portrait": "vertical"}.get(orientation, "")
        base = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
        extra = {"image_type": "photo"} if kind == "photo" else {}
        url = f"{base}?{parse.urlencode({'q': q, 'page': page, 'per_page': 12, 'safesearch': 'true', **extra, **({'orientation': o} if o else {})})}&key={parse.quote(key)}"
        return url, {}, lambda d: d.get("hits", [])
    if provider == "freesound":
        url = f"https://freesound.org/apiv2/search/?{parse.urlencode({'query': q, 'page': page, 'page_size': 12, 'fields': 'id,name,license,username,url,duration,previews,images'})}"
        return url, {"Authorization": f"Token {key}"}, lambda d: d.get("results", [])
    if provider == "coverr":
        extra = {"filter": "is_vertical:true"} if orientation == "portrait" else {}
        url = f"https://api.coverr.co/videos?{parse.urlencode({'query': q, 'page': max(page - 1, 0), 'page_size': 12, 'urls': 'true', **extra})}"
        return url, {"x-api-key": key}, lambda d: [h for h in d.get("hits", []) if not h.get("is_premium")]
    o = {"landscape": "landscape", "portrait": "portrait", "square": "squarish"}.get(orientation, "")
    url = f"https://api.unsplash.com/search/photos?{parse.urlencode({'query': q, 'page': page, 'per_page': 12, **({'orientation': o} if o else {})})}"
    return url, {"Authorization": f"Client-ID {key}", "Accept-Version": "v1"}, lambda d: d.get("results", [])


def shape(provider: str, kind: str, h: dict[str, Any]) -> dict[str, Any] | None:
    """One hit in our words: id, title, author, page, thumb, preview, original, size, length, licence."""
    base = {"provider": provider, "kind": kind}
    if provider == "pexels" and kind == "video":
        files = sorted((f for f in h.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")), key=lambda f: f["width"])
        if not files:
            return None
        best = next((f for f in files if f["width"] >= 1920), files[-1])
        small = next((f for f in files if f["width"] >= 640), files[0])
        user = h.get("user") or {}
        return {**base, "id": f"pexels:video:{h['id']}", "provider_asset_id": str(h["id"]), "title": _slug_title(h.get("url", "")), "author": user.get("name", ""),
                "author_url": user.get("url", ""), "page": h.get("url", ""), "thumb": h.get("image", ""), "preview": small["link"], "original": best["link"],
                "width": best["width"], "height": best.get("height"), "seconds": h.get("duration"), "fps": best.get("fps"), "license": "pexels"}  # fmt: skip
    if provider == "pexels":
        src = h.get("src") or {}
        return {**base, "id": f"pexels:photo:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("alt") or _slug_title(h.get("url", "")),
                "author": h.get("photographer", ""), "author_url": h.get("photographer_url", ""), "page": h.get("url", ""), "thumb": src.get("medium") or src.get("small", ""),
                "preview": src.get("large", ""), "original": src.get("original", ""), "width": h.get("width"), "height": h.get("height"), "license": "pexels"}  # fmt: skip
    if provider == "pixabay" and kind == "video":
        v = h.get("videos") or {}
        best = next((v[k] for k in ("large", "medium", "small") if (v.get(k) or {}).get("url")), None)
        small = next((v[k] for k in ("small", "tiny", "medium") if (v.get(k) or {}).get("url")), best)
        if not best:
            return None
        thumb = (v.get("medium") or {}).get("thumbnail") or (
            f"https://i.vimeocdn.com/video/{h['picture_id']}_295x166.jpg" if h.get("picture_id") else ""
        )
        return {**base, "id": f"pixabay:video:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("tags", ""), "author": h.get("user", ""),
                "author_url": f"https://pixabay.com/users/{h.get('user', '')}-{h.get('user_id', '')}/", "page": h.get("pageURL", ""), "thumb": thumb,
                "preview": (small or best)["url"], "original": best["url"], "width": best.get("width"), "height": best.get("height"), "seconds": h.get("duration"), "license": "pixabay"}  # fmt: skip
    if provider == "pixabay":
        return {**base, "id": f"pixabay:photo:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("tags", ""), "author": h.get("user", ""),
                "author_url": f"https://pixabay.com/users/{h.get('user', '')}-{h.get('user_id', '')}/", "page": h.get("pageURL", ""), "thumb": h.get("previewURL", ""),
                "preview": h.get("webformatURL", ""), "original": h.get("largeImageURL") or h.get("webformatURL", ""), "width": h.get("imageWidth"),
                "height": h.get("imageHeight"), "license": "pixabay", "note": "Pixabay gives 1280 pixels at most without full API access."}  # fmt: skip
    if provider == "freesound":
        pv = h.get("previews") or {}
        link = pv.get("preview-hq-mp3") or pv.get("preview-hq-ogg")
        if not link:
            return None
        return {**base, "id": f"freesound:audio:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("name", ""), "author": h.get("username", ""),
                "author_url": f"https://freesound.org/people/{h.get('username', '')}/", "page": h.get("url") or f"https://freesound.org/s/{h['id']}/",
                "thumb": (h.get("images") or {}).get("waveform_m", ""), "preview": link, "original": f"https://freesound.org/apiv2/sounds/{h['id']}/download/",
                "seconds": h.get("duration"), "license": cc_kind(str(h.get("license", ""))), "license_url": str(h.get("license", "")),
                "note": "The original file needs a Freesound login (asset_login); without it the preview (MP3) is used."}  # fmt: skip
    if provider == "coverr":
        urls = h.get("urls") or {}
        if not urls.get("mp4_download") and not urls.get("mp4"):
            return None
        return {**base, "id": f"coverr:video:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("title", ""), "author": "Coverr", "author_url": "https://coverr.co",
                "page": f"https://coverr.co/videos/{h.get('slug') or h['id']}", "thumb": h.get("thumbnail") or h.get("poster", ""), "preview": urls.get("mp4_preview") or urls.get("mp4", ""),
                "original": urls.get("mp4_download") or urls.get("mp4", ""), "width": h.get("max_width"), "height": h.get("max_height"), "seconds": h.get("duration"),
                "license": "coverr", "vertical": bool(h.get("is_vertical")), "ai_generated": bool(h.get("is_ai_generated")),
                **({"note": "Made with AI (Coverr says so). Say so where the platform asks."} if h.get("is_ai_generated") else {})}  # fmt: skip
    if provider == "unsplash":
        urls, links, user = h.get("urls") or {}, h.get("links") or {}, h.get("user") or {}
        return {**base, "id": f"unsplash:photo:{h['id']}", "provider_asset_id": str(h["id"]), "title": h.get("description") or h.get("alt_description") or "",
                "author": user.get("name", ""), "author_url": (user.get("links") or {}).get("html", ""), "page": links.get("html", ""), "thumb": urls.get("small") or urls.get("thumb", ""),
                "preview": urls.get("regular", ""), "original": urls.get("full", ""), "download_location": links.get("download_location", ""),
                "width": h.get("width"), "height": h.get("height"), "license": "unsplash"}  # fmt: skip
    return None


def _slug_title(url: str) -> str:
    last = url.rstrip("/").split("/")[-1]
    return re.sub(r"-\d+$", "", last).replace("-", " ")


# ------------------------------------------------------------------------------------ Freesound login (OAuth2)
FREESOUND_AUTHORIZE = "https://freesound.org/apiv2/oauth2/authorize/"
FREESOUND_TOKEN = "https://freesound.org/apiv2/oauth2/access_token/"


class FreesoundLogin:
    """The refresh token lives in the secret store; the access token (24 hours) only in memory."""

    access: dict[str, Any] = {}  # noqa: RUF012 - one per server process

    def __init__(self, config: Config, web: Web | None = None) -> None:
        self.config, self.web, self.secrets = config, web or WEB, Secrets(config)

    @staticmethod
    def client() -> tuple[str, str]:
        cid = os.environ.get(f"{PREFIX}FREESOUND_CLIENT_ID", "")
        need(
            cid,
            "DEPENDENCY_MISSING",
            "There is no Freesound client id.",
            f"Make an API credential at https://freesound.org/apiv2/apply/ and set {PREFIX}FREESOUND_CLIENT_ID.",
        )
        return cid, key_of("freesound")  # Freesound's client secret is the API key

    def start(self) -> str:
        cid, _ = self.client()
        return f"{FREESOUND_AUTHORIZE}?{parse.urlencode({'client_id': cid, 'response_type': 'code', 'state': uuid.uuid4().hex[:8]})}"

    def finish(self, code: str) -> dict[str, Any]:
        cid, secret = self.client()
        Limits(self.config).take("freesound")
        got = self.web.post_form(
            FREESOUND_TOKEN,
            PROVIDERS["freesound"].hosts,
            {"client_id": cid, "client_secret": secret, "grant_type": "authorization_code", "code": code.strip()},
        )
        return self._keep(got)

    def _keep(self, got: dict[str, Any]) -> dict[str, Any]:
        need(
            got.get("access_token") and got.get("refresh_token"),
            "CALL_FAILED",
            "Freesound gave no token.",
            "Start the login again; a code works only once.",
        )
        self.secrets.put("freesound_refresh", got["refresh_token"])
        FreesoundLogin.access = {"token": got["access_token"], "until": time.time() + float(got.get("expires_in", 86400)) - 60}
        return {"logged_in": True, "valid_hours": round(float(got.get("expires_in", 86400)) / 3600, 1)}

    def token(self) -> str:
        if FreesoundLogin.access.get("until", 0) > time.time():
            return str(FreesoundLogin.access["token"])
        refresh = self.secrets.get("freesound_refresh")
        need(
            refresh,
            "NOT_APPROVED",
            "Nobody is logged in to Freesound.",
            "Call asset_login provider='freesound' action='start' and let the user log in.",
        )
        cid, secret = self.client()
        Limits(self.config).take("freesound")
        self._keep(
            self.web.post_form(
                FREESOUND_TOKEN,
                PROVIDERS["freesound"].hosts,
                {"client_id": cid, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh},
            )
        )
        return str(FreesoundLogin.access["token"])

    def logout(self) -> None:
        self.secrets.delete("freesound_refresh")
        FreesoundLogin.access = {}


__all__ = ["LICENSES", "MODELS", "PROVIDERS", "Ledger", "Limits", "Secrets", "Verdict", "judge", "search", "shape"]
