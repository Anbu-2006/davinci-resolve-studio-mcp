"""cloud_watch (R28): a short video goes to Google Gemini, which watches it natively (pictures and sound) and answers a question.

Footage leaves the PC only here, and only when all of these hold: ENABLE_NETWORK, ALLOW_CLOUD_UPLOAD (both set by the person), the
person's own Gemini API key in RESOLVE_STUDIO_MCP_GEMINI_API_KEY (or GEMINI_API_KEY), the person's agreement for this one file (dry
run, then confirm), and a file of at most MAX_SECONDS / MAX_BYTES (a preview, not a master). Every upload is written to the audit log.
The key goes in a header, never in a URL or a log. Only Google's API host is contacted. No package is needed (urllib).
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any
from urllib import request

from .errors import ResolveError
from .mediatools import check_host

HOST = "generativelanguage.googleapis.com"
API = f"https://{HOST}/v1beta"
MAX_BYTES = 20 * 1024 * 1024  # sent inline; Google allows more, but a chat call must finish in under a minute
MAX_SECONDS = 60.0
DEFAULT_MODEL = "gemini-flash-latest"
MIME = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska", ".m4v": "video/mp4"}
RESOLUTION = {"low": "MEDIA_RESOLUTION_LOW", "medium": "MEDIA_RESOLUTION_MEDIUM", "high": "MEDIA_RESOLUTION_HIGH"}


def api_key() -> str:
    return (os.environ.get("RESOLVE_STUDIO_MCP_GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()


def check_file(path: Path, seconds: float | None) -> str:
    """The MIME type, or an error that says why this file may not go."""
    if not path.is_file():
        raise ResolveError("NOT_FOUND", f"There is no file {path}.")
    mime = MIME.get(path.suffix.lower())
    if mime is None:
        raise ResolveError(
            "BAD_ARGUMENTS", f"{path.suffix} is not a video type Gemini reads here.", "Use an .mp4 preview (vision_segment_audit makes one)."
        )
    if path.stat().st_size > MAX_BYTES:
        raise ResolveError("BAD_ARGUMENTS", f"The file has {path.stat().st_size // 1_048_576} MB; at most {MAX_BYTES // 1_048_576} MB go.",
                           "Render a short, small preview first (vision_segment_audit).")  # fmt: skip
    if seconds is not None and seconds > MAX_SECONDS:
        raise ResolveError("BAD_ARGUMENTS", f"The video is {seconds:.0f} s long; at most {MAX_SECONDS:.0f} s go.", "Send a shorter part.")
    return mime


def ask(path: Path, mime: str, question: str, model: str = "", resolution: str = "low", timeout: float = 40) -> dict[str, Any]:
    """Send the video inline with the question; answer Gemini's text and its token count."""
    key = api_key()
    if not key:
        raise ResolveError(
            "FEATURE_DISABLED",
            "No Gemini API key is set.",
            "The person sets RESOLVE_STUDIO_MCP_GEMINI_API_KEY (their own key) and restarts the server.",
        )
    model = (model or os.environ.get("RESOLVE_STUDIO_MCP_GEMINI_MODEL") or DEFAULT_MODEL).strip()
    if not model.replace("-", "").replace(".", "").replace("_", "").isalnum():
        raise ResolveError("BAD_ARGUMENTS", f"'{model}' is not a model name.")
    body = {
        "contents": [
            {"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(path.read_bytes()).decode("ascii")}}, {"text": question}]}
        ],
        "generationConfig": {"mediaResolution": RESOLUTION.get(resolution, RESOLUTION["low"])},
    }
    url = f"{API}/models/{model}:generateContent"
    check_host(url, (HOST,))
    req = request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                          headers={"Content-Type": "application/json", "x-goog-api-key": key, "User-Agent": "resolve-studio-mcp"})  # fmt: skip
    try:
        with request.urlopen(req, timeout=timeout) as res:  # noqa: S310 - https to Google's API host only (checked above)
            data = json.loads(res.read().decode("utf-8"))
    except OSError as exc:
        status = getattr(exc, "code", None)
        fix = (
            "Check the Gemini API key."
            if status in (401, 403)
            else "Wait a little, then try again."
            if status == 429
            else "Check the internet connection."
        )
        raise ResolveError("CALL_FAILED", f"Gemini answered: {status or type(exc).__name__}.", fix) from None
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text:
        reason = (data.get("promptFeedback") or {}).get("blockReason") or (data.get("candidates") or [{}])[0].get("finishReason") or "no text"
        raise ResolveError("CALL_FAILED", f"Gemini gave no answer ({reason}).", "Ask a different question or send a different part.")
    usage = data.get("usageMetadata") or {}
    return {"model": model, "answer": text, "tokens": {"input": usage.get("promptTokenCount"), "output": usage.get("candidatesTokenCount")}}
