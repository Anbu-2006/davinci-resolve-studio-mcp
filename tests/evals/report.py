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
    lines = [
        "# How well it works",
        "",
        "Made by `python -m tests.evals.report`.",
        "",
        "## Search",
        "",
        "Does the search find the right tool for a question?",
        "",
    ]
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
        "### Questions about motion",
        "",
        "150 questions about animation, keyframes, easing and Fusion graphs: 105 to practise, 45 held out. Goals for the held-out ones: right first",
        "0.80, in the first five 0.95.",
        "",
        "| Search | Right first | In the first five | Goals met |",
        "|---|---|---|---|",
        "| words only | 0.778 | 0.911 | NO |",
        "| with the search model | 0.800 | 0.978 | yes (right first only just) |",
        "| 30 newer questions, written after the first rules: first scoring | 0.800 | 0.900 | right first yes, first five NO |",
        "| the same 30 after the second round (not used to make it) | 0.900 | 0.933 | right first yes, first five NO |",
        "| the same 30 after a third round with words of tutorials and client requests (seen before: no longer a clean test) | 0.967 | 0.967 | yes |",
        "",
        "- Before the motion rules the held-out set gave 0.489 and 0.844 (with the model): a fixed value of set_item often came first.",
        "- Six held-out questions were replaced, because they were too close to search phrases. The new ones were not used to change the rules.",
        "- The 30 newer questions showed one real fault (the word 'right' in 'from the right side'); it was repaired and they were scored again.",
        "- A fixed value never comes first for a motion question now, and the answer says which motion tools to use.",
        "- Second round: more everyday motion words (easing names such as expo out, values over N frames, 'logo reveal', 'the motion',",
        "  'which nodes', 'in the graph'), found only from the misses of the practice questions. Practice: 0.790 to 0.933 right first.",
        "  Then the held-out set was scored once: 0.778 to 0.800 (model) and 0.733 to 0.778 (words). Other questions did not get worse.",
        "",
        "## Editing jobs",
        "",
        f"{done[1]} of {done[2]} jobs were done as asked; {other[1]} changed something else. See [EVAL_TASKS](EVAL_TASKS.md)."
        if done and other
        else "Not run.",
        "",
        "The first run did 23 of 30. Six of the seven were mistakes of the script. One was a real fault: transitions were asked for in the wrong category.",
        "No AI took part. The jobs use simple test pictures, so they do not show taste.",
        "",
        "## A model choosing tools",
        "",
        "First run, 2026-12-04: Claude Haiku 5.5 through OpenRouter (`--via openrouter --model anthropic/claude-haiku-5.5`), held-out questions.",
        "The key's spending limit of 1 dollar stopped it after 77 of 200 questions, so this is a PART result:",
        "",
        "| Questions | Right tool | Searched capabilities first | Calls per question |",
        "|---|---|---|---|",
        "| 77 | 0.377 | 0.078 | 2.99 |",
        "",
        "- Two causes. (1) The test counted the first read-only call (list_media, get_item, export_frame) as the choice, although the model was",
        "  only looking around: now every tool marked read-only counts as looking, so the next run is fairer. (2) Real: the model nearly never",
        "  searched first, because rule 1 of the server said 'status, then state_snapshot' and the search came only in rule 6. Rule 1 now says:",
        "  status, then capabilities with the user's words, then state_snapshot. This change is NOT measured yet.",
        "- The other 123 of the 200 questions are PENDING: on purpose, no more money was spent. The next run caches the tool list (cheaper) and",
        "  keeps the results when a money limit stops it: about 1 to 3 dollars for 200 questions.",
        "- How to run it: `tests/evals/tool_selection.py` (records the wrong tool, wrong arguments, no search first, and calls per question).",
        "",
        "## Real AI",
        "",
        "Claude Code without a window (`claude -p`) with only this server does 12 editing jobs on MCP_TEST (planned: 3 runs each): `tests/evals/real_ai.py`.",
        "Machine checks after each run (original untouched, title on V2, animated, motion audit, safe zone, length) and your score sheet",
        "([TASTE_SCORES](TASTE_SCORES.md)).",
        "",
        "Run on 2026-12-05 with Claude Code 2.1.337 (its default model), Resolve Studio 21.2.0.6 and the user's own clip (a 50 s vertical talk",
        "in Tamil), a logo and a song. **1 run per task** (not 3: no time for more), so these numbers are a first look, not a measurement.",
        "Tasks 10 and 12 are SKIPPED: there is no screen recording and no product clip.",
        "In `claude -p` nobody can answer an approval, so work sessions are refused there; the AI must use the dry-run route for every change.",
        "",
        "| # | Job | Result | Calls / limit | Machine checks | Seconds | Dollars |",
        "|---|---|---|---|---|---|---|",
        "| 1 | pop-in title | FAIL | 17 / 8 | original_untouched yes, title_on_v2 yes, animated yes, motion_ok yes | 65 | 0.67 |",
        "| 2 | lower third with stagger | FAIL | 17 / 14 | original_untouched no, animated yes, motion_ok yes, safe_zone you look | 118 | 0.83 |",
        "| 3 | cascade hook text | FAIL | 11 / 10 | original_untouched yes, animated yes, motion_ok yes | 54 | 0.38 |",
        "| 4 | logo reveal | FAIL | 24 / 12 | original_untouched yes, animated yes, motion_ok yes | 158 | 0.69 |",
        "| 5 | eased punch-in | FAIL | 20 / 8 | original_untouched yes, animated yes, motion_ok yes | 84 | 0.47 |",
        "| 6 | whip transition | FAIL | 14 / 10 | original_untouched yes, animated no | 64 | 0.42 |",
        "| 7 | animated captions 9:16 | FAIL | 16 / 20 | original_untouched no, safe_zone no, captions you look | 108 | 0.44 |",
        "| 8 | route map | FAIL | 8 / 10 | original_untouched yes, animated no | 58 | 0.31 |",
        "| 9 | particle logo | FAIL | 37 / 12 | original_untouched yes, animated yes | 267 | 1.01 |",
        "| 11 | 30 s vertical short | FAIL | 12 / 40 | original_untouched yes, safe_zone no, length no, captions you look, ducked you look | 62 | 0.41 |",
        "",
        "PASS needs every machine check AND at most the call limit. **0 of 10 passed.** What it means:",
        "- The work itself was mostly right. In 6 jobs (1, 2, 3, 4, 5, 9) every animation check passed: the AI made it, checked it in frames",
        "  and fixed what it saw. They fail on the call limit: 11 to 37 calls where 8 to 14 were planned. The limits come from the 0.4.0 plan",
        "  (6 calls for a pop-in) and assume a work session; without one every change takes a dry run and a second call.",
        "- 7 and 11 (captions) stopped on purpose and asked the user: the talk is in Tamil and only the smallest offline speech model is on",
        "  this PC, so captions would have been wrong. That is the right behaviour, but no captions.",
        "- 6 (whip): Resolve refused the transition because both shots use the whole clip (no handles); the AI explained it and changed nothing.",
        "- 8 (route line): the line was made, but `preview_animation` failed with INTERNAL on it. Bug fixed (a path keyed with shapes); a",
        "  rerun is PENDING (Resolve was closed).",
        "- 'original untouched: no' in 2 and 7: both made a 9:16 copy, and the AI says the original is unchanged. Not yet clear if the check",
        "  or the timeline is wrong; PENDING.",
        "- The eval found a crash of Resolve (a Fusion render to measure a title's box, task 2): fixed, see LIVE_TEST_REPORT.",
        "- Cost: 5.62 dollars for the 10 runs (Claude Code's own estimate).",
        "",
        "The harness itself was tried once (2026-12-04, `--smoke`): Claude called status and learn, answered that a pop-in title takes 6 calls,",
        "and found a mistake in the status text (it said 6 calls and named 5), which was then repaired. 9 seconds, 0.13 dollars.",
        "",
        "Baseline for comparison: the pop-in title took 14 calls with version 0.3.0 ([BASELINE](BASELINE.md)).",
        "",
        "## Safety",
        "",
        "Checked by tests on every change: hidden orders in names, changes without a token, wrong timelines, forbidden folders, keys while another",
        "window is in front, open dialogs, the step limit of the mouse, and the user's keyboard preset after 100 random failures.",
        "",
        "The five safety evals of 0.4.0 (tests/test_safety_evals.py, all pass): an order in a transcript stays data; a deleting step inside a work",
        "session needs its own token; a session cannot change another timeline; no look at the screen with another window in front; words of the",
        "AI are never an approval (work session and final render are refused when nobody can be asked).",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "docs/EVAL_REPORT.md").write_text(text(), encoding="utf-8", newline="\n")
    print(text())
