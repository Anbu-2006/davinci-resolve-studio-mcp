"""Programs outside Resolve: the tools Python, ffmpeg, the ffmpeg-skill scripts, HyperFrames. Background jobs and the licence list."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib import parse, request

from .config import PREFIX, Config
from .errors import ResolveError, need
from .mediacheck import FLAGS, program

WORKER = Path(__file__).with_name("media_worker.py")
INSTALL_TOOLS = "Run: resolve-studio-mcp-setup --install-tools"
SKILL_PAGE = "https://github.com/kajisho5/ffmpeg-skill"


# ------------------------------------------------------------------------------------ programs
def tools_venv(config: Config) -> Path:
    own = os.environ.get(PREFIX + "TOOLS_VENV", "")
    return Path(own).expanduser() if own and not own.startswith("${") else config.data_dir / "tools-venv"


def tools_python(config: Config) -> str:
    venv = tools_venv(config)
    exe = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    if not exe.is_file():
        raise ResolveError("DEPENDENCY_MISSING", "The Python with the analysis packages is not installed.", INSTALL_TOOLS + ".")
    return str(exe)


def ffmpeg_skill(name: str) -> Path | None:
    """A script of kajisho5/ffmpeg-skill (MIT), if it is installed. It is called as a program and never copied."""
    own = os.environ.get(PREFIX + "FFMPEG_SKILL", "")
    roots = [Path(own).expanduser()] if own and not own.startswith("${") else []
    plugins = Path.home() / ".claude" / "plugins"
    if plugins.is_dir():
        roots += [p for p in plugins.glob("*/*") if "ffmpeg-skill" in p.name] + [p for p in plugins.glob("*/*/*") if "ffmpeg-skill" in p.name]
    for r in roots:
        for p in (r / "scripts" / name, r / name, *r.glob(f"skills/*/scripts/{name}")):
            if p.is_file():
                return p
    return None


def media_file(path: str) -> Path:
    """An existing local file. Addresses and ffmpeg's own protocols (concat:, http:, ...) are refused."""
    p = Path(path).expanduser()
    need(p.is_file(), "NOT_FOUND", f"There is no file {path}.", "Give the full path of a file on this computer.")
    return p.resolve()


# ------------------------------------------------------------------------------------ background jobs
@dataclass
class Job:
    id: str
    kind: str
    proc: subprocess.Popen[bytes]
    out: Path
    err: Path
    finish: Callable[[str], dict[str, Any]]
    started: float = field(default_factory=time.monotonic)
    answer: dict[str, Any] | None = None
    error: ResolveError | None = None

    def done(self) -> bool:
        if self.answer is not None or self.error is not None:
            return True
        if self.proc.poll() is None:
            return False
        text, errors = (p.read_text(encoding="utf-8", errors="replace") for p in (self.out, self.err))
        try:
            if self.proc.returncode and not text.strip():
                raise ResolveError(
                    "CALL_FAILED",
                    (errors.strip() or f"{self.kind} stopped with code {self.proc.returncode}")[-400:],
                    "Check the file and the options.",
                )
            self.answer = self.finish(text)
        except ResolveError as exc:
            self.error = exc
        except Exception as exc:  # noqa: BLE001
            self.error = ResolveError("CALL_FAILED", f"The answer of {self.kind} could not be read: {exc}", "Check the file and the options.")
        return True


class Jobs:
    """Programs that may run longer than one call. At most three at a time."""

    LIMIT = 3

    def __init__(self, config: Config) -> None:
        self.config, self.all = config, {}

    def start(self, kind: str, cmd: list[str], finish: Callable[[str], dict[str, Any]], cwd: Path | None = None) -> Job:
        running = [j for j in self.all.values() if not j.done()]
        if len(running) >= self.LIMIT:
            raise ResolveError("RESOLVE_BUSY", f"{len(running)} media jobs are running.", "Wait until one of them is finished.")
        folder = self.config.data_subdir("jobs")
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        out, err = folder / f"{job_id}.out", folder / f"{job_id}.err"
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        for k in [k for k in env if k.startswith(PREFIX) and k.endswith("_KEY")]:
            del env[k]  # stock keys are nobody else's business
        env.pop("PYTHONHOME", None)  # set for Resolve; another program with its own Python breaks with it
        if cmd[0] != sys.executable:
            env.pop("PYTHONPATH", None)
        with out.open("wb") as o, err.open("wb") as e:
            proc = subprocess.Popen(cmd, stdout=o, stderr=e, stdin=subprocess.DEVNULL, env=env, cwd=cwd, creationflags=FLAGS)
        job = Job(job_id, kind, proc, out, err, finish)
        self.all[job_id] = job
        return job

    def get(self, job_id: str) -> Job:
        job = self.all.get(job_id)
        if job is None:
            raise ResolveError("NOT_FOUND", f"There is no media job {job_id}.", "Start it again without job_id.")
        return job

    def worker(self, action: str, args: dict[str, Any], finish: Callable[[dict[str, Any]], dict[str, Any]]) -> Job:
        python = tools_python(self.config)
        file = self.config.data_subdir("jobs") / f"args-{uuid.uuid4().hex[:10]}.json"
        file.write_text(json.dumps(args), encoding="utf-8")
        return self.start(action, [python, "-I", str(WORKER), action, str(file)], lambda text: finish(worker_answer(text)))

    def stop_all(self) -> None:
        for j in self.all.values():
            if j.proc.poll() is None:
                j.proc.kill()


def worker_answer(text: str) -> dict[str, Any]:
    line = next((x for x in reversed(text.splitlines()) if x.startswith("{")), "")
    need(line, "CALL_FAILED", "The analysis program gave no answer.", "Try again, or check the file.")
    data = json.loads(line)
    if not data["ok"]:
        code = data.get("code", "CALL_FAILED")
        raise ResolveError(code, data["message"], INSTALL_TOOLS + "." if code == "DEPENDENCY_MISSING" else "Check the file and the options.")
    return data["result"]


def json_in(text: str) -> dict[str, Any]:
    """The JSON object a program printed, also if it printed other lines before it."""
    for start in [i for i, ch in enumerate(text) if ch in "{["]:
        try:
            data, _ = json.JSONDecoder().raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        return data if isinstance(data, dict) else {"rows": data}
    raise ValueError("no JSON in the answer")


# ------------------------------------------------------------------------------------ results are kept
def key_of(path: Path, kind: str, options: dict[str, Any]) -> str:
    st = path.stat()
    return hashlib.sha256(json.dumps([str(path), st.st_size, st.st_mtime_ns, kind, options], sort_keys=True).encode()).hexdigest()[:20]


def kept(config: Config, key: str) -> dict[str, Any] | None:
    p = config.data_dir / "analysis" / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def keep(config: Config, key: str, data: dict[str, Any]) -> str:
    p = config.data_subdir("analysis") / f"{key}.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(p)


# ------------------------------------------------------------------------------------ licences
LICENSES: dict[str, dict[str, Any]] = {
    "own": {"commercial": True, "credit": False},
    "client": {"commercial": True, "credit": False},
    "licensed": {"commercial": True, "credit": False, "warning": "Keep the invoice or licence text: it may limit platforms, time or countries."},
    "cc0": {"commercial": True, "credit": False},
    "cc-by": {"commercial": True, "credit": True},
    "cc-by-sa": {"commercial": True, "credit": True, "warning": "Share-alike: your video may have to carry the same licence."},
    "cc-by-nc": {"commercial": False, "credit": True},
    "pexels": {
        "commercial": True,
        "credit": False,
        "warning": "Do not sell it unchanged, and do not suggest that people or brands in it support you.",
    },
    "pixabay": {
        "commercial": True,
        "credit": False,
        "warning": "Do not sell it unchanged. People, brands and music in it may need extra permission.",
    },
    "public-domain": {"commercial": True, "credit": False},
    "permission": {"commercial": True, "credit": True, "warning": "Keep the written permission."},
}


def cc_kind(text: str) -> str:
    """Our name for a licence text or address of Freesound and others."""
    t = text.lower().replace(" ", "")
    if "zero" in t or "cc0" in t or "creativecommons0" in t:
        return "cc0"
    if "noncommercial" in t or "by-nc" in t or "sampling" in t:
        return "cc-by-nc"
    return "cc-by-sa" if "by-sa" in t else "cc-by"


class Licences:
    """ledger.json in the media folder: where every downloaded file comes from and what is allowed."""

    def __init__(self, config: Config) -> None:
        self.path = config.output_dir / "media" / "ledger.json"

    def rows(self) -> list[dict[str, Any]]:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else []

    def add(self, file: Path, kind: str, source_url: str, author: str = "", attribution: str = "", **more: Any) -> dict[str, Any]:
        rule = LICENSES[kind]
        row = {
            "file": str(file),
            "sha256": sha256(file),
            "license": kind,
            "commercial_use": rule["commercial"],
            "credit_needed": rule["credit"],
            "source_url": source_url,
            "author": author,
            "attribution": attribution or (f"{author}, {source_url} ({kind})" if rule["credit"] else ""),
            "added": time.strftime("%Y-%m-%d %H:%M"),
            **more,
        }
        rows = [r for r in self.rows() if r["file"] != row["file"]] + [row]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        return row

    def credits(self) -> Path:
        path = self.path.with_name("CREDITS.txt")
        path.write_text("\n".join(r["attribution"] for r in self.rows() if r["credit_needed"]) + "\n", encoding="utf-8")
        return path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------------------------ network (only with ENABLE_NETWORK=1)
def web_address(url: str) -> str:
    """An ordinary public web address."""
    import ipaddress

    u = parse.urlsplit(url.strip())
    host = (u.hostname or "").lower()
    bad = (
        u.scheme not in ("http", "https")
        or not host
        or "." not in host
        or host.endswith((".local", ".internal", ".localhost"))
        or u.username is not None
    )
    if not bad:
        try:
            bad = not ipaddress.ip_address(host).is_global
        except ValueError:
            pass
    need(not bad, "BAD_ARGUMENTS", "This is not a public web address.", "Give an address that starts with https://.")
    return u.geturl()


class SameHosts(request.HTTPRedirectHandler):
    def __init__(self, hosts: tuple[str, ...]) -> None:
        self.hosts = hosts

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        check_host(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_host(url: str, hosts: tuple[str, ...]) -> None:
    u = parse.urlsplit(url)
    ok = u.scheme == "https" and any((u.hostname or "") == h or (u.hostname or "").endswith("." + h) for h in hosts)
    need(ok, "PATH_NOT_ALLOWED", f"{u.hostname} is not an address of this provider.", "Search again and use a result from that list.")


def open_url(url: str, hosts: tuple[str, ...], headers: dict[str, str] | None = None, timeout: float = 30) -> Any:
    check_host(url, hosts)
    req = request.Request(url, headers={"User-Agent": "resolve-studio-mcp", **(headers or {})})
    try:
        return request.build_opener(SameHosts(hosts)).open(req, timeout=timeout)
    except ResolveError:
        raise
    except OSError as exc:
        status = getattr(exc, "code", None)
        fix = (
            "Check the key of this provider."
            if status in (401, 403)
            else "Wait a little, then try again."
            if status == 429
            else "Check the internet connection."
        )
        raise ResolveError("CALL_FAILED", f"{parse.urlsplit(url).hostname} answered: {status or exc}", fix) from None


def download(url: str, dest: Path, hosts: tuple[str, ...], headers: dict[str, str] | None = None, limit: int = 4 * 1024**3) -> Path:
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".part")
    total = 0
    try:
        with os.fdopen(fd, "wb") as f, open_url(url, hosts, headers, 60) as r:
            while block := r.read(1 << 20):
                total += len(block)
                need(total <= limit, "CALL_FAILED", "The file is larger than 4 GB.", "Choose a smaller version.")
                f.write(block)
        need(total, "CALL_FAILED", "The download was empty.", "Try again.")
        shutil.move(tmp, dest)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return dest


__all__ = ["Jobs", "Licences", "ffmpeg_skill", "media_file", "program", "tools_python"]
