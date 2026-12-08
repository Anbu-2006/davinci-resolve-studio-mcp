"""The claude.ai Skill (v0.5.0 H.6): resolve-studio-editor, built from the server's own texts (one source) into a zip.

    python -m resolve_studio_mcp.skillzip [out_dir]      (default: dist/)

SKILL.md comes from data/claude_skill/SKILL.template.md with the rules and chat limits of start_here filled in; references/ are
the handover pages (approach, chat limits, approvals, troubleshooting) plus the rules. The top folder name is the skill name.
"""

from __future__ import annotations

import io
import sys
import zipfile
from importlib import resources
from pathlib import Path

NAME = "resolve-studio-editor"


def files() -> dict[str, str]:
    from . import contract, starthere

    data = resources.files("resolve_studio_mcp").joinpath("data")
    template = data.joinpath("claude_skill/SKILL.template.md").read_text(encoding="utf-8")
    rules = "\n".join(f"{n}. {r}" for n, r in enumerate(starthere.RULES, 1))
    limits = "\n".join(f"- {x}" for x in starthere.LIMITS)
    out = {f"{NAME}/SKILL.md": template.replace("{rules}", rules).replace("{limits}", limits)}
    out[f"{NAME}/references/rules.md"] = "# The rules\n\n" + rules + "\n\n" + contract.markdown()
    for f in data.joinpath("handover").iterdir():
        if f.name.endswith(".md") and f.name != "approach.md":
            out[f"{NAME}/references/{f.name}"] = f.read_text(encoding="utf-8")
    return out


def build(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{NAME}-skill.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in sorted(files().items()):
            z.writestr(name, text)
    target.write_bytes(buf.getvalue())
    return target


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist"))
