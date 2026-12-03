"""docs/LIVE_TEST_REPORT.md -> data/live_tools.json: what the last live test found, per tool. Run it after a live test."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def read(report: str) -> dict[str, Any]:
    tools: dict[str, list[str]] = {}
    for row in re.findall(r"^\| [^|]+ \| (\w+) \| (PASS|FAIL|ERROR|N/A) \|", report, re.M):
        tools.setdefault(row[0], []).append(row[1])
    found = {}
    for name, results in sorted(tools.items()):
        good, bad = results.count("PASS"), len(results) - results.count("PASS") - results.count("N/A")
        found[name] = f"{good} of {good + bad} live checks passed"
    build = re.search(r"^- Resolve: .*?([\d.]+)$", report, re.M)
    date = re.search(r"^- Date: (\S+)", report, re.M)
    return {"build": build[1] if build else "", "date": date[1] if date else "", "tools": found}


if __name__ == "__main__":
    data = read((ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8"))
    (ROOT / "src/resolve_studio_mcp/data/live_tools.json").write_text(json.dumps(data, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(len(data["tools"]), "tools,", data["build"], data["date"])
