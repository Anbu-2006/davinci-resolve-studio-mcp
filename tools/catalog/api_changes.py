"""docs/API_CHANGES_21x.md: every method the local Developer/Scripting/CHANGELOG.md names for 21.1 to 21.2, where it is in the .pyi, and
whether this server calls it. Reads the files on this computer; writes only names and line numbers (no Blackmagic text).

    python tools/catalog/api_changes.py docs/API_CHANGES_21x.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DEV = Path(r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
ROOT = Path(__file__).resolve().parents[2]
VERSIONS = ("21.2", "21.1.2", "21.1.1", "21.1")


def sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        m = re.match(r"## (\d+\.\d+(?:\.\d+)?)", line)
        if m:
            current = m.group(1)
            continue
        if current in VERSIONS and line.startswith("- "):
            out.setdefault(current, []).append(line[2:])
    return out


def names(line: str) -> list[str]:
    """Method names in one changelog line: 'Get/Set LeftOffset' gives GetLeftOffset and SetLeftOffset; 'Class.Method' gives Method."""
    head = line.split(" - ", 1)[-1] if " - " in line else line
    found: list[str] = []
    for a, b in re.findall(r"\b(Get|Set|Load|Delete|Import|Export)/(\w+)\b", line):  # Get/SetX, Load/Delete/... list
        found.append(a + (b if b[0].isupper() else ""))
    for m in re.finditer(r"\bGet/Set ?(\w+)", line):
        found += ["Get" + m.group(1), "Set" + m.group(1)]
    m = re.search(r"Get/Set ([\w ,]+?)(?: -|\.?$)", line)  # 'Get/Set Fades, Speed, OutputBlanking and GetType.'
    if m:
        for word in re.split(r", | and ", m.group(1)):
            word = word.strip()
            found += [word] if word.startswith("Get") else ["Get" + word, "Set" + word]
    m = re.search(r"((?:[A-Z][\w ]*/)+[A-Z][\w ]*?) for (\w+)", line)  # 'Load/Delete/Import/Get List for KeyboardPreset'
    if m:
        for verb in m.group(1).split("/"):
            verb = verb.strip()
            found.append(f"Get{m.group(2)}List" if verb == "Get List" else verb.replace(" ", "") + m.group(2))
    for m in re.finditer(r"\b(?:[A-Z]\w+\.)?([A-Z][a-z]+[A-Z]\w*)\b", head):
        found.append(m.group(1))
    return list(dict.fromkeys(n for n in found if len(n) > 3))


def pyi_index(pyi: str) -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    cls = ""
    for i, line in enumerate(pyi.splitlines(), 1):
        m = re.match(r"class (\w+)", line)
        if m:
            cls = m.group(1)
        m = re.match(r"\s+def (\w+)\(", line)
        if m:
            out.setdefault(m.group(1), []).append((cls, i))
    return out


def used_by_server() -> dict[str, tuple[str, ...]]:
    """Class.Method -> the tools that call it (the same count as docs/API_COVERAGE.md)."""
    sys.path.insert(0, str(ROOT / "src"))
    from resolve_studio_mcp import coverage

    out = dict(coverage.tools_by_method())
    for m in coverage.engine_methods():
        out.setdefault(m, ("(every tool)",))
    return out


def main(target: str) -> int:
    log = (DEV / "CHANGELOG.md").read_text(encoding="utf-8")
    index = pyi_index((DEV / "DaVinciResolveScript.pyi").read_text(encoding="utf-8"))
    src = used_by_server()
    rows, missing = [], []
    for version, lines in sections(log).items():
        for k, line in enumerate(lines, 1):
            for name in names(line):
                if name not in index:
                    continue  # a word, not a method (or a settings key)
                for cls, at in index[name]:
                    tools = src.get(f"{cls}.{name}", ())
                    rows.append((version, k, cls, name, at, ", ".join(tools[:3]) + (f" and {len(tools) - 3} more" if len(tools) > 3 else "")))
            if not any(n in index for n in names(line)):
                missing.append((version, k))
    out = [
        "# Scripting API changes in Resolve 21.1 to 21.2",
        "",
        "<!-- made by tools/catalog/api_changes.py from the CHANGELOG.md and DaVinciResolveScript.pyi on this computer -->",
        "",
        "Every method that Blackmagic's local `Developer/Scripting/CHANGELOG.md` names for 21.1, 21.1.1, 21.1.2 and 21.2, the class and line",
        "where it is in `DaVinciResolveScript.pyi`, and which tools of this server call it (the same count as docs/API_COVERAGE.md). 21.2.1 is not installed.",
        "'changelog line' counts the bullet lines of that version's 'Added' list.",
        "",
        "| Version | Changelog line | Class | Method | .pyi line | Tools of this server that call it |",
        "|---|---|---|---|---|---|",
    ]
    for version, k, cls, name, at, used in rows:
        out.append(f"| {version} | {k} | {cls} | {name} | {at} | {used or '**no**'} |")
    total, used_n = len(rows), sum(bool(r[5]) for r in rows)
    out += ["", f"{total} methods; {used_n} used by this server, {total - used_n} not yet.", ""]
    if missing:
        out.append(
            "Changelog lines with no method name found in the .pyi (settings keys, notes or fixes): "
            + ", ".join(f"{v} line {k}" for v, k in missing)
            + "."
        )
        out += [
            "These are notes (Python 2 dropped, the Fusion reference files, overloaded signatures), whole classes described in words (Photo Album,",
            "Photo Album Item: their methods are in docs/API_COVERAGE.md), option keys (exportFrameOptions, AutoCaptionSettings, applyType,",
            "transition properties through Get/SetProperty), fixes, and short cuts on `resolve` (GetCurrentProject and others).",
        ]
    out += ["", "Every method of the .pyi, not only the new ones: docs/API_COVERAGE.md."]
    Path(target).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"{total} methods, {used_n} used")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "docs/API_CHANGES_21x.md"))
