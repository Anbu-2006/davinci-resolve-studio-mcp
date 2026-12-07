"""The table in README.md, made only from docs/COVERAGE.md and docs/LIVE_TEST_REPORT.md.

python tools/catalog/readme.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BEGIN, END = "<!-- made by tools/catalog/readme.py -->", "<!-- end -->"
NAMES = {
    "effect": "Effects",
    "transition": "Transitions",
    "title": "Titles",
    "generator": "Generators",
    "fusion_tool": "Fusion tools",
    "render_codec": "Render codecs",
    "keyboard_command": "Keyboard commands (can be given a key)",
    "api_method": "API methods (only calls that change something are logged; Resolve took them)",
}


# Name, first words of the live checks, and the route in the catalog that it stands for.
WAYS = [
    ("Scripts of Resolve", ("way: scripts - ",), "api"),
    ("Built from several scripts", ("way: scripts built from parts",), ""),
    ("Fusion", ("way: Fusion",), "fusion"),
    ("Files (grades, LUTs, macros)", ("way: file",), "file"),
    ("Keys", ("way: key", "way: scripts cannot"), "keyboard"),
    ("Menus", ("way: menu",), "uia"),
    ("Mouse and screen", ("way: screen",), ""),
    ("Signed job inside Resolve", ("way: signed job",), ""),
    ("Programs outside Resolve", ("way: outside", "transparent lower third"), ""),
    ("Blackmagic's own AI server (not passed on)", (), "native_mcp"),
    ("No way: do it by hand", (), "none"),
]


def ways(coverage: str, report: str) -> list[str]:
    """Each way of working: how many entries of the catalog use it first, and how its live checks went."""
    first = dict(re.findall(r"^\| (\w+) \| (\d+) \|$", coverage, re.M))
    checks = re.findall(r"^\| ([^|]+) \| \w+ \| (PASS|FAIL|ERROR|N/A) \|", report, re.M)
    lines = ["", "| Way to do it | Best way for | Live checks passed | Failed |", "|---|---|---|---|"]
    for name, start, via in WAYS:
        own = [result for label, result in checks if label.startswith(start)] if start else []
        done = (str(own.count("PASS")), str(len(own) - own.count("PASS"))) if start else ("", "")
        lines.append(f"| {name} | {first.get(via, '0') if via else ''} | {done[0]} | {done[1]} |")
    return [
        *lines,
        "",
        '"Best way for" counts entries of the catalog. Most of the Fusion ones are single settings of Fusion tools. A way does not mean that each entry was tried.',
    ]


def table(coverage: str, report: str) -> str:
    rows = {
        m[0]: [int(x) for x in m[1:]]
        for m in re.findall(r"^\| (\w+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", coverage, re.M)
    }
    build = re.search(r"Resolve ([\d.]+)", coverage)
    date = re.search(r"^- Date: (\S+)", report, re.M)
    tools = re.search(r"^- Tools tried: (\d+) of (\d+)", report, re.M)
    count = re.search(r"PASS (\d+), FAIL (\d+), ERROR (\d+)", report)
    lines = [
        BEGIN,
        f"Tried on a real DaVinci Resolve Studio {build[1] if build else '?'}, {date[1] if date else '?'}.",
        "",
        "| What | In all | Worked | Failed | Not tried |",
        "|---|---|---|---|---|",
    ]
    if tools and count:
        lines.append(f"| This server's tools | {tools[2]} | {tools[1]} tried | | {int(tools[2]) - int(tools[1])} |")
        lines.append(
            f"| Checks of these tools | {int(count[1]) + int(count[2]) + int(count[3])} | {count[1]} | {int(count[2]) + int(count[3])} | 0 |"
        )
    for kind, name in NAMES.items():
        if kind in rows:
            total, _, _, verified, called, failed, skipped, untested = rows[kind]
            lines.append(f"| {name} | {total} | {verified + called} | {failed} | {skipped + untested} |")
    lines += ways(coverage, report)
    return "\n".join([*lines, "", "Details: [COVERAGE](docs/COVERAGE.md), [LIVE_TEST_REPORT](docs/LIVE_TEST_REPORT.md).", END])


def put(readme: str, block: str) -> str:
    i, j = readme.index(BEGIN), readme.index(END) + len(END)
    return readme[:i] + block + readme[j:]


if __name__ == "__main__":
    path = ROOT / "README.md"
    block = table((ROOT / "docs/COVERAGE.md").read_text(encoding="utf-8"), (ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8"))
    path.write_text(put(path.read_text(encoding="utf-8"), block), encoding="utf-8", newline="\n")
    print(block)
