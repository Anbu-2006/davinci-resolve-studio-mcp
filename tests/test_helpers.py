"""W.8 staged helpers: an allow-list scan, approval of exact bytes, a hash check before every run, and no access outside JSON."""

from __future__ import annotations

from pathlib import Path

import pytest

from resolve_studio_mcp import helpers
from resolve_studio_mcp.errors import ResolveError

GOOD = """
import statistics

def run(data):
    cuts = sorted(data["cuts"])
    gaps = [b - a for a, b in zip(cuts, cuts[1:])]
    return {"mean_shot_s": statistics.mean(gaps), "shots": len(gaps)}
"""


@pytest.mark.parametrize(
    "bad",
    ["import os\ndef run(d): return {}", "import subprocess\ndef run(d): return {}", "def run(d): return open('x').read()",
     "def run(d): return eval('1')", "def run(d): return ().__class__.__bases__", "from pathlib import Path\ndef run(d): return {}",
     "import ctypes\ndef run(d): return {}", "import socket\ndef run(d): return {}", "def run(d): return getattr(d, 'x')",
     "x = 1", "def run(d): return __builtins__"],
)  # fmt: skip
def test_dangerous_helpers_are_refused(bad: str) -> None:
    assert helpers.scan(bad)


def test_propose_approve_run_and_an_edit_needs_a_new_approval(tmp_path: Path) -> None:
    h = helpers.Helpers(tmp_path)
    assert helpers.scan(GOOD) == []
    p = h.propose("shot_lengths", GOOD, "mean shot length from cut times")
    assert p["state"] == "pending" and h.list()["pending"] == ["shot_lengths"]
    with pytest.raises(ResolveError):
        helpers.run_approved(h.lock_file, "shot_lengths", {"cuts": [0, 1]})  # not approved yet
    h.approve("shot_lengths")
    out = helpers.run_approved(h.lock_file, "shot_lengths", {"cuts": [0.0, 2.0, 5.0, 6.0]})
    assert out == {"mean_shot_s": 2.0, "shots": 3}
    approved = Path(h.locked()["shot_lengths"]["path"])
    approved.write_text(GOOD + "\n# changed\n", encoding="utf-8")  # an edit after approval
    with pytest.raises(ResolveError) as e:
        helpers.run_approved(h.lock_file, "shot_lengths", {"cuts": [0, 1]})
    assert "changed after it was approved" in e.value.message
    with pytest.raises(ResolveError):
        h.propose("x", "import os\ndef run(d): return {}", "no")


def test_the_tool_proposes_waits_for_approval_and_runs(box) -> None:
    import time

    b = box()
    assert b.call("helpers", action="propose", name="shot_lengths", source=GOOD, purpose="mean shot length")["state"] == "pending"
    assert b.call("helpers", action="describe", name="shot_lengths")["problems"] == []
    b.rt.window = lambda title, text: ("yes", "ok")  # the person will click yes in the PC window
    assert b.code("helpers", action="approve", name="shot_lengths") == "WAITING_APPROVAL"  # never blocks: the window answers later
    for _ in range(50):
        if any(r["state"] == "approved" for r in b.call("approvals", action="list")["requests"]):
            break
        time.sleep(0.1)
    assert b.call("helpers", action="approve", name="shot_lengths")["state"] == "approved"
    assert b.call("helpers", action="status", name="shot_lengths")["state"] == "approved"
    out = b.call("helpers", action="run", name="shot_lengths", data={"cuts": [0, 2, 5, 6]})
    assert out["result"] == {"mean_shot_s": 2.0, "shots": 3}
    assert b.call("helpers", action="list")["approved"]["shot_lengths"]
    assert b.code("helpers", action="propose", name="bad_one", source="import os\ndef run(d): return {}") == "BAD_ARGUMENTS"
