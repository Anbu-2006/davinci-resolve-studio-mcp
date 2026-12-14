"""Help pages, the search with its filters, resources, examples, and the optional search by meaning."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import re
import sys
import typing
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from pydantic import TypeAdapter

from resolve_studio_mcp import catalog, docpages, embed, examples, indexer, registry, search, server
from resolve_studio_mcp.index import CapabilityIndex

ROOT = Path(__file__).resolve().parents[1]
NOTES = docpages.notes("tools")


def entry(entry_id: str, label: str, kind: str = "effect", **kw: Any) -> dict[str, Any]:
    return {
        "id": entry_id,
        "kind": kind,
        "label": label,
        "page": ["edit"],
        "aliases": [],
        "params": [],
        "routes": [{"tier": 1, "via": "api", "executor": "clip_effects", "call_template": "clip_effects action=add", "verifier": "read back"}],
        "pitfalls": [],
        "requirements": {},
        "status": {"live_result": "untested", "tested_build": "21.2.0.6"},
        "provenance": {},
        "what": "",
        "when_to_use": "",
        "when_not": "",
        "doc_ref": "",
        "no_route_reason": "",
        "workaround": "",
        **kw,
    }


def real_catalog() -> Path | None:
    """The catalog that tools/catalog/build.py made on this computer, if there is one."""
    return catalog.find(Path(os.environ.get("LOCALAPPDATA", "")) / "resolve-studio-mcp" / "catalog", indexer.stub_sha())


@pytest.fixture
def small_catalog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CapabilityIndex:
    """A catalog of our own with a few entries."""
    import sqlite3

    sha = "a" * 64
    db = sqlite3.connect(tmp_path / f"21-{sha[:12]}.sqlite")
    db.execute("create table entries (id text primary key, kind text, source text, data text)")
    rows = [
        entry("effect:video/ofx/Resolve FX/Gaussian Blur", "Gaussian Blur"),
        entry("effect:video/x/Zorbifier", "Zorbifier"),
        entry(
            "fusion_input:Blur.XBlurSize",
            "XBlurSize",
            "fusion_input",
            page=["fusion"],
            params=[{"id": "XBlurSize", "type": "Number", "default": "1"}],
        ),
        entry("feature:m/1", "Sky Replacer", "feature", routes=[], no_route_reason="No script for it.", workaround="By hand.", page=["color"]),
    ]
    db.executemany("insert into entries values (?, ?, '', ?)", [(r["id"], r["kind"], json.dumps(r)) for r in rows])
    db.commit()
    db.close()
    monkeypatch.setattr(indexer, "stub_sha", lambda *a: sha)
    index = CapabilityIndex({})
    index.catalog_dir = tmp_path
    return index


# ------------------------------------------------------------------------------------ written notes
def test_every_tool_has_a_written_page(specs: dict[str, registry.ToolSpec]) -> None:
    assert set(NOTES) == set(specs)
    for name, n in NOTES.items():
        assert n["when"] and n["when_not"] and n["verify"] and 1 <= len(n["examples"]) <= 3, name


@pytest.mark.parametrize("name", sorted(NOTES))
def test_examples_fit_the_tool(name: str, specs: dict[str, registry.ToolSpec]) -> None:
    fn = specs[name].fn
    hints = typing.get_type_hints(fn, include_extras=True)
    parameters = {k: p for k, p in registry.signature_without_ctx(fn)[0].parameters.items() if k in hints}
    for e in NOTES[name]["examples"]:
        for k, v in e.items():
            TypeAdapter(hints[k]).validate_python(v)
        assert not [k for k, p in parameters.items() if p.default is inspect.Parameter.empty and k not in e], e


@pytest.mark.parametrize("name", sorted(NOTES))
def test_examples_make_sense_to_the_tool(name: str, box: Any) -> None:
    """Every example runs on the stand-in: it may be refused, but never as a wrong call."""
    for e in NOTES[name]["examples"]:
        b = box(projects=["*"])
        text = json.dumps(e)
        for mark, real in {
            "ti:1": b.item(),
            "ti:2": b.item(),
            "ti:3": b.item(),
            "mpi:1": "A.mov",
            "mpi:2": "B.mov",
            "mpi:3": "sound.wav",
            "tl:1": b.tl(),
            "fc:1": f"fc:{b.title()[3:]}:Composition 1",
        }.items():
            text = text.replace(f'"{mark}"', f'"{real}"')
        result = b.call(name, **json.loads(text))
        assert result.get("ok") or result["error"]["code"] not in ("BAD_ARGUMENTS", "INTERNAL"), (e, result["error"])


def test_the_example_plan_is_a_valid_plan() -> None:
    from resolve_studio_mcp import editplan

    assert [p for p in editplan.validate(NOTES["edit_plan"]["examples"][0]["plan"]) if p.level == "error"] == []


def test_enough_entries_have_a_written_page() -> None:
    assert len(docpages.notes("entries")) + len(search.tasks()) >= 300
    for key, n in docpages.notes("entries").items():
        assert re.fullmatch(r"[a-z_]+:.+", key) and n["what"] and n["when"] and n["when_not"], key


def test_written_names_are_in_the_catalog() -> None:
    path = real_catalog()
    if path is None:
        pytest.skip("needs the catalog of this computer")
    rows = catalog.rows(path, ("effect", "transition", "title", "fusion_tool", "render_format"))
    known = {f"{r['kind']}:{r['label']}" for r in rows} | {r["id"] for r in rows}
    assert not set(docpages.notes("entries")) - known


# ------------------------------------------------------------------------------------ pages
def test_tool_pages_have_all_parts(specs: dict[str, registry.ToolSpec]) -> None:
    for name in specs:
        text = docpages.page(CapabilityIndex({}), f"tool:{name}")["markdown"]  # type: ignore[index]
        for part in ("## When to use", "## When not", "## Before you call", "## Examples", "## How to check", "## Live status"):
            assert part in text, (name, part)
        assert "Auto-generated" not in text
    text = docpages.page(CapabilityIndex({}), "tool:ui_screen")["markdown"]  # type: ignore[index]
    assert "RESOLVE_STUDIO_MCP_ENABLE_UI=1" in text and "(number; at least 0" in text


def test_task_pages() -> None:
    for t in search.tasks():
        page = docpages.page(CapabilityIndex({}), f"task:{t['id']}")
        assert page and t["what"] in page["markdown"] and t["tool"] in page["markdown"]


def test_catalog_pages(small_catalog: CapabilityIndex) -> None:
    written = docpages.page(small_catalog, "effect:video/ofx/Resolve FX/Gaussian Blur")["markdown"]  # type: ignore[index]
    assert "Smooth blur" in written and "## When not" in written and "Auto-generated" not in written
    auto = docpages.page(small_catalog, "effect:video/x/Zorbifier")["markdown"]  # type: ignore[index]
    assert "Auto-generated" in auto and "clip_effects action=add" in auto and "untested" in auto
    none = docpages.page(small_catalog, "feature:m/1")["markdown"]  # type: ignore[index]
    assert "No way from here. No script for it." in none and "Instead: By hand." in none
    assert "XBlurSize" in docpages.page(small_catalog, "fusion_input:Blur.XBlurSize")["markdown"]  # type: ignore[index]
    assert docpages.page(small_catalog, "effect:nothing") is None and docpages.page(small_catalog, "x") is None


def test_every_entry_of_the_real_catalog_has_a_page() -> None:
    path = real_catalog()
    if path is None:
        pytest.skip("needs the catalog of this computer")
    import sqlite3

    db = sqlite3.connect(path)
    count = 0
    for (data,) in db.execute("select data from entries"):
        e = json.loads(data)
        text = docpages.catalog_page(e)
        assert text.startswith(f"# {e['label']}") and "## How to call" in text and "## Live status" in text, e["id"]
        count += 1
    db.close()
    assert count > 20000


def test_every_hit_has_a_page(index: CapabilityIndex) -> None:
    for h in index.browse("", ["task", "tool", "map_feature"], "", "", "") + index.search("blur", 50):
        assert docpages.page(index, h["id"]), h["id"]


# ------------------------------------------------------------------------------------ search and guide
def test_filters_detail_and_pages_of_results(box: Any, small_catalog: CapabilityIndex, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    monkeypatch.setattr(b.server.rt, "_index", small_catalog)
    names = b.call("capabilities", query="blur", kinds=["effect"], detail="name")["results"]
    assert names == ["effect:video/ofx/Resolve FX/Gaussian Blur"]
    assert {r["kind"] for r in b.call("capabilities", kinds=["effect"], limit=50)["results"]} == {"effect"}
    assert b.call("capabilities", query="XBlurSize", kinds=["fusion_input"])["results"][0]["id"] == "fusion_input:Blur.XBlurSize"
    none_ids = [r["id"] for r in b.call("capabilities", kinds=["feature"], route="none", limit=100)["results"]]
    assert "feature:m/1" in none_ids  # the fake catalog's hand-off feature
    assert all(i == "feature:m/1" or i.startswith("card:") for i in none_ids)  # plus shipped cards whose best route is hand-off
    assert b.call("capabilities", kinds=["effect"], page="color")["results"] == []
    assert b.call("capabilities", kinds=["effect"], status="passed")["results"] == []
    full = b.call("capabilities", query="gaussian blur", kinds=["effect"], detail="full")["results"][0]
    assert full["markdown"].startswith("# Gaussian Blur")
    first = b.call("capabilities", kinds=["tool"], limit=5)
    second = b.call("capabilities", kinds=["tool"], limit=5, cursor=first["next_cursor"])
    ids = [r["id"] for r in first["results"] + second["results"]]
    assert len(set(ids)) == 10 and all(i.startswith("tool:") for i in ids)
    assert b.call("guide", topic="effect:video/x/Zorbifier")["markdown"].startswith("# Zorbifier")


def test_every_short_hit_says_what_how_and_status(box: Any) -> None:
    for query in ("make it vertical", "blur", "export prores", "timeline marker", "pin text to a moving car"):
        for r in box().call("capabilities", query=query, limit=10)["results"]:
            assert r["id"] and r["what"] and r["route"] and r["call"] and r["live"], r


def test_guide_and_resource_give_the_same_text(box: Any) -> None:
    b = box()

    def read(entry_id: str) -> str:
        return next(iter(asyncio.run(b.server.read_resource(f"resolve-studio://cap/{quote(entry_id, safe='')}")))).content

    for entry_id in ("tool:render_timeline", "task:split-clip"):
        assert read(entry_id) == b.call("guide", topic=entry_id)["markdown"]
    assert "There is no entry" in read("effect:video/none/x y")


def test_resources_are_listed(box: Any, specs: dict[str, registry.ToolSpec]) -> None:
    s = box().server
    listed = {str(r.uri) for r in asyncio.run(s.list_resources())}
    assert {f"resolve-studio://cap/{quote(f'tool:{n}', safe='')}" for n in specs} <= listed
    assert len([u for u in listed if "/cap/task" in u]) == len(search.tasks())
    assert any("cap/{entry}" in t.uriTemplate for t in asyncio.run(s.list_resource_templates()))


# ------------------------------------------------------------------------------------ what the AI app sees
def test_descriptions_are_short_enough_and_examples_are_shown(box: Any) -> None:
    b = box()
    b.server.toolsets |= set(registry.TOOLSETS)
    b.server._load_tools()
    tools = {t.name: t for t in asyncio.run(b.server.list_tools())}
    for t in tools.values():
        early = bool(set(registry.load_all()[t.name].toolsets) & {"core", "edit"})
        assert len(t.description or "") < (4096 if early else 16384), t.name
        assert (t.description or "").split(".")[0], t.name
    for name in server.SHOW_EXAMPLES:
        assert "Examples: " in (tools[name].description or "") and tools[name].inputSchema["examples"] == NOTES[name]["examples"], name


def test_instructions() -> None:
    assert len(server.INSTRUCTIONS) < 4096
    text = server.INSTRUCTIONS
    assert "for ANY job, call capabilities(query) first" in text and "If capabilities says no direct route, read the workaround" in text
    assert text.index("capabilities(query) first") < text.index("state_snapshot")  # search before looking around (model eval, 2026-12-04)


def test_generic_executors_are_there(specs: dict[str, registry.ToolSpec]) -> None:
    assert {
        "call",
        "batch",
        "fusion_call",
        "fusion_action",
        "clip_effects",
        "file_apply",
        "keyboard_command",
        "menu",
        "ui_screen",
        "external_render",
    } <= set(specs)


def test_live_status_is_from_the_report() -> None:
    sys.path.insert(0, str(ROOT / "tools/catalog"))
    import live_tools

    assert live_tools.read((ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8")) == docpages.live_tools()
    assert docpages.live_of("no_such_tool") == "not tried live"


# ------------------------------------------------------------------------------------ search by meaning
class FakeMeaning:
    """Answers like the model: fixed examples."""

    def __init__(self, best: list[tuple[int, float]]) -> None:
        self.best, self.proc, self.dead = best, object(), False

    def near(self, query: str, limit: int) -> list[tuple[int, float]]:
        return self.best


def test_meaning_finds_what_the_words_do_not_say() -> None:
    index = CapabilityIndex({})
    assert index.search("zzz qqq", 3) == []
    n = next(n for n, (_, a) in enumerate(examples.pairs()) if a == ("task:duck",))
    index.meaning = FakeMeaning([(n, 0.9)])
    assert index.search("zzz qqq", 3)[0]["id"] == "task:duck"
    assert index.search("zzz qqq", 3, ("tool",)) == []  # only the kinds that were asked for
    index.meaning = FakeMeaning([])  # not ready yet: by words
    assert index.search("duck the music", 3)[0]["id"] == "task:duck"


def test_an_example_can_be_left_out_for_the_measurement() -> None:
    index = CapabilityIndex({})
    question = next(q for q, a in examples.pairs() if a == ("task:duck",))
    with_it = index.search(question, 1)[0]["score"]
    index.skip = question.lower()
    assert index.search(question, 1)[0]["score"] < with_it


def test_a_model_with_other_bytes_is_not_kept(tmp_path: Path, box: Any) -> None:
    config = box().config
    assert embed.download(config, lambda url: b"something else") is False and not embed.installed(config)


def test_without_the_model_the_search_uses_words(box: Any) -> None:
    b = box()
    assert embed.Meaning.of(b.config) is None and b.server.rt.index.meaning is None


def test_a_broken_worker_never_breaks_the_search(tmp_path: Path) -> None:
    for program in (tmp_path / "no-python.exe", Path(sys.executable)):  # missing, and one without the model
        index = CapabilityIndex({})
        index.meaning = embed.Meaning(program, tmp_path)
        assert index.search("duck the music", 3)[0]["id"] == "task:duck"
        index.meaning.stop()
