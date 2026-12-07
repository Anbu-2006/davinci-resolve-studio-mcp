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


def test_the_audit_log_survives_a_damaged_line_and_parallel_writers(box: Any) -> None:
    import threading

    b = box()
    f = b.rt.safety.audit_path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('{"event": "ok"}\n{"event": "cut in the mid\n', encoding="utf-8")
    out = b.call("audit")
    assert out["ok"] and out["damaged_lines"] == 1 and out["records"][0]["event"] == "ok"
    f.write_text("", encoding="utf-8")
    writers = [threading.Thread(target=lambda n=n: [b.rt.safety.audit(event="w", n=n, pad="x" * 400) for _ in range(50)]) for n in range(8)]
    for t in writers:
        t.start()
    for t in writers:
        t.join()
    got = b.call("audit", limit=40)
    assert "damaged_lines" not in got and len(got["records"]) == 40  # 400 lines written at once, none mixed
