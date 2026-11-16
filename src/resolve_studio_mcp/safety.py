"""Safety gates: risk classes, confirm tokens with previews, project allowlist, write-path allowlist, audit log."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from . import errors as E
from .config import Config
from .indexer import cache_dir

WRITE_METHOD_PREFIX = ("Export", "Save", "Archive", "Encrypt")
WRITE_METHOD_EXACT = {"SetRenderSettings", "GrabStill", "GrabAllStills"}
PATH_PARAM = re.compile(r"(path|dir|folder|filename)$", re.I)
PATH_KEYS = {"TargetDir", "filePath", "exportPath", "path", "outputPath", "folderPath"}


class Safety:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._secret = os.urandom(32)
        self._pending: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        log_dir = (config.cache_dir or cache_dir()) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        self.audit_path = log_dir / "audit.jsonl"

    # ------------------------------------------------------------------ project allowlist
    def check_project(self, project_name: str | None, risk: str) -> list[str]:
        if risk == "safe":
            return []
        if not self.config.projects:
            return ["RESOLVE_STUDIO_MCP_PROJECTS is not set: writes are allowed in every project."]
        if project_name not in self.config.projects:
            raise E.ResolveStudioError(E.PROJECT_NOT_ALLOWED,
                                       f"Project '{project_name}' is not in RESOLVE_STUDIO_MCP_PROJECTS.",
                                       fix=f"Open one of {self.config.projects} or add this project to the list.")
        return []

    # ------------------------------------------------------------------ confirm tokens
    @staticmethod
    def digest(payload: dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    def issue(self, payload: dict[str, Any]) -> str:
        d = self.digest(payload)
        expiry = time.time() + self.config.token_ttl
        token = hmac.new(self._secret, f"{d}:{expiry}".encode(), hashlib.sha256).hexdigest()[:24]
        with self._lock:
            now = time.time()
            self._pending = {t: v for t, v in self._pending.items() if v[1] > now}
            self._pending[token] = (d, expiry)
        return token

    def require_confirmation(self, payload: dict[str, Any], token: str | None, preview: dict[str, Any]) -> None:
        """Raise CONFIRMATION_REQUIRED with a preview + token, or consume a valid token."""
        if token:
            d = self.digest(payload)
            with self._lock:
                entry = self._pending.pop(token, None)
            if entry is None or entry[1] < time.time():
                raise E.ResolveStudioError(E.TOKEN_INVALID, "Confirm token unknown, used or expired.",
                                           fix="Call again without confirm_token to get a fresh preview and token.")
            if entry[0] != d:
                raise E.ResolveStudioError(E.TOKEN_INVALID, "Confirm token does not match this exact request.",
                                           fix="Repeat the identical request (same targets and arguments) with the token.")
            return
        new_token = self.issue(payload)
        raise E.ResolveStudioError(E.CONFIRMATION_REQUIRED, "This action is destructive and needs confirmation.",
                                   fix="Show the preview to the user; if they agree, repeat the identical call with confirm_token.",
                                   confirm_token=new_token, expires_in_s=int(self.config.token_ttl), preview=preview)

    # ------------------------------------------------------------------ file writes
    def check_write_path(self, path: str | os.PathLike) -> Path:
        p = Path(path).expanduser()
        resolved = p.resolve() if p.is_absolute() else p.absolute().resolve()
        for root in self.config.write_roots():
            try:
                resolved.relative_to(root)
                return resolved
            except ValueError:
                continue
        raise E.ResolveStudioError(E.PATH_NOT_ALLOWED, f"Writing to '{resolved}' is not allowed.",
                                   fix=f"Use a folder under {self.config.output_dir} or add one to RESOLVE_STUDIO_MCP_ALLOWED_DIRS.")

    def check_call_paths(self, method_name: str, method: dict[str, Any] | None, args: list[Any]) -> None:
        if not (method_name.startswith(WRITE_METHOD_PREFIX) or method_name in WRITE_METHOD_EXACT
                or method_name in {"ExportFrame", "ExportThumbnails"}):
            return
        params = (method or {}).get("params", [])
        for i, value in enumerate(args):
            name = params[i]["name"] if i < len(params) else ""
            if isinstance(value, str) and name and PATH_PARAM.search(name) and name != "inputPath":
                self.check_write_path(value)
            if isinstance(value, dict):
                for k, v in value.items():
                    if k in PATH_KEYS and isinstance(v, str) and v:
                        self.check_write_path(v)

    # ------------------------------------------------------------------ audit
    def audit(self, record: dict[str, Any]) -> None:
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}
        try:
            with open(self.audit_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, default=str, ensure_ascii=False) + "\n")
        except OSError:
            pass
