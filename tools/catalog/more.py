"""C7, C8, C11: template names, keyboard commands, and the tools of Blackmagic's own server. Reads only."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from base import entry

LINE = re.compile(r"^(?P<off>#?)\s*(?P<id>[A-Za-z][\w.]*)\s*:=\s*(?P<keys>.*?)\s*$")
PAGE_OF = {
    "media": "media",
    "cut": "cut",
    "edit": "edit",
    "timeline": "edit",
    "trim": "edit",
    "clip": "edit",
    "mark": "edit",
    "fusion": "fusion",
    "color": "color",
    "nodes": "color",
    "fairlight": "fairlight",
    "deliver": "deliver",
    "photo": "photo",
}
TEMPLATE_KIND = {"Titles": "title", "Transitions": "transition", "Generators": "generator", "Effects": "effect"}
INSERT = {
    "title": "insert_element kind=fusion_title name={}",
    "generator": "insert_element kind=fusion_generator name={}",
    "transition": "clip_effects action=add_transition effect={}",
    "effect": "clip_effects action=add category=fusion effect={}",
}


# ------------------------------------------------------------------------------------ keyboard
def combos(keys: str) -> list[str]:
    """'Numpad+Enter | Return' -> two choices. A literal + or , stays part of its key: 'Ctrl++', 'Ctrl+,'."""
    return [k.strip() for k in keys.split(" | ") if k.strip()]


def parse_keys(text: str) -> Iterator[dict[str, Any]]:
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            yield {"id": m["id"], "keys": combos(m["keys"]), "switched_off": bool(m["off"])}


def words_of(command: str) -> str:
    """'editMulticamCutToAngle1' -> 'edit multicam cut to angle 1'. A guess from the name, not Resolve's own label."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])", " ", command.replace(".", " ").replace("_", " "))
    return " ".join(text.lower().split())


def page_of(command: str) -> list[str]:
    start = words_of(command).split()[0]
    return [PAGE_OF[start]] if start in PAGE_OF else []


def keyboard(text: str, version: str) -> list[dict[str, Any]]:
    out = []
    for k in parse_keys(text):
        off = k["switched_off"]
        route = {
            "tier": 8,
            "via": "keyboard",
            "executor": "keyboard_command",
            "call_template": f"keyboard_command action=press shortcut={k['keys'][0]}" if k["keys"] else "needs a key first: RSMCP keyboard preset",
            "preconditions": ["RESOLVE_STUDIO_MCP_ENABLE_UI=1", "Resolve is in front", "no dialog is open"],
            "risk": "destructive" if re.search(r"delete|remove|quit|reset|clear", k["id"], re.I) else "additive",
            "verifier": "read the state with the API, or look at a frame",
        }
        reason = "The command is switched off in Resolve's own list." if off else ""
        if k["id"] == "resolveQuit":
            off, reason = True, "The AI must not close Resolve."
        out.append(
            entry(
                "keyboard_command",
                k["id"],
                label=words_of(k["id"]),
                page=page_of(k["id"]),
                params=[{"name": "keys", "default": " | ".join(k["keys"])}],
                routes=[] if off else [route],
                no_route_reason=reason,
                workaround="Search for the same task with capabilities." if off else "",
                pitfalls=[] if k["keys"] else ["It has no key in the factory preset."],
                status={"documented": False, "discovered_live": True, "live_result": "untested", "tested_build": version, "label": "made from the id"},
                provenance={"source": "ExportKeyboardPreset of the factory preset"},
            )
        )
    return out


# ------------------------------------------------------------------------------------ templates
def template_names(bundle: Path) -> list[str]:
    """Names only: nothing is unpacked."""
    with zipfile.ZipFile(bundle) as z:
        return sorted(n for n in z.namelist() if n.endswith(".setting"))


def templates(names: list[str], version: str) -> list[dict[str, Any]]:
    out = []
    for path in names:
        parts = path.split("/")
        name = parts[-1][: -len(".setting")]
        where = {"source": "Templates.drfx (names only)", "folder": "/".join(parts[:-1])}
        status = {"documented": False, "discovered_live": True, "live_result": "untested", "tested_build": version}
        kind = TEMPLATE_KIND.get(parts[1]) if parts[0] == "Edit" and len(parts) > 2 else None
        if kind:
            call, executor, page, via = INSERT[kind].format(name), INSERT[kind].split()[0], ["edit"], "api"
        else:
            kind, page, via = "generator", ["fusion"], "file"
            call, executor = f"fusion_comps action=import path=<{name}.setting>", "fusion_comps"
        route = {"tier": 1 if via == "api" else 5, "via": via, "executor": executor, "call_template": call, "risk": "additive", "verifier": "look at a frame"}
        out.append(entry(kind, f"template/{'/'.join(parts[:-1])}/{name}", label=name, page=page, routes=[route], status=status, provenance=where))
    return out


# ------------------------------------------------------------------------------------ Blackmagic's own server
def native(words: dict[str, str], version: str) -> list[dict[str, Any]]:
    out = []
    for name, what in words.items():
        unsafe = name == "run_script_unsafe"
        route = {
            "tier": 9,
            "via": "native_mcp",
            "executor": "Blackmagic's own MCP server",
            "call_template": name,
            "preconditions": ["the user set it up with File > Setup AI Assistants"],
            "risk": "additive",
            "verifier": "read the result",
        }
        out.append(
            entry(
                "native_mcp_tool",
                name,
                what=what,
                routes=[] if unsafe else [route],
                no_route_reason="Runs any program with full rights, so this server never uses it." if unsafe else "",
                workaround="Use the tools of this server." if unsafe else "",
                status={"documented": True, "discovered_live": True, "live_result": "untested", "tested_build": version},
                provenance={"source": "tools/list of the native server"},
            )
        )
    return out
