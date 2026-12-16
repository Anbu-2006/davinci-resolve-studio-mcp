"""Safety rules: project allow-list, read-only mode, write-path allow-list, audit log, known crashers."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from . import instance
from .config import Config
from .errors import ResolveError
from .handles import is_remote_object

# which argument (from 0) is the file or folder that gets written
OUTPUT_ARG = {
    "Export": 0,
    "ExportProject": 1,
    "ArchiveProject": 1,
    "ExportLayoutPreset": 1,
    "ExportRenderPreset": 1,
    "ExportBurnInPreset": 1,
    "ExportKeyboardPreset": 1,
    "ExportUserPreferencesPreset": 1,
    "ExportProjectSettingsPreset": 1,
    "ExportMetadata": 0,
    "ExportStills": 1,
    "ExportFusionComp": 0,
    "ExportLUT": 1,
    "ExportCurrentFrameAsStill": 0,
    "StartCloneMedia": 1,
}
PATH_KEYS = {"TargetDir", "filePath", "exportPath", "path", "outputPath", "folderPath", "OutputFolder", "FileName"}
# Text inputs of Fusion tools that run code when the comp renders or is edited.
SCRIPT_INPUTS = re.compile(r"(Script|Execute|Command)")
AUDIT_LOCK = threading.Lock()  # one lock for every Safety: the audit file is shared
AUDIT_MAX = 10 * 1024 * 1024  # bytes; then the file rotates (one older file kept)


class Safety:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.audit_path = config.data_dir / "logs" / "audit.jsonl"

    def check_project(self, name: str | None) -> None:
        if self.config.project_allowed(name):
            return
        listed = ", ".join(self.config.projects) or "none"
        raise ResolveError("PROJECT_NOT_ALLOWED", f"Project '{name}' may not be changed (allowed: {listed}).")

    def check_readonly(self) -> None:
        if self.config.readonly:
            raise ResolveError("READONLY", "The server is in read-only mode.")
        instance.take()  # one writer: the first server that changes something holds the lock

    def check_write_path(self, path: str | os.PathLike) -> Path:
        resolved = Path(path).expanduser().resolve()
        if not any(resolved == r or r in resolved.parents for r in self.config.write_roots()):
            raise ResolveError("PATH_NOT_ALLOWED", f"Writing to '{resolved}' is not allowed.")
        return resolved

    @staticmethod
    def output_paths(method: str, args: list[Any]) -> list[str]:
        """Every file or folder a method would write to."""
        found: list[str] = []
        at = OUTPUT_ARG.get(method)
        if at is not None and at < len(args):
            value = args[at]
            found += [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]
        for value in args:
            if isinstance(value, dict):
                found += [v for k, v in value.items() if k in PATH_KEYS and isinstance(v, str) and v]
        return found

    def audit(self, **record: Any) -> None:
        """One JSON line per record, under a lock: approval and job threads write at the same time, and lines must never mix."""
        line = json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}, default=str, ensure_ascii=False) + "\n"
        try:
            with AUDIT_LOCK:
                self.audit_path.parent.mkdir(parents=True, exist_ok=True)
                if self.audit_path.is_file() and self.audit_path.stat().st_size > AUDIT_MAX:  # keep one older file, then start again
                    self.audit_path.replace(self.audit_path.with_name("audit.1.jsonl"))
                with open(self.audit_path, "a", encoding="utf-8") as fh:
                    fh.write(line)
        except OSError:
            pass


def crash_guard(cls: str, method: str, args: list[Any]) -> list[str]:
    """Refuse calls known to crash Resolve 21.x; return warnings for calls known to misbehave (ids: guide topic 'quirks')."""
    if cls == "MediaPool" and method == "AppendToTimeline":
        for entry in args[0] if args and isinstance(args[0], (list, tuple)) else args:
            obj = entry.get("mediaPoolItem") if isinstance(entry, dict) else entry
            if is_remote_object(obj):
                try:
                    kind = str(obj.GetClipProperty("Type") or "")
                except Exception:  # noqa: BLE001
                    kind = ""
                if "subtitle" in kind.lower():
                    raise ResolveError(
                        "KNOWN_CRASH",
                        "Placing a subtitle file on a timeline by script crashes Resolve 21.x.",
                        "Drag the subtitle clip to a subtitle track by hand, or use analyze_timeline with op=subtitles.",
                    )
    if cls == "MediaPool" and method == "AddToPhotoAlbum":
        return ["AddToPhotoAlbum added nothing on Resolve 21.1.2 and 21.2.0 (quirk photo-album-add); check the photo count."]
    if cls == "Timeline" and method == "SetSettings" and args and isinstance(args[0], dict) and "useCustomSettings" not in args[0]:
        return ["Timeline settings only change after useCustomSettings is '1'."]
    return []
