"""GAP 26: the handle table is a bounded speed-up; an evicted handle still works (found again by its id)."""

from __future__ import annotations

from typing import Any

from resolve_studio_mcp.handles import HandleTable


def test_the_handle_table_stays_small_and_evicted_handles_still_work(box: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(HandleTable, "LIMIT", 3)
    b = box()
    first = b.item(0)
    for _ in range(5):
        b.call("list_timelines")
        b.call("get_timeline")
    assert len(b.rt.handles._cache) <= 3
    assert b.call("get_item", item=first)["ok"]  # found again by its unique id
