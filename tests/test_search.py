"""The search finds the right tool for an editor's question, and the task list only names real things."""

from __future__ import annotations

import ast
import inspect
import json
import typing
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import examples, registry, search
from resolve_studio_mcp.index import CapabilityIndex
from tests.evals import retrieval

ROOT = Path(__file__).parents[1]
PARTS = ("tune", "held_out", "fresh")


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


def test_questions_only_want_real_answers(specs: dict[str, registry.ToolSpec]) -> None:
    known = {f"task:{t['id']}" for t in search.tasks()}
    rows = [r for part in PARTS for r in retrieval.QUERIES[part]]
    for question, wanted, _ in rows:
        assert wanted and all(w in specs or w in known or w.split(":")[0] in ("effect", "fusion_tool", "transition", "title") for w in wanted), (
            question
        )
    asked = [r[0].lower() for r in rows]
    assert len(asked) == len(set(asked)) and len(asked) >= 600
    assert sum(len(retrieval.QUERIES[p]) for p in ("held_out", "fresh")) / len(asked) >= 0.30


def test_the_examples_are_the_practice_questions_and_nothing_else() -> None:
    data = json.loads((ROOT / "src/resolve_studio_mcp/data/notes/examples.json").read_text(encoding="utf-8"))
    assert data["asked"] == [[q, w] for q, w, _ in retrieval.QUERIES["tune"]], "run python -m tests.evals.retrieval --examples"
    assert set(data["phrases"]) <= {f"task:{t['id']}" for t in search.tasks()}
    secret = {r[0].lower() for p in ("held_out", "fresh") for r in retrieval.QUERIES[p]}
    assert not [q for q, _ in examples.pairs() if q.lower() in secret]
    assert retrieval.leaks() == []


# Words only, as on a computer without the small model. The goals are top 5 0.90, top 1 0.70, MRR 0.80. The held-out MRR is 0.79 without the
# model: a missed goal (docs/EVAL_REPORT.md), so this is the floor that it must not fall under.
FLOOR = {"held_out": (0.70, 0.89, 0.78), "fresh": (0.80, 0.94, 0.87)}


@pytest.mark.parametrize("part", FLOOR)
@pytest.mark.parametrize("which", ["with Resolve's files", "without Resolve's files"])
def test_search_score_stays_high(which: str, part: str, index: CapabilityIndex) -> None:
    rows = retrieval.ranks(index if which.startswith("with ") else CapabilityIndex({}), part)
    s = retrieval.score([r for r in rows if r[1] != "motion"])  # the motion questions have their own floor below
    assert s["top1"] >= FLOOR[part][0] and s["top5"] >= FLOOR[part][1] and s["mrr"] >= FLOOR[part][2], (which, s)


def test_the_answer_says_what_is_not_possible(box: Any) -> None:
    b = box()
    answer = b.call("capabilities", query="add a serial node to the grade")
    assert "not possible" in answer["note"] and answer["results"][0]["possible"] == "no", answer
    # tracking was 'not possible' until 0.4.1: a script can run the PlanarTracker (live, 21.2.0.6), not the point Tracker
    track = b.call("capabilities", query="pin a label to the moving car")
    assert track["results"][0]["possible"] == "partly" and "planar_track" in json.dumps(track["results"][0]), track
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


# ------------------------------------------------------------------------------------ motion
MOTION_FLOOR = (0.76, 0.90)  # words only (0.778, 0.911); with the small model the held-out motion questions reach 0.80 and 0.98 (docs/EVAL_REPORT.md)


def test_motion_questions_find_motion_tools(index: CapabilityIndex) -> None:
    rows = [r for r in retrieval.ranks(index, "held_out") if r[1] == "motion"]
    s = retrieval.score(rows)
    assert len(rows) == 45 and s["top1"] >= MOTION_FLOOR[0] and s["top5"] >= MOTION_FLOOR[1], s


def test_a_fixed_value_is_never_first_for_motion(box: Any) -> None:
    b = box()
    for q in (
        "keyframe opacity of a clip on the edit page",
        "make the title pop in with overshoot",
        "slide the text up with easing",
        "zoom in slowly on her face",
    ):
        out = b.call("capabilities", query=q)
        assert out["results"][0].get("tool") not in ("set_item", "insert_element", "fusion_templates"), (q, out["results"][0])
        assert "animate" in out["for_motion"], q
    plain = b.call("capabilities", query="set the opacity to 50 percent")
    assert "for_motion" not in plain


def test_every_tool_hit_shows_a_real_call(box: Any) -> None:
    hit = next(r for r in box().call("capabilities", query="pop in a title with overshoot")["results"] if r.get("tool") == "animate")
    assert hit["call"].startswith("animate(comp=") and "preset=" in hit["call"]


def test_motion_words_are_not_everywhere() -> None:
    from resolve_studio_mcp import motion_intent

    for q in (
        "fade in the music",
        "add a serial node",
        "slow motion",
        "stabilize shaky footage",
        "animated logo with alpha",
        "move the interview to track 3",
        "make the colors pop",
        "track a moving car",
    ):
        assert not motion_intent.wants_motion(q), q
    for q in ("make the title bounce in", "keyframes with bezier handles", "letters one by one", "ease out cubic on the hook"):
        assert motion_intent.wants_motion(q), q


def test_capabilities_agree_with_the_coverage_matrix(box: Any) -> None:
    """0.4.1: the search and docs/COVERAGE_MATRIX.md say the same. A task that says it can be done must not lead to a tool whose features
    are only reachable by hand, and every answer carries the live status of its tool."""
    from resolve_studio_mcp import live_reach

    wrong = []
    for t in search.tasks():
        seen = live_reach.live(t.get("tool"))
        if seen and t["can"] in ("yes", "partly") and seen["status"] in ("ui_only", "person_only"):
            wrong.append((t["id"], t["tool"], seen))
    assert not wrong
    hit = box().call("capabilities", query="track the drawer so the label follows")["results"]
    assert any("planar_track" in (r.get("tool"), r.get("id")[5:]) and r.get("coverage", {}).get("status") for r in hit), hit
