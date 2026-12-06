"""The training manual: learn, run_recipe, the manual as resources, prompts, and the size rules of skills."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import knowledge, motion_recipes, server

from .test_motion import title
from .test_sessions import one

ROOT = Path(__file__).resolve().parents[1]


def test_the_recipe_pages_are_made_from_the_data(tmp_path: Path) -> None:
    made = motion_recipes.write(tmp_path)
    assert len(made) == 16 and [p.name[7] for p in made] == list("abcdefghijklmnop")
    for p in made:
        shipped = motion_recipes.folder() / p.name
        assert shipped.read_text(encoding="utf-8") == p.read_text(encoding="utf-8"), f"run: python -m resolve_studio_mcp.motion_recipes ({p.name})"
    for r in motion_recipes.RECIPES:
        assert (
            r["tested"] in (motion_recipes.LIVE, motion_recipes.SET_UP, motion_recipes.NOT_YET)
            and r["learned"]
            and r["checks"]
            and r["tags"].startswith("[")
        )


def test_learn_lists_and_reads(box: Any) -> None:
    b = box()
    index = b.call("learn")
    assert "motion-graphics" in index["topics"] and len(index["recipes"]) == 16
    quick = b.call("learn", topic="motion-graphics")
    assert quick["level"] == "quick" and "five rules" in quick["markdown"].lower() and "level='full'" in quick["markdown"]
    full = b.call("learn", topic="motion-graphics", level="full")
    assert full["markdown"].count("\n") > quick["markdown"].count("\n")
    for topic in ("easing", "fusion-basics", "node-cookbook", "motion-rubric", "recipe-a-pop-reveal", "a-pop-reveal", "shortform-vertical"):
        assert b.call("learn", topic=topic)["ok"], topic
    assert "Did you mean" in b.call("learn", topic="easeing")["error"]["fix"]


def test_the_manual_is_a_resource_too(box: Any) -> None:
    b = box()

    async def read(uri: str) -> str:
        found = await b.server.read_resource(uri)
        return str(list(found)[0].content)

    assert "out_back" in asyncio.run(read("resolve-studio://manual/easing"))
    assert "Recipe A" in asyncio.run(read("resolve-studio://manual/motion-graphics%2Freference%2Frecipe-a-pop-reveal.md"))
    assert "There is no page" in asyncio.run(read("resolve-studio://manual/nothing"))


@pytest.mark.parametrize("recipe", [r["id"] for r in motion_recipes.RECIPES])
def test_every_recipe_runs(box: Any, recipe: str) -> None:
    b, s, _, fc = title(box)
    out = one(b, "run_recipe", s, recipe=recipe, comp=fc)
    assert out["ok"], out
    assert out["recipe"].startswith(recipe[0].upper()) and out["then"] and out["checks"] and out["spec"]


def test_a_recipe_takes_changes_and_says_what_is_wrong(box: Any) -> None:
    b, s, comp, fc = title(box, style={"Size": 0.2})
    out = one(b, "run_recipe", s, recipe="a", comp=fc, params={"duration": 8, "amount": 0.2})
    assert out["curves"]["Template.Size"][""][0]["overshoot_percent"] == 20.0 and sorted(comp.FindTool("Template").links["Size"].keys) == [0.0, 8.0]
    assert one(b, "run_recipe", s, recipe="z", comp=fc)["error"]["code"] == "NOT_FOUND"
    assert one(b, "run_recipe", s, recipe="a", comp=fc, params={"colour": 1})["error"]["code"] == "BAD_ARGUMENTS"


def test_the_motion_prompts(box: Any) -> None:
    b = box()
    names = {p.name for p in asyncio.run(b.server.list_prompts())}
    assert {"make_motion_title", "review_my_animation", "build_vertical_short"} <= names
    text = asyncio.run(b.server.get_prompt("make_motion_title", {"text": "HI"})).messages[0].content.text
    assert "begin_work_session" in text and "preview_animation" in text and "HI" in text


def test_status_says_where_to_start(box: Any) -> None:
    out = box().call("status")
    assert "learn topic='motion-graphics'" in out["start_here"][0]


def test_size_rules_of_the_manual() -> None:
    for name, text in knowledge.skills().items():
        if name.endswith("SKILL.md") or "/" not in name:
            assert text.count("\n") < 500, name
        assert name.count("/") <= 2, name  # skill/reference/file.md: one level deep
    assert knowledge.skills()["motion-graphics"].count("\n") < 300
    assert len(server.INSTRUCTIONS) < 4096


def test_descriptions_are_small_and_say_what_first(box: Any) -> None:
    tools = asyncio.run(box().server.list_tools())
    for t in tools:
        assert len(t.description or "") < 16384, t.name
    for name in ("animate", "set_keys", "preview_animation", "place_title", "fusion_build", "begin_work_session", "learn", "run_recipe"):
        first = next(t.description for t in tools if t.name == name)[:200].lower()
        word = {
            "animate": "animate",
            "set_keys": "keyframes",
            "preview_animation": "motion",
            "place_title": "title",
            "fusion_build": "fusion",
            "begin_work_session": "work session",
            "learn": "manual",
            "run_recipe": "recipe",
        }[name]
        assert word in first, (name, first)


def test_the_manual_alone_is_enough_for_recipe_a(box: Any) -> None:
    """A new AI reads status and learn, then does the six calls of the table as written: recipe A, verified, one approval."""
    import ast
    import re

    from resolve_studio_mcp import approval

    b = box(toolsets=("core", "edit", "fusion", "vision"))
    asked: list[str] = []
    b.rt.window = lambda title, text: (asked.append(text), ("yes", approval.IN_WINDOW))[1]
    status = b.envelope("status")["result"]
    assert "learn topic='motion-graphics'" in status["start_here"][0]
    table = b.call("learn", topic="motion-graphics")["markdown"].split("## The fast way: 6 calls")[1].split("\n## ")[0]
    rows = re.findall(r"^\| \d \| `resolve-studio:(\w+)([^`]*)`", table, re.M)
    assert [r[0] for r in rows] == ["status", "begin_work_session", "place_title", "animate", "preview_animation", "end_work_session"]
    have = {"tl:...": status["resolve"]["timeline"]["handle"]}
    calls, out = [], {}
    for name, rest in rows:
        args: dict[str, Any] = {}
        for key, value in re.findall(r"(\w+)=('[^']*'|\[[^\]]*\]|\S+)", rest):
            v = ast.literal_eval(value) if value[0] in "'[" or value[0].isdigit() else value
            if v == "...":
                v = have["session"]
            args[key] = [have.get(x, x) for x in v] if isinstance(v, list) else have.get(v, v)
        out = b.envelope(name, **args)
        calls.append(name)
        assert out["ok"], (name, out)
        r = out["result"]
        if name == "begin_work_session":
            have["session"] = r["session"]
        if name == "place_title":
            have["fc:..."] = r["comp"]
        if name == "animate":
            assert out["verification"] == "verified" and r["curves"]["Template.Size"][""][0]["overshoot_percent"] == 8.0
        if name == "preview_animation":
            assert len(out["_images"]) == 1
    assert len(calls) == 6 and len(asked) == 1 and out["result"]["changes_made"] == 2
