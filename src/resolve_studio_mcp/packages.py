"""The package and model manager (v0.5.0 W.4): installs ONLY what the shipped catalog names (data/catalog/packages.json), pinned
by version and sha256, with a licence class (R27), after the person's approval (class 4).

An install is a worker job: download from an allow-listed host into quarantine (resumable), check every sha256 (and the git id of
small model files), refuse pickle model formats, scan with Windows Defender, move into place, write a ledger row, run the
post-install check. Never a URL, pip name or path the AI types; remote metadata never becomes a path; no listening ports.
A model already on the PC (the Hugging Face cache) can be adopted after its hashes are checked, instead of downloaded again.

    python -I -m resolve_studio_mcp.packages install <plan.json>      (run by the worker)
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from .errors import ResolveError, need

PICKLE_MAGIC = (b"\x80\x02", b"\x80\x03", b"\x80\x04", b"\x80\x05", b"PK\x03\x04")  # pickle protocols; a zip holds torch pickles


@cache
def catalog() -> dict[str, Any]:
    return dict(json.loads(resources.files("resolve_studio_mcp.data").joinpath("catalog/packages.json").read_text(encoding="utf-8")))


def entry(pid: str) -> dict[str, Any]:
    pkgs = catalog()["packages"]
    need(pid in pkgs, "BAD_ARGUMENTS", f"{pid} is not in the catalog.", f"Catalog: {', '.join(pkgs)}.")
    return dict(pkgs[pid])


def home(data_dir: Path) -> Path:
    return data_dir  # %LOCALAPPDATA%\resolve-studio-mcp: models\, envs\, quarantine\, ledger.jsonl live here


def hf_cache() -> Path:
    return Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def git_oid(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


# ------------------------------------------------------------------------------------ status and plan (read-only)
def model_dir(e: dict[str, Any], data_dir: Path) -> Path:
    return data_dir / "models" / "hf" / f"{e['repo'].replace('/', '--')}@{e['commit'][:12]}"


def cached_snapshot(e: dict[str, Any]) -> Path | None:
    snap = hf_cache() / f"models--{e['repo'].replace('/', '--')}" / "snapshots" / e["commit"]
    return snap if snap.is_dir() else None


def status(pid: str, data_dir: Path, tools_python: str | None = None) -> dict[str, Any]:
    e = entry(pid)
    led = [r for r in ledger(data_dir) if r.get("id") == pid]
    last = led[-1] if led else None
    out: dict[str, Any] = {"id": pid, "installed": bool(last and last.get("event") in ("installed", "adopted")), "ledger": last}
    if e["kind"] == "hf_model":
        out["cached_copy"] = str(cached_snapshot(e)) if cached_snapshot(e) else None
    return out


def plan(pid: str, data_dir: Path, network_on: bool) -> dict[str, Any]:
    e = entry(pid)
    free = int(shutil.disk_usage(data_dir if data_dir.exists() else Path.home()).free / 2**20)
    adopt = e["kind"] == "hf_model" and cached_snapshot(e) is not None
    return {
        "id": pid,
        "title": e["title"],
        "licence": e["licence"],
        "download_mb": 0 if adopt else e["download_mb"],
        "disk_mb": 0 if adopt else e["disk_mb"],
        "free_disk_mb": free,
        "enough_disk": adopt or free >= 1.2 * e["disk_mb"],
        "source": "your existing copy (hashes checked, no download)" if adopt else f"download from {', '.join(catalog()['hosts'][:2])} ...",
        "needs_network": not adopt and e["kind"] != "tools_env",
        "network_on": network_on,
        "needs": e.get("needs", {}),
        "class": 4,
        "approval": "The person approves every install (class 4).",
    }


def ledger(data_dir: Path) -> list[dict[str, Any]]:
    f = data_dir / "ledger.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.is_file() else []


def write_ledger(data_dir: Path, **row: Any) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / "ledger.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **row}, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------------------------ the install job (in the worker)
def allowed(url: str) -> bool:
    from urllib.parse import urlparse

    host = urlparse(url).hostname or ""
    return urlparse(url).scheme == "https" and host in catalog()["hosts"]


def download(url: str, dest: Path, size: int, expect: str) -> None:
    """Resumable (HTTP Range); only catalog hosts, also after redirects; the sha256 must match at the end."""
    need(allowed(url), "PATH_NOT_ALLOWED", f"{url} is not a catalog host.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    have = dest.stat().st_size if dest.exists() else 0
    if have < size or not size:
        req = urllib.request.Request(url, headers={"User-Agent": "resolve-studio-mcp", **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.urlopen(req, timeout=60) as r:
            need(allowed(r.geturl()), "PATH_NOT_ALLOWED", f"The download was sent to {r.geturl()}, which is not a catalog host.")
            mode = "ab" if have and r.status == 206 else "wb"
            with dest.open(mode) as f:
                shutil.copyfileobj(r, f, 1 << 20)
    got = sha256(dest)
    if got != expect:
        dest.unlink(missing_ok=True)
        raise ResolveError(
            "CALL_FAILED", f"{dest.name}: sha256 {got[:12]} is not the pinned {expect[:12]}.", "The download was removed; retry later."
        )


def defender_scan(folder: Path) -> dict[str, Any]:
    exe = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
    if not exe.is_file():
        return {"scanned": False, "why": "Windows Defender command line not found"}
    res = subprocess.run(
        [str(exe), "-Scan", "-ScanType", "3", "-File", str(folder), "-DisableRemediation"], capture_output=True, text=True, timeout=3600
    )
    if res.returncode == 2:
        raise ResolveError("CALL_FAILED", "Windows Defender found a threat in the download; it stays in quarantine.", "Tell the person.")
    return {"scanned": True, "exit_code": res.returncode}


def check_model_files(folder: Path, e: dict[str, Any]) -> None:
    for f in e["files"]:
        p = folder / f["path"]
        need(p.is_file() and p.stat().st_size == f["size"], "CALL_FAILED", f"{f['path']} is missing or has the wrong size.")
        if "git_oid" in f:
            need(git_oid(p.read_bytes()) == f["git_oid"], "CALL_FAILED", f"{f['path']} is not the published file.")
        need(sha256(p) == f["sha256"], "CALL_FAILED", f"{f['path']}: sha256 does not match the pin.")
        if p.suffix in (".bin", ".pt", ".pth", ".pkl", ".ckpt") and "not pickle" not in e.get("format_note", ""):
            with p.open("rb") as fh:
                need(not fh.read(4).startswith(PICKLE_MAGIC), "CALL_FAILED", f"{f['path']} is a pickle file: refused.")


def install(pid: str, data_dir: Path, tools_python: str) -> dict[str, Any]:
    e = entry(pid)
    q = data_dir / "quarantine" / pid
    q.mkdir(parents=True, exist_ok=True)
    if e["kind"] == "hf_model":
        snap = cached_snapshot(e)
        if snap is not None:  # adopt the copy the person already has, after its hashes are checked
            check_model_files(snap, e)
            write_ledger(data_dir, id=pid, event="adopted", path=str(snap), licence=e["licence"], commit=e["commit"])
            return {"id": pid, "adopted": str(snap), "verify": "verified"}
        for f in e["files"]:
            download(f"https://huggingface.co/{e['repo']}/resolve/{e['commit']}/{f['path']}", q / f["path"], f["size"], f["sha256"])
        check_model_files(q, e)
        scan = defender_scan(q)
        target = model_dir(e, data_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(q, target)
        write_ledger(data_dir, id=pid, event="installed", path=str(target), licence=e["licence"], commit=e["commit"], scan=scan)
        return {"id": pid, "installed": str(target), "scan": scan, "verify": "verified"}
    if e["kind"] == "pip_wheels":
        for w in e["wheels"]:
            download(w["url"], q / w["file"], w["size"], w["sha256"])
        scan = defender_scan(q)
        uv = shutil.which("uv")
        need(uv, "DEPENDENCY_MISSING", "uv is needed to install wheels into the tools Python.")
        res = subprocess.run([uv, "pip", "install", "--python", tools_python, "--no-deps", "--no-index", *[str(q / w["file"]) for w in e["wheels"]]],
                             capture_output=True, text=True, timeout=1800)  # fmt: skip
        need(res.returncode == 0, "CALL_FAILED", f"Installing the wheels failed: {res.stderr[-400:]}")
        write_ledger(
            data_dir, id=pid, event="installed", target=tools_python, licence=e["licence"], wheels=[w["file"] for w in e["wheels"]], scan=scan
        )
        shutil.rmtree(q, ignore_errors=True)
        return {"id": pid, "installed": [w["name"] for w in e["wheels"]], "scan": scan, "check": post_check(e, tools_python)}
    if e["kind"] == "tools_env":
        from . import mediatools
        from .config import Config

        cfg = Config.from_env()
        venv = mediatools.tools_venv(cfg)
        uv = shutil.which("uv")
        need(uv, "DEPENDENCY_MISSING", "uv is needed to make the tools Python.")
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.is_file():
            made = subprocess.run([uv, "venv", "--python", "3.12", str(venv)], capture_output=True, text=True, timeout=600)
            need(made.returncode == 0, "CALL_FAILED", f"The tools Python could not be made: {made.stderr[-300:]}")
        lock = Path(str(resources.files("resolve_studio_mcp.data").joinpath("catalog/" + e["lock"])))
        res = subprocess.run(
            [uv, "pip", "install", "--python", str(python), "--require-hashes", "-r", str(lock)], capture_output=True, text=True, timeout=3600
        )
        need(res.returncode == 0, "CALL_FAILED", f"The install failed: {res.stderr[-400:]}")
        scan = defender_scan(venv)
        write_ledger(data_dir, id=pid, event="installed", path=str(venv), licence=e["licence"], lock=e["lock"], scan=scan)
        return {"id": pid, "installed": str(venv), "scan": scan, "verify": "verified"}
    raise ResolveError("BAD_ARGUMENTS", f"{pid} ({e['kind']}) cannot be installed here.")


def post_check(e: dict[str, Any], tools_python: str) -> dict[str, Any]:
    if e.get("post_check") == "cuda_devices":
        res = subprocess.run(
            [tools_python, "-I", "-c", "import ctranslate2; print(ctranslate2.get_cuda_device_count())"], capture_output=True, text=True, timeout=120
        )
        n = int((res.stdout or "0").strip().splitlines()[-1] or 0) if res.returncode == 0 else 0
        return {"cuda_devices": n, "ok": n >= 1}
    return {"ok": True}


def main(argv: list[str]) -> int:
    action, file = argv[1], Path(argv[2])
    a = json.loads(file.read_text(encoding="utf-8"))
    if action == "install":
        print(json.dumps(install(a["id"], Path(a["data_dir"]), a["tools_python"]), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
