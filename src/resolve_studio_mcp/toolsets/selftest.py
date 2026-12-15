"""self_test: the whole live test of this server in one call, so one chat can check every tool without a call per tool.

It runs scripts/integration_test.py (with live_pro and live_rest, every tool of the registry; what it does not try is listed as NOT RUN)
as a background program. That program is an MCP client: it starts a second copy of this server, with its own data folder (so it is the
writer of its own lock), and talks to it exactly as an AI app does. It works in the project that is open, which must be allowed
(RESOLVE_STUDIO_MCP_PROJECTS, e.g. 'MCP_TEST,RSMCP_*'), and makes only RSMCP_ timelines, bins and files there.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from ..engine import Ctx
from ..errors import need
from ..registry import tool
from .common import Confirm, Wait

ROOT = Path(__file__).resolve().parents[3]  # the source checkout: src/resolve_studio_mcp/toolsets -> repo
SCRIPT = ROOT / "scripts" / "integration_test.py"
KEEP = ("test", "tool", "result", "verify", "why")


def summary(out: Path, printed: str) -> dict[str, Any]:
    """The facts of a finished run: counts, every FAIL and ERROR in one line, what was not tried, and the report file."""
    facts_file = out / "results.json"
    if not facts_file.is_file():  # it stopped before the tests, e.g. the wrong project was open
        return {"ran": False, "said": printed.strip().splitlines()[-12:], "folder": str(out)}
    facts = json.loads(facts_file.read_text(encoding="utf-8"))
    bad = [{k: str(r.get(k, ""))[:160] for k in KEEP} for r in facts["results"] if r.get("result") in ("FAIL", "ERROR")]
    return {
        "ran": True,
        "resolve": facts.get("version"),
        "counts": facts.get("counts"),
        "failed": bad[:60],
        "more_failed": max(0, len(bad) - 60),
        "not_tried": facts.get("not_tried", []),
        "left_out_on_purpose": sorted(facts.get("left_out", {})),
        "switched_off_by_settings": facts.get("switched_off", []),
        "report": str(out / "LIVE_TEST_REPORT.md"),
        "results": str(facts_file),
        "next": "Read the report with files action=read_text, look at failures yourself, then test what needs judgment.",
    }


def wait_for(c: Ctx, job_id: str, wait_seconds: float) -> dict[str, Any]:
    job = c.rt.media.get(job_id)
    end = time.monotonic() + wait_seconds
    while not job.done():
        if time.monotonic() >= end:
            return {
                "finished": False,
                "job_id": job.id,
                "minutes": round((time.monotonic() - job.started) / 60, 1),
                "next": "Still running (a full run takes 15 to 40 minutes). Call self_test again with this job_id. Do not change the "
                "project meanwhile: the test is working in it.",
            }
        time.sleep(0.5)
    if job.error:
        raise job.error
    return {"finished": True, "job_id": job.id, **(job.answer or {})}


@tool("workbench", destructive=True, timeout=60)
def self_test(
    c: Ctx,
    write: Annotated[bool, Field(description="Also make changes (new RSMCP_ timelines, titles, grades, Fusion, audio) in the open project")] = True,
    render: Annotated[bool, Field(description="Also render short files (Resolve may ask the person to approve)")] = False,
    screen: Annotated[bool, Field(description="Also keys, menus and the mouse inside Resolve (needs RESOLVE_STUDIO_MCP_ENABLE_UI=1)")] = False,
    job_id: Annotated[str, Field(description="Ask about a run that is already going")] = "",
    wait_seconds: Wait = 20,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Run the whole live test of this server in the open project as one background job: every tool through a real MCP client, each
    change read back, then a report (counts, every failure, what was not tried). Use it to check the server after an update or before
    trusting it with work. It makes RSMCP_ timelines, bins and files in the open project, which must be on the allowed list."""
    if job_id:
        return wait_for(c, job_id, wait_seconds)
    need(
        SCRIPT.is_file(),
        "NOT_SUPPORTED_IN_THIS_VERSION",
        "The live test comes with the source checkout of this server, and it is not here.",
        "Install from the GitHub repository (git clone, then pip install -e .) to use self_test.",
    )
    project = c.project_name()
    need(project, "NO_PROJECT", "No project is open in Resolve.", "Open or create an allowed project, e.g. MCP_TEST or RSMCP_selftest.")
    c.rt.safety.check_project(project)
    need(not screen or c.rt.config.enable_ui, "BAD_ARGUMENTS", "screen=true needs RESOLVE_STUDIO_MCP_ENABLE_UI=1.", "Use screen=false.")
    out = c.rt.config.output_dir / "selftest" / time.strftime("%Y%m%d_%H%M%S")
    c.ask(
        "run the full live test in this project (it makes RSMCP_ timelines, bins and files, and deletes only what it made)",
        project=project,
        write=write,
        render=render,
        screen=screen,
        report_folder=str(out),
    )
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(SCRIPT), "--out", str(out), *(["--write"] if write else []), *(["--render"] if render else [])]
    cmd += ["--screen"] if screen else []
    env = {"RSMCP_LIVETEST_PROJECT": project, "RESOLVE_STUDIO_MCP_DATA_DIR": str(c.rt.config.data_subdir("selftest_server"))}
    job = c.rt.media.start("self-test", cmd, lambda printed: summary(out, printed), cwd=ROOT, env=env)
    return wait_for(c, job.id, wait_seconds)
