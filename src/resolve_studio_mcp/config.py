"""Settings, read once from environment variables. All are optional."""

from __future__ import annotations

import fnmatch
import json
import os
import platform
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TOOLSETS = (
    "core",
    "edit",
    "media",
    "color",
    "fusion",
    "fairlight",
    "render",
    "vision",
    "photo",
    "interchange",
    "analysis",
    "ingest",
    "overlay",
    "ui",
    "advanced",
    "workbench",
    "acquire",
)
DEFAULT_TOOLSETS = ("core", "edit")  # always there; the rest comes with activate_toolset
PREFIX = "RESOLVE_STUDIO_MCP_"


def _env(name: str) -> str:
    """Value of RESOLVE_STUDIO_MCP_<name>; an unfilled '${user_config.x}' placeholder counts as empty."""
    value = os.environ.get(PREFIX + name, "").strip()
    return "" if value.startswith("${") else value


def _flag(name: str) -> bool:
    return _env(name).lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    try:
        value = float(_env(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


def _list(text: str, sep: str = ",") -> list[str]:
    return [p.strip() for p in text.split(sep) if p.strip()]


def paths_list(text: str) -> list[str]:
    """Several folders from one setting: a JSON list (the extension's multiple-folder setting) or folders joined by ';'."""
    text = text.strip()
    if text.startswith("["):
        try:
            return [str(x) for x in json.loads(text) if str(x).strip()]
        except ValueError:
            pass
    return _list(text, os.pathsep)


def default_data_dir() -> Path:
    """%LOCALAPPDATA%\\resolve-studio-mcp on Windows (backups, logs, index)."""
    if platform.system() == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform.system() == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "resolve-studio-mcp"


def default_output_dir() -> Path:
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "resolve-studio-mcp"


def parse_toolsets(text: str) -> tuple[str, ...]:
    """'core,media' -> names; 'all' -> everything; unknown names are ignored; core and edit are always on."""
    names = [n.lower() for n in _list(text)]
    if not names:
        return DEFAULT_TOOLSETS
    if "all" in names:
        return TOOLSETS
    return tuple(t for t in TOOLSETS if t in names or t in DEFAULT_TOOLSETS)


@dataclass
class Config:
    projects: list[str] = field(default_factory=list)  # names the server may change; "*" = any
    toolsets: tuple[str, ...] = DEFAULT_TOOLSETS
    readonly: bool = False
    enable_script: bool = False  # run_fusion_script
    enable_ui: bool = False  # keys, menus and clicks
    enable_ui_look: bool = False  # pictures of Resolve's window
    require_certification: bool = True  # H.4: work on the person's projects needs L2 + this chat's preflight
    allow_launch: bool = False  # start_resolve
    enable_network: bool = False  # fetch_media, stock, model downloads
    allow_cloud_upload: bool = False  # R28: cloud_watch may send a short preview video to Gemini (the person's key)
    background_ui: bool = False  # Phase 10: read the UIA tree and OCR panels in the background
    background_ui_proven: bool = False  # Phase 10: only after a controlled live probe shows a specific action pattern keeps focus
    foreground_burst: bool = False  # Phase 10: the only SendInput route; still needs a per-session approval
    midi: bool = False  # Phase 10: Mackie MIDI route
    enable_diag: bool = False  # slow_echo
    client_gate: bool = False  # Claude Code asks the person before each call of the tools in server.CLIENT_GATED
    fusion_boxes: bool = False  # measure a title's box by rendering it in Fusion: crashed Resolve 21.2 (quirk fusion-getvalue-crash)
    session_projects: list[str] = field(default_factory=lambda: ["MCP_TEST"])  # where work sessions are allowed
    youtube_channels: list[str] = field(default_factory=list)  # the user's own channels
    call_timeout: float = 30.0
    output_dir: Path = field(default_factory=default_output_dir)
    allowed_dirs: list[Path] = field(default_factory=list)
    # W.1 named roots, set only by the person (extension settings / environment): footage is read-only, delivery is copy-only.
    footage_roots: list[Path] = field(default_factory=list)
    work_root: Path | None = None
    delivery_root: Path | None = None
    # W.7 standing permissions and the approval channel, set only by the person in the extension settings
    approval_ntfy_topic: str = ""
    allow_real_project_edits: bool = False
    allow_renders: bool = False
    max_render_minutes: float = 10.0
    auto_approve_data_assets: bool = False
    data_dir: Path = field(default_factory=default_data_dir)
    ui_rate_per_sec: float = 2.0
    token_ttl: float = 300.0

    @classmethod
    def from_env(cls) -> Config:
        return cls(
            projects=_list(_env("PROJECTS")),
            toolsets=TOOLSETS if _flag("LOAD_ALL") else parse_toolsets(_env("TOOLSETS")),
            readonly=_flag("READONLY"),
            enable_script=_flag("ENABLE_SCRIPT"),
            enable_ui=_flag("ENABLE_UI"),
            enable_ui_look=_flag("ENABLE_UI_LOOK") or _flag("ENABLE_UI"),
            require_certification=os.environ.get("RESOLVE_STUDIO_MCP_REQUIRE_CERTIFICATION", "1").strip().lower() not in ("0", "false", "no", "off"),
            allow_launch=_flag("ALLOW_LAUNCH"),
            enable_network=_flag("ENABLE_NETWORK"),
            allow_cloud_upload=_flag("ALLOW_CLOUD_UPLOAD"),
            background_ui=_flag("BACKGROUND_UI"),
            background_ui_proven=_flag("BACKGROUND_UI_PROVEN"),
            foreground_burst=_flag("FOREGROUND_BURST"),
            midi=_flag("MIDI"),
            enable_diag=_flag("ENABLE_DIAG"),
            client_gate=_flag("CLIENT_GATE"),
            fusion_boxes=_flag("FUSION_BOXES"),
            session_projects=_list(_env("SESSION_PROJECTS")) or ["MCP_TEST"],
            youtube_channels=_list(_env("YOUTUBE_CHANNELS")),
            call_timeout=_float("CALL_TIMEOUT", 30.0),
            output_dir=Path(_env("OUTPUT_DIR")) if _env("OUTPUT_DIR") else default_output_dir(),
            allowed_dirs=[Path(p) for p in _list(_env("ALLOWED_DIRS"), os.pathsep)],
            footage_roots=[Path(p) for p in paths_list(_env("ROOT_FOOTAGE"))],
            work_root=Path(_env("ROOT_WORK")) if _env("ROOT_WORK") else None,
            delivery_root=Path(_env("ROOT_DELIVERY")) if _env("ROOT_DELIVERY") else None,
            approval_ntfy_topic=_env("APPROVAL_NTFY_TOPIC"),
            allow_real_project_edits=_flag("ALLOW_REAL_PROJECT_EDITS"),
            allow_renders=_flag("ALLOW_RENDERS"),
            max_render_minutes=_float("MAX_RENDER_MINUTES", 10.0),
            auto_approve_data_assets=_flag("AUTO_APPROVE_DATA_ASSETS"),
            data_dir=Path(_env("DATA_DIR")) if _env("DATA_DIR") else default_data_dir(),
            ui_rate_per_sec=_float("UI_RATE", 2.0),
        )

    def project_allowed(self, name: str | None) -> bool:
        """'*' allows every project; an entry with * or ? is a pattern, e.g. 'RSMCP_*' lets the AI make and use its own new projects
        while the person's projects stay closed to it. Case counts."""
        if "*" in self.projects:
            return True
        if name is None:
            return False
        return any(name == p or (("*" in p or "?" in p) and fnmatch.fnmatchcase(name, p)) for p in self.projects)

    def write_roots(self) -> list[Path]:
        """Folders where the server may write files."""
        return [r.expanduser().resolve() for r in (self.output_dir, self.data_dir, Path(tempfile.gettempdir()), *self.allowed_dirs)]

    def roots(self) -> Any:
        """The named roots (W.1): footage (read-only), work, outputs, scratch, and delivery when set."""
        from .paths import Root, Roots

        work = (self.work_root or self.output_dir / "work").expanduser()
        scratch = self.data_dir / "scratch"
        for d in (work, self.output_dir, scratch):
            d.mkdir(parents=True, exist_ok=True)
        rows = [Root("footage", p.expanduser(), False) for p in self.footage_roots if p.expanduser().is_dir()]
        rows += [Root("work", work, True), Root("outputs", self.output_dir, True), Root("scratch", scratch, True)]
        if self.delivery_root and self.delivery_root.expanduser().is_dir():
            rows.append(Root("delivery", self.delivery_root.expanduser(), True))
        return Roots(rows)

    def subdir(self, name: str) -> Path:
        path = self.output_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def data_subdir(self, name: str) -> Path:
        path = self.data_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path
