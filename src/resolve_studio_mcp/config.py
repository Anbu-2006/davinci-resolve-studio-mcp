"""Runtime configuration, read once from environment variables (all optional)."""

from __future__ import annotations

import os
import platform
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


def default_output_dir() -> Path:
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "resolve-studio-mcp"


@dataclass
class Config:
    projects: list[str] = field(default_factory=list)          # RESOLVE_STUDIO_MCP_PROJECTS (comma separated)
    enable_script: bool = False                                 # RESOLVE_STUDIO_MCP_ENABLE_SCRIPT
    enable_ui: bool = False                                     # RESOLVE_STUDIO_MCP_ENABLE_UI
    allow_launch: bool = False                                  # RESOLVE_STUDIO_MCP_ALLOW_LAUNCH
    allow_undocumented: bool = False                            # RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED
    call_timeout: float = 30.0                                  # RESOLVE_STUDIO_MCP_CALL_TIMEOUT (seconds)
    output_dir: Path = field(default_factory=default_output_dir)  # RESOLVE_STUDIO_MCP_OUTPUT_DIR
    allowed_dirs: list[Path] = field(default_factory=list)      # RESOLVE_STUDIO_MCP_ALLOWED_DIRS (os.pathsep separated)
    cache_dir: Path | None = None                               # RESOLVE_STUDIO_MCP_CACHE
    ui_rate_per_sec: float = 2.0                                # RESOLVE_STUDIO_MCP_UI_RATE
    token_ttl: float = 300.0

    @classmethod
    def from_env(cls) -> Config:
        env = os.environ
        projects = [p.strip() for p in env.get("RESOLVE_STUDIO_MCP_PROJECTS", "").split(",") if p.strip()]
        out = Path(env["RESOLVE_STUDIO_MCP_OUTPUT_DIR"]) if env.get("RESOLVE_STUDIO_MCP_OUTPUT_DIR") else default_output_dir()
        allowed = [Path(p) for p in env.get("RESOLVE_STUDIO_MCP_ALLOWED_DIRS", "").split(os.pathsep) if p.strip()]
        cfg = cls(
            projects=projects,
            enable_script=_flag("RESOLVE_STUDIO_MCP_ENABLE_SCRIPT"),
            enable_ui=_flag("RESOLVE_STUDIO_MCP_ENABLE_UI"),
            allow_launch=_flag("RESOLVE_STUDIO_MCP_ALLOW_LAUNCH"),
            allow_undocumented=_flag("RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED"),
            call_timeout=_float("RESOLVE_STUDIO_MCP_CALL_TIMEOUT", 30.0),
            output_dir=out,
            allowed_dirs=allowed,
            cache_dir=Path(env["RESOLVE_STUDIO_MCP_CACHE"]) if env.get("RESOLVE_STUDIO_MCP_CACHE") else None,
            ui_rate_per_sec=_float("RESOLVE_STUDIO_MCP_UI_RATE", 2.0),
        )
        return cfg

    def write_roots(self) -> list[Path]:
        """Folders where the server may write files (outputs, backups, renders, exports)."""
        roots = [self.output_dir, Path(tempfile.gettempdir())] + list(self.allowed_dirs)
        return [r.resolve() for r in roots]

    def subdir(self, name: str) -> Path:
        path = self.output_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def os_name(self) -> str:
        return platform.system()
