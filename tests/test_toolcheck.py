"""The tool surface rules (v0.5.0 2.2): the lint is green and tools.lock.json matches the tools."""

from __future__ import annotations

from resolve_studio_mcp import toolcheck


def test_the_tool_lint_is_green() -> None:
    assert toolcheck.lint() == []


def test_tools_lock_matches() -> None:
    assert toolcheck.lock(write=False) == []


def test_the_lint_catches_orders_and_long_names() -> None:
    assert toolcheck.ORDER.search("Call this first. Shows the status")
    assert toolcheck.ORDER.search("use status first to see")
    assert not toolcheck.ORDER.search("Lists the timelines of the open project, first the newest")
    assert not toolcheck.NAME.match("a_tool_name_that_is_far_too_long") and toolcheck.NAME.match("start_here")
