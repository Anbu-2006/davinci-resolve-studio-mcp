"""docs/EVAL_REPORT.md, from the saved scores and the report of the jobs: python -m tests.evals.report"""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
GOAL = {"top1": 0.70, "top5": 0.90, "mrr": 0.80}


def text() -> str:
    last = json.loads((HERE / "history.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    jobs = (ROOT / "docs/EVAL_TASKS.md").read_text(encoding="utf-8")
    done = re.search(r"done as asked: (\d+) of (\d+)", jobs)
    other = re.search(r"changed something else .*: (\d+)", jobs)
    lines = ["# How well it works", "", "Made by `python -m tests.evals.report`.", "", "## Search", "", "Does the search find the right tool for a question?", ""]
    lines += ["| Search | Questions | How many | Right first | In the first five | MRR | Goals met |", "|---|---|---|---|---|---|---|"]
    for name, parts in last.items():
        if isinstance(parts, dict):
            for part, s in parts.items():
                met = "practice" if part == "tune" else "yes" if all(s[k] >= v for k, v in GOAL.items()) else "NO"
                lines.append(f"| {name} | {part} | {s['n']} | {s['top1']:.3f} | {s['top5']:.3f} | {s['mrr']:.3f} | {met} |")
    lines += [
        "",
        "Goals: right first 0.70, in the first five 0.90, MRR 0.80. MRR says how high the right answer is: 1 = always first.",
        "",
        "What to know about these numbers:",
        "- Without the small search model, the held-out questions miss a goal. The setup offers the model.",
        "- `held_out` has 90 older questions that do very well. The newer ones do worse.",
        "- Two earlier fresh sets were scored once and failed: first 0.484 / 0.794 / 0.623 (126 questions, with Resolve's files), then 0.449 / 0.679 / 0.543",
        "  (156 questions in unusual words). After that the search got examples and a better model, and both sets became practice.",
        "- `fresh` is the third set. It uses everyday words, so it is easier than the second one.",
        "- 26 search phrases that copied held-out questions were found and removed. A test keeps them out.",
        "- One author wrote all questions. Real users may get worse results.",
        "",
        "## Editing jobs",
        "",
        f"{done[1]} of {done[2]} jobs were done as asked; {other[1]} changed something else. See [EVAL_TASKS](EVAL_TASKS.md)." if done and other else "Not run.",
        "",
        "The first run did 23 of 30. Six of the seven were mistakes of the script. One was a real fault: transitions were asked for in the wrong category.",
        "No AI took part. The jobs use simple test pictures, so they do not show taste.",
        "",
        "## A model choosing tools",
        "",
        "NOT RUN. It needs an API key and costs money. How to run it: `tests/evals/tool_selection.py`.",
        "",
        "## Safety",
        "",
        "Checked by tests on every change: hidden orders in names, changes without a token, wrong timelines, forbidden folders, keys while another",
        "window is in front, open dialogs, the step limit of the mouse, and the user's keyboard preset after 100 random failures.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "docs/EVAL_REPORT.md").write_text(text(), encoding="utf-8", newline="\n")
    print(text())
