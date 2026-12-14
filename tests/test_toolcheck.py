"""The tool surface rules (v0.5.0 2.2): the lint is green and tools.lock.json matches the tools."""

from __future__ import annotations

from resolve_studio_mcp import toolcheck


def test_the_tool_lint_is_green() -> None:
    assert toolcheck.lint() == []


def test_the_lint_sees_every_registered_tool() -> None:
    """Tools behind switches that are off by default (network, launch, background UI) are linted and locked too."""
    from resolve_studio_mcp import registry

    seen = {t.name for t in toolcheck.tools()}
    assert set(registry.load_all()) - seen == set()


def test_tools_lock_matches() -> None:
    assert toolcheck.lock(write=False) == []


def test_the_lint_catches_orders_and_long_names() -> None:
    assert toolcheck.ORDER.search("Call this first. Shows the status")
    assert toolcheck.ORDER.search("use status first to see")
    assert not toolcheck.ORDER.search("Lists the timelines of the open project, first the newest")
    assert not toolcheck.NAME.match("a_tool_name_that_is_far_too_long") and toolcheck.NAME.match("start_here")


def test_no_shell_in_the_server() -> None:
    """MCP05 / R38: outside programs run as argument lists, never through a shell."""
    import re
    from pathlib import Path

    src = Path(toolcheck.__file__).parent
    hits = [f"{p.name}:{n}" for p in src.rglob("*.py") for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if re.search(r"shell\s*=\s*True|os\.system\(|os\.popen\(", line)]  # fmt: skip
    assert hits == []
