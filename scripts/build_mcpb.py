"""Build the one-click extension for the Claude desktop app: dist/resolve-studio-mcp-<version>.mcpb

    python scripts/build_mcpb.py

A .mcpb file is a zip. It holds the manifest, the icon and this project's own source; Claude Desktop's uv installs Python and the
packages from pyproject.toml on the first start (needs internet once).
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def contents() -> dict[str, Path]:
    files = {"manifest.json": ROOT / "mcpb" / "manifest.json", "icon.png": ROOT / "mcpb" / "icon.png"}
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        files[name] = ROOT / name
    for f in sorted((ROOT / "src").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            files[f.relative_to(ROOT).as_posix()] = f
    return files


def build(out: Path | None = None) -> Path:
    version = json.loads((ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8"))["version"]
    out = out or ROOT / "dist" / f"resolve-studio-mcp-{version}.mcpb"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in contents().items():
            z.write(path, name)
    return out


if __name__ == "__main__":
    made = build()
    print(made, made.stat().st_size, "bytes")
