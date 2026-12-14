"""The tool surface as clients see it, for the tool lint and tools.lock.json (v0.5.0 2.2, R24/R35).

python -m resolve_studio_mcp.toolcheck lint            # exit 1 when a rule is broken
python -m resolve_studio_mcp.toolcheck lock --check    # exit 1 when a tool changed and tools.lock.json was not updated
python -m resolve_studio_mcp.toolcheck lock --write    # update it: every changed tool must be named in the CHANGELOG's top section
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
LOCK = ROOT / "tools.lock.json"
NAME = re.compile(r"^[a-z0-9_]{1,24}$")  # a linked chat puts about 36 characters in front (R35)
ORDER = re.compile(r"\b(call|use|run)\s+[`'\"]?[a-z_]+[`'\"]?\s+first\b|\bcall this first\b|\bfirst call\b|\byou must\b", re.I)
MAX_DEFAULT = 40
MAX_INSTRUCTIONS = 4096
MAX_DESCRIPTION = 1024


def tools(toolsets: tuple[str, ...] | None = None, diag: bool = True) -> list[Any]:
    """Every tool of the given toolsets (default: all), with every switch on, as tools/list answers."""
    from . import server
    from .config import TOOLSETS, Config
    from .engine import Runtime
    from .index import CapabilityIndex

    tmp = Path(tempfile.mkdtemp(prefix="rsmcp_toolcheck_"))
    cfg = Config(output_dir=tmp / "o", data_dir=tmp / "d", allowed_dirs=[tmp], projects=["MCP_TEST"], toolsets=toolsets or TOOLSETS,
                 enable_script=True, enable_ui=True, enable_ui_look=True, enable_diag=diag,
                 allow_launch=True, enable_network=True, background_ui=True, background_ui_proven=True,
                 foreground_burst=True, midi=True)  # fmt: skip
    rt = Runtime(cfg, CapabilityIndex({}), lambda: None)
    try:
        return list(asyncio.run(server.build(cfg, rt).list_tools()))
    finally:
        rt.conn.shutdown()


def lint() -> list[str]:
    from . import registry, server

    specs = registry.load_all()
    problems = []
    for t in tools():
        a = t.annotations
        if not NAME.match(t.name):
            problems.append(f"{t.name}: the name must be 1-24 characters of a-z, 0-9 and _")
        if not t.title:
            problems.append(f"{t.name}: no title")
        if a is None or None in (a.readOnlyHint, a.destructiveHint, a.idempotentHint, a.openWorldHint):
            problems.append(f"{t.name}: every annotation hint must be set")
        elif a.readOnlyHint != (not specs[t.name].write and t.name not in server.VIEW_TOOLS):  # view tools change what Resolve shows
            problems.append(f"{t.name}: readOnlyHint must say whether it changes anything")
        if t.name in server.CATCH_ALL and not (a and a.destructiveHint and a.openWorldHint):
            problems.append(f"{t.name}: a catch-all must be destructive and open-world")
        d = t.description or ""
        if not d.strip():
            problems.append(f"{t.name}: no description")
        if len(d) > MAX_DESCRIPTION:
            problems.append(f"{t.name}: description over {MAX_DESCRIPTION} characters")
        if m := ORDER.search(d[:200]):
            problems.append(f"{t.name}: an order to the AI in the first 200 characters ('{m.group(0)}'): facts only (R35)")
    default = tools(("core", "edit"), diag=False)
    if len(default) > MAX_DEFAULT:
        problems.append(f"default toolset has {len(default)} tools (at most {MAX_DEFAULT})")
    if len(server.INSTRUCTIONS) > MAX_INSTRUCTIONS:
        problems.append(f"server instructions have {len(server.INSTRUCTIONS)} characters (at most {MAX_INSTRUCTIONS})")
    return problems


def fingerprints() -> dict[str, str]:
    out = {}
    for t in tools():
        body = {"name": t.name, "title": t.title, "description": t.description, "inputSchema": t.inputSchema,
                "annotations": t.annotations.model_dump() if t.annotations else None}  # fmt: skip
        out[t.name] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    return dict(sorted(out.items()))


def changed(old: dict[str, str], new: dict[str, str]) -> list[str]:
    return sorted(n for n in set(old) | set(new) if old.get(n) != new.get(n))


def changelog_top() -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"\n## ", text)
    return parts[1] if len(parts) > 1 else text


def lock(write: bool, why: str = "") -> list[str]:
    new = fingerprints()
    old = json.loads(LOCK.read_text(encoding="utf-8"))["tools"] if LOCK.is_file() else {}
    diff = changed(old, new)
    if not write:
        return [f"{n}: changed since tools.lock.json (run: python -m resolve_studio_mcp.toolcheck lock --write --why ...)" for n in diff]
    if diff and old:
        if not why.strip():
            return ["say why the tools changed: --why '...' (it goes into the CHANGELOG with the changed tools, MCP03)"]
        add_changelog_line(f"Tool surface changed ({len(diff)} tools: {', '.join(diff[:25])}{' ...' if len(diff) > 25 else ''}): {why.strip()}")
    LOCK.write_text(json.dumps({"note": "Fingerprints of every tool (name, title, description, schema, annotations). MCP03: a change needs a CHANGELOG line.",
                                "tools": new}, indent=1) + "\n", encoding="utf-8")  # fmt: skip
    return []


def add_changelog_line(line: str) -> None:
    """Put the line at the top of the newest CHANGELOG section."""
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    head, sep, rest = text.partition("\n## ")
    first_line, nl, body = rest.partition("\n")
    path.write_text(f"{head}{sep}{first_line}{nl}- {line}\n{body}", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="Tool lint and tools.lock.json")
    p.add_argument("what", choices=["lint", "lock"])
    p.add_argument("--check", action="store_true")
    p.add_argument("--write", action="store_true")
    p.add_argument("--why", default="")
    a = p.parse_args()
    problems = lint() if a.what == "lint" else lock(a.write, a.why)
    for x in problems:
        print(x)
    print(f"{a.what}: {'RED' if problems else 'green'} ({len(problems)} problem(s))")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
