"""Signed jobs for the small script in Resolve's Scripts menu."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import platform
import secrets
import time
import uuid
from importlib import resources
from pathlib import Path
from typing import Any

from .errors import need

NAME = "rsmcp_dispatch"
SECONDS = 60


def scripts_folder() -> Path:
    home = Path.home()
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Blackmagic Design" / "DaVinci Resolve" / "Support"
    elif platform.system() == "Darwin":
        base = home / "Library" / "Application Support" / "Blackmagic Design" / "DaVinci Resolve"
    else:
        base = home / ".local" / "share" / "DaVinciResolve"
    return base / "Fusion" / "Scripts" / "Utility"


def folder(config: Any) -> Path:
    out = config.data_subdir("dispatch")
    for name in ("jobs", "done"):
        (out / name).mkdir(exist_ok=True)
    return out


def key(config: Any) -> bytes:
    """A secret of this PC. Made once; only who can read the user's own files can sign a job."""
    path = folder(config) / "key"
    if not path.is_file() or path.stat().st_size != 32:
        path.write_bytes(secrets.token_bytes(32))
        if platform.system() != "Windows":
            path.chmod(0o600)
    return path.read_bytes()


def signature(secret: bytes, body: dict[str, Any]) -> str:
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hmac.new(secret, text.encode("ascii"), hashlib.sha256).hexdigest()


def script_text(config: Any) -> str:
    from .toolsets.fusion import OK_ACTIONS

    text = resources.files("resolve_studio_mcp.data").joinpath(f"dispatch/{NAME}.py").read_text(encoding="utf-8")
    return text.replace("__FOLDER__", str(folder(config))).replace("__ACTIONS__", json.dumps(sorted(OK_ACTIONS)))


def installed(config: Any) -> bool:
    path = scripts_folder() / f"{NAME}.py"
    return path.is_file() and path.read_text(encoding="utf-8", errors="replace") == script_text(config)


def put_job(config: Any, job: str, args: dict[str, Any], project: str) -> str:
    """Write one signed job. Old jobs and answers are cleared first, so that only this one waits."""
    place = folder(config)
    for old in (*(place / "jobs").glob("*"), *(place / "done").glob("*")):
        old.unlink(missing_ok=True)
    body = {"id": uuid.uuid4().hex, "job": job, "args": args, "project": project, "expires": round(time.time() + SECONDS, 3)}
    target = place / "jobs" / f"{body['id']}.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"body": body, "sig": signature(key(config), body)}), encoding="utf-8")
    tmp.replace(target)
    return str(body["id"])


def answer(config: Any, job_id: str, seconds: float) -> dict[str, Any]:
    path = folder(config) / "done" / f"{job_id}.json"
    other = folder(config) / "done" / "unknown.json"
    end = time.monotonic() + seconds
    while not path.is_file() and not other.is_file() and time.monotonic() < end:
        time.sleep(0.1)
    found = need(
        next((p for p in (path, other) if p.is_file()), None),
        "TIMEOUT",
        "The script inside Resolve did not answer.",
        "Restart Resolve once, so that it finds the script.",
    )
    data = json.loads(found.read_text(encoding="utf-8"))
    found.unlink(missing_ok=True)
    need(hmac.compare_digest(signature(key(config), data["body"]), str(data["sig"])), "CALL_FAILED", "The answer has a wrong signature.")
    need(data["body"].get("ok"), "CALL_FAILED", f"The job failed inside Resolve: {data['body'].get('error', '')}")
    return dict(data["body"]["result"])
