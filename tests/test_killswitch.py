"""W.6: workbench_status, stop_all (the kill switch, R20) and audit."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from resolve_studio_mcp import killswitch


def test_status_is_fast_and_small(box: Any) -> None:
    b = box()
    t0 = time.monotonic()
    brief = b.call("workbench_status")
    assert time.monotonic() - t0 < 10 and brief["kill_switch"] == "armed (not stopped)" and brief["next"]
    assert len(json.dumps(brief)) < 2500
    full = b.call("workbench_status", detail="full")
    assert {r["root"] for r in full["roots"]} >= {"work", "outputs", "scratch"} and full["packages"]


def test_stop_all_stops_everything_and_survives_a_restart(box: Any) -> None:
    b = box()
    q = b.rt.jobq
    q.start_worker = False
    job = q.submit("ffmpeg", [sys.executable, "-c", "pass"], {"cls": "cpu_heavy"})
    b.yes()
    b.call("begin_work_session", timelines=[b.tl()])
    plan = b.envelope("manage_timeline", action="create", name="RSMCP after stop", dry_run=True)
    token = plan.get("confirm_token") or plan["result"]["confirm_token"]
    out = b.call("stop_all", reason="test")
    assert out["read_only"] and out["jobs_cancelled"] >= 1 and out["sessions_ended"] >= 1 and out["tokens_voided"] >= 1
    assert q.get(job)["state"] == "cancelled"
    assert b.code("manage_timeline", action="create", name="RSMCP after stop", dry_run=False, confirm_token=token) == "READONLY"
    assert b.code("files_change", action="mkdir", path="work:after_stop") == "READONLY"
    assert b.call("files", action="roots")["roots"]  # reading still works
    from resolve_studio_mcp.engine import Runtime

    again = Runtime(b.config, b.rt.index, lambda: b.app)  # a restarted server with the same data folder
    assert again.config.readonly and killswitch.stopped(b.config.data_dir)["by"] == "the AI"
    assert any(r.get("event") == "stop_all" for r in b.call("audit")["records"])
    assert killswitch.resume(b.config.data_dir) and not killswitch.stopped(b.config.data_dir)
    again.conn.shutdown()


def test_five_path_refusals_trip_it(box: Any) -> None:
    b = box()
    for _ in range(5):
        assert b.code("files", action="list", path="work:../../") == "PATH_NOT_ALLOWED"
    assert killswitch.stopped(b.config.data_dir)["by"] == "the server itself" and b.config.readonly


def test_resolve_app_asks_the_person_first(box: Any) -> None:
    b = box()
    assert b.code("resolve_app", action="launch") == "WAITING_APPROVAL"  # its window comes to the front: class 4
    plan = b.envelope("resolve_app", action="restart")  # both actions are tried: launch and restart
    assert plan.get("confirm_token") or (plan.get("result") or {}).get("confirm_token")
