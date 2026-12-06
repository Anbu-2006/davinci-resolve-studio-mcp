"""Fusion text files (.comp, .setting): take the tools out of a macro and put them into a composition. Text only, nothing is run."""

from __future__ import annotations

import re

from .errors import need


def closing(text: str, start: int) -> int:
    """Index of the brace that closes the one at start. Braces inside texts do not count."""
    depth, i, quote = 0, start, ""
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "[" and text.startswith("[[", i):
            end = text.find("]]", i)
            need(end > 0, "BAD_ARGUMENTS", "This Fusion file is not complete.")
            i = end + 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    need(False, "BAD_ARGUMENTS", "This Fusion file is not complete.")
    return -1


def tools_block(text: str) -> tuple[int, int]:
    """Where the list of tools starts and ends (without its braces). Only the outermost list counts."""
    outer = text.find("{")
    need(outer >= 0, "BAD_ARGUMENTS", "This is not a Fusion file.")
    last = closing(text, outer)
    i = outer + 1
    while i < last:
        m = re.compile(r"\s*,?\s*([A-Za-z_]\w*|\[[^\]]*\])\s*=\s*").match(text, i)
        if not m:
            break
        j = m.end()
        if m[1] == "Tools":
            brace = text.index("{", j)
            return brace + 1, closing(text, brace)
        brace = text.find("{", j)
        comma = text.find(",", j)
        inside = brace >= 0 and (comma < 0 or brace < comma)
        i = closing(text, brace) + 1 if inside else (comma if comma >= 0 else last)
    need(False, "BAD_ARGUMENTS", "There are no tools in this Fusion file.")
    return -1, -1


def names(text: str) -> list[str]:
    """Names of the tools in the outermost list."""
    i, end = tools_block(text)
    out = []
    while i < end:
        m = re.compile(r"\s*,?\s*([A-Za-z_]\w*)\s*=\s*[A-Za-z_][\w.]*\s*(?=\{)").match(text, i)
        if not m:
            break
        out.append(m[1])
        i = closing(text, text.index("{", m.end() - 1)) + 1
    return out


def merge(comp: str, macro: str) -> tuple[str, list[str]]:
    """The composition with the macro's tools added, and their names."""
    new = names(macro)
    need(new, "BAD_ARGUMENTS", "There are no tools in this macro.")
    twice = sorted(set(new) & set(names(comp)))
    need(
        not twice,
        "BAD_ARGUMENTS",
        f"The composition already has tools named {', '.join(twice)}.",
        "Rename them first with edit_fusion op=rename_tool.",
    )
    a, b = tools_block(macro)
    inner = macro[a:b].strip().rstrip(",")
    start, end = tools_block(comp)
    old = comp[start:end].rstrip()
    if old and not old.endswith(","):
        old += ","
    return f"{comp[:start]}{old}\n\t\t{inner},\n\t{comp[end:]}", new
