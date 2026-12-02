"""Copy the skills of the package into the Claude Code plugin. A test checks that both are the same."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, DEST = ROOT / "src/resolve_studio_mcp/data/skills", ROOT / "plugins/resolve-studio/skills"


def main() -> None:
    shutil.rmtree(DEST, ignore_errors=True)
    for f in SRC.rglob("*.md"):
        to = DEST / f.relative_to(SRC)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
    print(len(list(DEST.glob("*/SKILL.md"))), "skills copied")


if __name__ == "__main__":
    main()
