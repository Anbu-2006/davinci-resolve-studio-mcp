"""One help page for every entry: tools, tasks, and everything in the local catalog (effects, commands, settings, API methods, ...).

Written parts are in data/notes (our own words). The rest is put together from the tool's schema, the catalog and the known problems.
Pages without a written part say so: "Auto-generated".
"""

from __future__ import annotations

import inspect
import json
import typing
from functools import cache
from importlib import resources
from typing import Annotated, Any

from pydantic import TypeAdapter

from . import catalog, indexer, knowledge
from .index import CapabilityIndex

KIND_WORDS = {
    "effect": "An effect for a clip.",
    "transition": "A transition between two clips.",
    "title": "A ready title.",
    "generator": "A picture that Resolve makes itself, such as a background.",
    "render_format": "A file format for rendering.",
    "render_codec": "A codec for rendering.",
    "preset": "A saved preset.",
    "keyboard_command": "A command that can have a key.",
    "menu_item": "A command in Resolve's menus.",
    "fusion_action": "An action of Fusion.",
    "fusion_tool": "A tool for Fusion compositions.",
    "fusion_input": "One setting of a Fusion tool.",
    "setting_key": "One setting of the scripting API.",
    "api_method": "One method of Resolve's scripting API.",
    "feature": "A part of Resolve that its manual describes.",
    "ai_feature": "An AI feature of Resolve.",
    "native_mcp_tool": "A tool of Blackmagic's own MCP server.",
    "doc": "A section of Resolve's documentation on this computer.",
}


@cache
def notes(name: str) -> dict[str, dict[str, Any]]:
    return dict(json.loads(resources.files("resolve_studio_mcp.data").joinpath(f"notes/{name}.json").read_text(encoding="utf-8")))


@cache
def live_tools() -> dict[str, Any]:
    """What the last live test found, per tool (made by tools/catalog/live_tools.py from docs/LIVE_TEST_REPORT.md)."""
    return dict(json.loads(resources.files("resolve_studio_mcp.data").joinpath("live_tools.json").read_text(encoding="utf-8")))


def note_for(entry: dict[str, Any]) -> dict[str, Any]:
    """The written part of a catalog entry: by its id, or by kind and name."""
    own = notes("entries")
    return own.get(entry["id"]) or own.get(f"{entry['kind']}:{entry['label']}") or own.get(f"{entry['kind']}:{entry['id'].split(':', 1)[1]}") or {}


def live_of(tool: str) -> str:
    found = live_tools()["tools"].get(tool)
    return f"{found} on Resolve {live_tools()['build']}, {live_tools()['date']}" if found else "not tried live"


# ------------------------------------------------------------------------------------ text
def section(title: str, *lines: str) -> list[str]:
    body = [x for x in lines if x]
    return [f"## {title}", *body, ""] if body else []


def example(tool: str, args: dict[str, Any]) -> str:
    return f"- `{tool}({', '.join(f'{k}={json.dumps(v, ensure_ascii=False)}' for k, v in args.items())})`"


def parameters(fn: Any) -> list[str]:
    from .registry import signature_without_ctx

    hints = typing.get_type_hints(fn, include_extras=True)
    out = []
    for name, p in signature_without_ctx(fn)[0].parameters.items():
        if name not in hints or name == "confirm":
            continue
        hint = hints[name]
        about = ""
        if typing.get_origin(hint) is Annotated:
            about = next((str(m.description) for m in typing.get_args(hint)[1:] if getattr(m, "description", None)), "")
        schema = TypeAdapter(hint).json_schema()
        options = [x for x in schema.get("anyOf", []) if x.get("type") != "null"]
        schema = {**schema, **(options[0] if len(options) == 1 else {})}
        kind = " | ".join(str(v) for v in schema["enum"] if v != "") if "enum" in schema else str(schema.get("type", "value"))
        limits = [f"{word} {schema[k]}" for k, word in (("minimum", "at least"), ("maximum", "at most")) if k in schema]
        need = "required" if p.default is inspect.Parameter.empty else f"default {p.default!r}" if p.default not in ("", None, []) else "optional"
        out.append(f"- `{name}` ({kind}; {', '.join([*limits, need])})" + (f": {about}" if about else ""))
    return out


def problems(words: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for w in words:
        for q in knowledge.quirks_for(w) if len(w) > 3 else []:
            seen[q["id"]] = f"- {q['what']} {('Instead: ' + q['workaround']) if q.get('workaround') else ''}".strip()
    return list(seen.values())[:6]


# ------------------------------------------------------------------------------------ pages
def tool_page(name: str) -> str | None:
    from . import registry

    spec = registry.load_all().get(name)
    if spec is None:
        return None
    doc, note = " ".join((spec.fn.__doc__ or "").split()), notes("tools").get(name, {})
    methods = sorted(spec.methods)[:8]
    needs = []
    if spec.gate:
        needs.append(f"- Off unless RESOLVE_STUDIO_MCP_{spec.gate.upper()}=1.")
    needs.append(f"- Toolset: {', '.join(spec.toolsets)}." + (" Load it with activate_toolset." if not set(spec.toolsets) & {"core", "edit"} else ""))
    if spec.write and not spec.tokenless:
        needs.append("- Changes something: first a dry run, then the same call with dry_run=false and the confirm_token.")
    if spec.destructive:
        needs.append("- Can delete or overwrite: show the plan to the user first.")
    return "\n".join(
        [
            f"# {name}",
            doc,
            "",
            *section("When to use", note.get("when", "")),
            *section("When not", note.get("when_not", "")),
            *section("Before you call", *needs),
            *section("Parameters", *parameters(spec.fn)),
            *section("Examples", *(example(name, e) for e in note.get("examples", []))),
            *section("Known problems", *problems([name, *(m.split(".")[-1] for m in methods)])),
            *section("How to check", note.get("verify", "")),
            *section("Live status", live_of(name)),
        ]
    )


def task_page(task_id: str) -> str | None:
    from . import search

    t = next((t for t in search.tasks() if t["id"] == task_id), None)
    if t is None:
        return None
    note = notes("tools").get(t["tool"], {})
    can = {"yes": "Possible.", "partly": "Only partly possible.", "no": "Not possible by script."}[t["can"]]
    return "\n".join(
        [
            f"# {t['what']}",
            can + (f" {t['how']}" if t.get("how") else ""),
            "",
            *section("Editors say", ", ".join(t["say"])),
            *section("How to call", example(t["tool"], t["args"]), f"More: guide(topic='tool:{t['tool']}')"),
            *section("When not", note.get("when_not", "")),
            *section("How to check", note.get("verify", "")),
            *section("Live status", live_of(t["tool"])),
        ]
    )


def catalog_page(e: dict[str, Any]) -> str:
    note = note_for(e)
    routes = sorted(e["routes"], key=lambda r: r["tier"])
    lines = [f"# {e['label']}", note.get("what") or e["what"] or KIND_WORDS.get(e["kind"], ""), ""]
    if not note:
        lines += ["_Auto-generated: nobody has written a page for this yet._", ""]
    lines += section("When to use", note.get("when") or e["when_to_use"])
    lines += section("When not", note.get("when_not") or e["when_not"])
    how = []
    for r in routes:
        how.append(f"- {r['via']}: `{r['call_template']}`" + (f" (needs: {'; '.join(r['preconditions'])})" if r.get("preconditions") else ""))
    if not routes:
        how = [f"- No way from here. {e['no_route_reason']}", f"- Instead: {e['workaround']}" if e["workaround"] else ""]
    lines += section("How to call", *how)
    params = []
    for p in e["params"]:
        more = ", ".join(f"{k} {v}" for k, v in p.items() if k not in ("id", "name") and v not in ("", None, []))
        params.append(f"- `{p.get('id') or p.get('name')}`" + (f": {more}" if more else ""))
    lines += section("Parameters", *params[:80])
    lines += section(
        "Known problems", *[f"- {x}" for x in e["pitfalls"]], *problems([e["label"].split(".")[-1]] if e["kind"] == "api_method" else [])
    )
    lines += section("How to check", *dict.fromkeys(r["verifier"] for r in routes if r.get("verifier")))
    facts = [f"Page: {', '.join(e['page'])}." if e["page"] else "", "Only in Resolve Studio." if e["requirements"].get("studio_only") else ""]
    facts.append(f"Since Resolve {e['requirements']['min_version']}." if e["requirements"].get("min_version") else "")
    lines += section("Facts", " ".join(x for x in facts if x), e["doc_ref"])
    lines += section("Live status", f"{e['status'].get('live_result', 'untested')} (Resolve {e['status'].get('tested_build', 'not given')})")
    return "\n".join(lines)


def index_page(index: CapabilityIndex, kind: str, key: str) -> str | None:
    """Without a catalog: what the index knows by itself."""
    if kind == "api_method" and "." in key:
        m = index.method(*key.split(".", 1))
        if m:
            text = f"# {key}\n{m.get('doc') or KIND_WORDS[kind]}\n\n_Auto-generated._\n\n"
            return text + "\n".join(
                [*section("How to call", f"`{m['signature']}`", f"Risk: {m['risk']}."), *section("Known problems", *problems([m["name"]]))]
            )
    if kind == "fusion_tool" and key in index.fusion_tools:
        t, note = index.fusion_tools[key], notes("entries").get(f"fusion_tool:{key}", {})
        text = [f"# {t['name']}", note.get("what") or t.get("summary") or KIND_WORDS[kind], ""]
        text += section("When to use", note.get("when", "")) + section("When not", note.get("when_not", ""))
        return "\n".join([*text, *section("How to call", f"- `edit_fusion op=add_tool tool_id={key}`", f"- Inputs: `fusion_tools tool_id={key}`")])
    if kind == "doc":
        s = index.doc_section(key)
        return f"# {s['title']}\n{s['text']}" if s else None
    if kind == "map_feature":
        f = index.feature(key)
        if f:
            from .index import route_how

            return "\n".join(
                [f"# {f['feature']}", f"On the {f['page']} page.", "", *section("How to call", *(f"- {x}" for x in route_how(f["routes"])))]
            )
    return None


def page(index: CapabilityIndex, entry_id: str) -> dict[str, Any] | None:
    """The help page of an entry, or None. The id is the one that capabilities gives."""
    kind, _, key = entry_id.partition(":")
    text = tool_page(key) if kind == "tool" else task_page(key) if kind == "task" else None
    if text is None and index.catalog_dir is not None:
        e = catalog.one(index.catalog_dir, indexer.stub_sha(), entry_id, index.api_version)
        text = catalog_page(e) if e else None
    if text is None:
        text = index_page(index, kind, key)
    return {"topic": entry_id, "markdown": text.strip() + "\n"} if text else None
