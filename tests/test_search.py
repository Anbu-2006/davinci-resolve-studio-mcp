"""The search finds the right tool for an editor's question, and the task list only names real things."""

from __future__ import annotations

import ast
import inspect
import json
import typing
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import registry, search
from resolve_studio_mcp.index import CapabilityIndex

ROOT = Path(__file__).parents[1]
QUERIES = json.loads((ROOT / "tests/evals/queries.json").read_text(encoding="utf-8"))


def literals(hint: Any) -> set[str]:
    """The allowed values of a parameter; empty if any value is allowed."""
    if typing.get_origin(hint) is typing.Annotated:
        return literals(typing.get_args(hint)[0])
    return {str(x) for x in typing.get_args(hint)} if typing.get_origin(hint) is typing.Literal else set()


@pytest.mark.parametrize("task", search.tasks(), ids=lambda t: t["id"])
def test_task_names_a_real_tool_and_real_parameters(task: dict[str, Any], specs: dict[str, registry.ToolSpec]) -> None:
    spec = specs[task["tool"]]
    parameters = inspect.signature(spec.fn).parameters
    hints = typing.get_type_hints(spec.fn, include_extras=True)
    for name, value in task["args"].items():
        assert name in parameters, f"{task['tool']} has no parameter {name}"
        allowed = literals(hints[name])
        assert not allowed or str(value) in allowed, f"{task['tool']} {name}={value} is not one of {sorted(allowed)}"
    assert task["can"] in ("yes", "partly", "no")
    assert task["can"] == "yes" or task.get("how"), "say what to do instead"
    assert len(task["say"]) >= 3


def test_task_ids_are_unique() -> None:
    ids = [t["id"] for t in search.tasks()]
    assert len(ids) == len(set(ids))


def test_every_toolset_is_reachable_through_the_task_list(specs: dict[str, registry.ToolSpec]) -> None:
    used = {s for t in search.tasks() for s in specs[t["tool"]].toolsets}
    assert {s for spec in specs.values() for s in spec.toolsets} <= used


def tools_of(hit: dict[str, Any]) -> set[str]:
    return {hit["tool"]} if "tool" in hit else set(hit.get("tools", []))


def score(index: CapabilityIndex, part: str) -> tuple[float, float, float]:
    ranks = []
    for question, wanted in QUERIES[part]:
        hits = index.search(question, 8)
        ranks.append(next((n for n, h in enumerate(hits, 1) if tools_of(h) & set(wanted)), 0))
    n = len(ranks)
    return sum(r == 1 for r in ranks) / n, sum(0 < r <= 5 for r in ranks) / n, sum(1 / r for r in ranks if r) / n


def test_questions_only_want_real_tools(specs: dict[str, registry.ToolSpec]) -> None:
    for part in ("tune", "held_out"):
        for question, wanted in QUERIES[part]:
            assert wanted and set(wanted) <= set(specs), question
    asked = [q for part in ("tune", "held_out") for q, _ in QUERIES[part]]
    assert len(asked) == len(set(asked))


@pytest.mark.parametrize("which", ["with Resolve's files", "without Resolve's files"])
def test_search_score_stays_high(which: str, index: CapabilityIndex) -> None:
    top1, top5, mrr = score(index if which.startswith("with ") else CapabilityIndex({}), "held_out")
    assert top5 >= 0.90 and top1 >= 0.70 and mrr >= 0.80, (which, round(top1, 2), round(top5, 2), round(mrr, 2))


def test_the_answer_says_what_is_not_possible(box: Any) -> None:
    b = box()
    answer = b.call("capabilities", query="pin a label to the moving car")
    assert "not possible" in answer["note"] and answer["results"][0]["possible"] == "no", answer
    plain = b.call("capabilities", query="make it vertical")
    assert "note" not in plain and plain["results"][0]["tool"] == "reframe_timeline"


def test_a_tool_that_must_be_loaded_first_says_so(box: Any) -> None:
    hit = box().call("capabilities", query="duck the music under the voice")["results"][0]
    assert hit["tool"] == "audio_premix" and hit["load_first"] == "activate_toolset toolset=analysis"


def test_nonsense_does_not_break_the_search(box: Any) -> None:
    b = box()
    for text in ("", "   ", "???", "the of a", "zzzzqqq", "\u0928\u092e\u0938\u094d\u0924\u0947", "x" * 500):
        assert b.call("capabilities", query=text)["ok"], text


def test_code_only_names_methods_of_the_api_file(index: CapabilityIndex) -> None:
    """Rule R1: every 'Class.Method' text in the code is in Resolve's own API file. Without that file: in the shape list we made ourselves."""
    shape = json.loads((ROOT / "tests/fixtures/api_shape.json").read_text(encoding="utf-8"))
    known = {f"{c}.{m}" for c, ms in shape.items() if not c.startswith("_") for m in ms}
    if index.available:
        known = {f"{c}.{m['name']}" for c, i in index.classes.items() for m in i.get("methods", [])}
    classes = {k.split(".")[0] for k in known}
    for path in sorted((ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and registry.API_NAME.match(node.value):
                names, method = node.value.rsplit(".", 1)
                for cls in names.split("|"):
                    if cls in classes:
                        assert f"{cls}.{method}" in known, f"{path.name} line {node.lineno}: {cls}.{method} is not in the API file"


def test_key_tools_are_marked_and_instructions_are_short(box: Any) -> None:
    import asyncio

    from resolve_studio_mcp import server

    tools = asyncio.run(box().server.list_tools())
    marked = {t.name for t in tools if (t.meta or {}).get("anthropic/alwaysLoad")}
    assert marked == set(server.ALWAYS) and 3 <= len(marked) <= 5
    assert len(server.INSTRUCTIONS) < 4096 and "capabilities(query) first" in server.INSTRUCTIONS
    for t in tools:
        assert len(t.description or "") < 4096, t.name


def test_word_list_is_large_and_unambiguous() -> None:
    lines = [x.split() for x in search.SYNONYMS.strip().splitlines()]
    assert sum(len(x) - 1 for x in lines) >= 300
    stems = [search.stem(w) for x in lines for w in x]
    assert len(stems) == len(set(stems)), "a word stands in two lines"
    assert all(search.words(w) == [search.stem(w)] for x in lines for w in x if w.isalpha())
