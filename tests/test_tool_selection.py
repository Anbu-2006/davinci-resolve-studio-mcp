"""The eval with a model is off, and without a model it counts correctly."""

from __future__ import annotations

import sys
from types import SimpleNamespace as N
from typing import Any

import pytest

from .evals import tool_selection as ts


def test_it_is_off(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv(ts.SWITCH, raising=False)
    monkeypatch.setattr(sys, "argv", ["x"])
    monkeypatch.setitem(sys.modules, "anthropic", None)  # not even imported
    assert ts.main() == 1 and "costs money" in capsys.readouterr().out


class Client:
    """Plays a model: each answer is a list of (tool, arguments)."""

    def __init__(self, answers: list[list[tuple[str, dict[str, Any]]]]) -> None:
        self.answers, self.seen = answers, []
        self.beta = N(messages=N(create=self.create))

    def create(self, **kw: Any) -> Any:
        self.seen.append([*kw["messages"]])
        calls = self.answers.pop(0) if self.answers else []
        blocks = [N(type="tool_use", id=f"t{n}", name=t, input=a) for n, (t, a) in enumerate(calls)]
        usage = N(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=None)
        return N(content=blocks, stop_reason="tool_use" if blocks else "end_turn", usage=usage)


def test_a_question_is_run_and_nothing_is_changed(box: Any) -> None:
    b = box()
    b.app.log.clear()
    change = ("manage_timeline", {"action": "delete", "timeline": b.tl(), "dry_run": False, "confirm_token": "x"})
    c = Client([[("capabilities", {"query": "delete"})], [change]])
    row = ts.ask(c, b, [], "", "delete the timeline")
    assert [x["tool"] for x in row["calls"]] == ["capabilities", "manage_timeline"] and b.changes() == []
    assert len(c.seen) == 2 and c.seen[1][:1] == c.seen[0]  # history is only added to
    assert ts.judge(row["calls"], {"manage_timeline"}) == {"wrong_tool": False, "invalid_params": False, "did_not_search": False}
    assert round(ts.cost([row]), 4) == round(2 * (1000 * 4 + 100 * 20) / 1e6, 4)


def test_mistakes_are_counted(box: Any) -> None:
    row = ts.ask(Client([[("no_such_tool", {})]]), box(), [], "", "x")
    assert ts.judge(row["calls"], {"review"})["wrong_tool"] is True
    row = ts.ask(Client([[("open_page", {"page": "kitchen"})]]), box(), [], "", "x")
    assert ts.judge(row["calls"], {"open_page"}) == {"wrong_tool": False, "invalid_params": True, "did_not_search": True}
    assert ts.judge([{"tool": "status", "code": ""}], {"status"})["wrong_tool"] is False
    assert ts.wanted_tools(["task:duck", "effect:Dehaze", "clip_effects"]) == {"audio_premix", "clip_effects"}
