"""Phase 7.1: the editor's contract has ONE source; every copy (learn, the server instructions, the router skill) agrees."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from resolve_studio_mcp import contract
from resolve_studio_mcp.server import INSTRUCTIONS

ROOT = Path(__file__).resolve().parents[1]


def test_twelve_lines_each_with_a_real_checking_tool(specs: dict[str, Any]) -> None:
    assert len(contract.CONTRACT) == 12
    for rule, tools in contract.CONTRACT:
        named = [t.strip() for t in re.sub(r" \([^)]*\)", "", tools).split(", ")]
        assert all(n in specs for n in named), (rule, named)


def test_every_copy_agrees(box: Any) -> None:
    assert contract.compact() in INSTRUCTIONS and len(INSTRUCTIONS) <= 4096
    page = box().call("learn", topic="contract")
    assert page["markdown"] == contract.markdown()
    for skill in (
        ROOT / "src/resolve_studio_mcp/data/skills/resolve-studio/SKILL.md",
        ROOT / "plugins/resolve-studio/skills/resolve-studio/SKILL.md",
    ):
        text = skill.read_text(encoding="utf-8")
        assert all(f"- {line}" in text for line in contract.lines()), skill
