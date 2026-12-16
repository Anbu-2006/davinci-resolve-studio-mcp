"""W.1 tools: files (read-only) and files_change (no delete, no overwrite, footage read-only) in named roots."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture()
def wb(box: Any, tmp_path: Path) -> Any:
    footage = tmp_path / "footage"
    footage.mkdir()
    (footage / "RSMCP_A001.mov").write_bytes(b"clip" * 100)
    b = box(footage_roots=[footage], work_root=tmp_path / "work")
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    (work / "notes.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello\n", encoding="utf-8")
    (work / "sub").mkdir()
    (work / "sub" / "RSMCP_kitchen.mov").write_bytes(b"x")
    b.footage = footage
    return b


def test_files_reads_the_roots(wb: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    roots = {r["root"]: r["mode"] for r in wb.call("files", action="roots")["roots"]}
    assert roots["footage"] == "read-only" and roots["work"] == "read/write" and {"outputs", "scratch"} <= set(roots)
    names = [i["name"] for i in wb.call("files", action="list", path="work:")["items"]]
    assert names[0] == "sub" and "notes.srt" in names
    assert [i["name"] for i in wb.call("files", action="search", path="work:", pattern="*kitchen*")["items"]] == ["sub/RSMCP_kitchen.mov"]
    assert wb.call("files", action="info", path="footage:RSMCP_A001.mov")["bytes"] == 400
    assert "sub/RSMCP_kitchen.mov" in [i["name"] for i in wb.call("files", action="tree", path="work:", depth=2)["items"]]
    text = wb.call("files", action="read_text", path="work:notes.srt")
    assert "Hello" in text["text"] and text["complete"] and text["content_note"].startswith("Names, texts")  # R25 label
    from resolve_studio_mcp.toolsets import ingest

    monkeypatch.setattr(ingest, "probe", lambda p: {"seconds": 1.0, "video": {"width": 1920, "height": 1080, "rotation": -90}})
    assert wb.call("files", action="probe", path="footage:RSMCP_A001.mov")["video"]["rotation"] == -90
    assert wb.code("files", action="list", path="work:../") == "PATH_NOT_ALLOWED"


def test_a_dry_run_changes_nothing(wb: Any, tmp_path: Path) -> None:
    plan = wb.envelope("files_change", action="write_text", path="work:new.txt", text="hi")
    assert plan.get("confirm_token") or (plan.get("result") or {}).get("confirm_token")
    assert not (tmp_path / "work" / "new.txt").exists()


def test_files_change_never_overwrites_and_never_touches_footage(wb: Any, tmp_path: Path) -> None:
    work = tmp_path / "work"
    made = wb.call("files_change", action="copy", path="footage:RSMCP_A001.mov", to="work:A001_copy.mov")
    assert made["verify"] == "verified" and (work / "A001_copy.mov").read_bytes() == (wb.footage / "RSMCP_A001.mov").read_bytes()
    again = wb.call("files_change", action="copy", path="footage:RSMCP_A001.mov", to="work:A001_copy.mov")
    assert again["file"].endswith("A001_copy (2).mov")  # renamed, not overwritten
    assert wb.code("files_change", action="write_text", path="footage:x.txt", text="no") == "PATH_NOT_ALLOWED"
    assert wb.code("files_change", action="move", path="footage:RSMCP_A001.mov", to="work:x.mov") == "PATH_NOT_ALLOWED"
    assert wb.code("files_change", action="trash", path="footage:RSMCP_A001.mov") == "PATH_NOT_ALLOWED"
    assert (wb.footage / "RSMCP_A001.mov").exists()
    assert wb.call("files_change", action="mkdir", path="work:a/b")["verify"] == "verified"
    assert wb.call("files_change", action="write_text", path="work:a/b/plan.json", text="{}")["verify"] == "verified"
    assert wb.call("files_change", action="rename", path="work:a/b/plan.json", to="plan_v1.json")["verify"] == "verified"
    gone = wb.call("files_change", action="trash", path="work:a/b/plan_v1.json")
    assert gone["verify"] == "verified" and Path(gone["kept_as"]).exists()
    manifest = [json.loads(x) for x in (wb.rt.config.data_dir / "trash" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert manifest[-1]["from"] == "work:a/b/plan_v1.json"
    assert wb.code("files_change", action="write_text", path="work:run.bat", text="x") == "BAD_ARGUMENTS"  # text files only


def test_append_text_adds_to_a_report_and_keeps_what_was_there(wb: Any, tmp_path: Path) -> None:
    # Live 2026-12-16: a chat could not add sections to its report and wrote REPORT_part2.md and _part3.md instead.
    first = wb.call("files_change", action="write_text", path="work:REPORT.md", text="# Report\n1. Verdict\n")
    assert first["verify"] == "verified"
    more = wb.call("files_change", action="append_text", path="work:REPORT.md", text="2. Render: 68.78 s\n")
    assert more["verify"] == "verified" and more["added_bytes"] == len("2. Render: 68.78 s\n")
    assert (tmp_path / "work" / "REPORT.md").read_text(encoding="utf-8") == "# Report\n1. Verdict\n2. Render: 68.78 s\n"
    assert wb.code("files_change", action="append_text", path="work:none.md", text="x") == "NOT_FOUND"
    assert wb.code("files_change", action="append_text", path="footage:notes.srt", text="x") == "PATH_NOT_ALLOWED"
    assert wb.code("files_change", action="append_text", path="work:REPORT.md", text="") == "BAD_ARGUMENTS"
    assert not list((tmp_path / "work").glob("*.tmp"))


def test_write_text_makes_a_new_folder_but_not_in_a_dry_run(wb: Any, tmp_path: Path) -> None:
    # Live 2026-12-16: a report to outputs:access_report/... failed because the folder did not exist yet.
    plan = wb.envelope("files_change", action="write_text", path="work:access_report/R.md", text="hi")
    assert plan.get("confirm_token") and not (tmp_path / "work" / "access_report").exists()
    made = wb.call("files_change", action="write_text", path="work:access_report/R.md", text="hi")
    assert made["verify"] == "verified" and (tmp_path / "work" / "access_report" / "R.md").read_text(encoding="utf-8") == "hi"
    assert wb.code("files_change", action="write_text", path="work:../outside/R.md", text="x") == "PATH_NOT_ALLOWED"


def test_readonly_jobs_allow_queries_but_block_cancel_and_retry(box: Any) -> None:
    """Read-only mode must expose job status without granting worker control."""
    import sys

    b = box(readonly=True)
    q = b.rt.jobq
    q.start_worker = False
    job = q.submit("probe", [sys.executable, "-c", "print('done')"], {"cls": "io"})

    assert b.call("jobs", action="list")["jobs"][0]["id"] == job
    assert b.call("jobs", action="get", job=job)["job"]["state"] == "queued"
    waited = b.call("jobs", action="wait", job=job, seconds=0)
    assert waited["job"]["state"] == "queued" and waited["next"] == "jobs action=wait again"
    assert b.call("jobs", action="log", job=job)["lines"] == []
    assert "changes" in b.call("jobs", action="recent")

    assert b.code("jobs", action="cancel", job=job) == "READONLY"
    assert b.code("jobs", action="retry", job=job) == "READONLY"
    assert q.get(job)["state"] == "queued"


def test_jobs_tool_lists_waits_logs_cancels_and_retries(box: Any) -> None:
    """W.2: the AI's view of the worker; wait is capped at 20 s; recent says what already happened after a time-out."""
    import sys
    import time

    from resolve_studio_mcp import worker

    b = box()
    q = b.rt.jobq
    q.start_worker = False
    w = worker.Worker(q.folder, machine=lambda: worker.Machine(64_000, 8_000, 10**7))
    ok = q.submit("probe", [sys.executable, "-c", "print('done; api_key=SHOULD_NOT_SHOW')"], {"cls": "io"})
    for _ in range(100):
        w.tick()
        if q.get(ok)["state"] == "succeeded":
            break
        time.sleep(0.1)
    assert b.call("jobs", action="list")["jobs"][0]["id"] == ok
    assert b.call("jobs", action="get", job=ok)["job"]["state"] == "succeeded"
    assert b.call("jobs", action="wait", job=ok, seconds=5)["job"]["state"] == "succeeded"
    log = b.call("jobs", action="log", job=ok)
    assert any("done" in x for x in log["lines"]) and "SHOULD_NOT_SHOW" not in str(log["lines"]) and log["content_note"]
    slow = q.submit("ffmpeg", [sys.executable, "-c", "import time; time.sleep(30)"], {"cls": "cpu_heavy"})
    w.tick()
    assert b.call("jobs", action="cancel", job=slow)["job"]["id"] == slow
    for _ in range(50):
        w.tick()
        if q.get(slow)["state"] == "cancelled":
            break
        time.sleep(0.1)
    again = b.call("jobs", action="retry", job=slow)
    assert again["retry_of"] == slow and again["job"]["state"] == "queued"
    assert "already happened" in b.call("jobs", action="recent")["note"]
    assert b.code("jobs", action="wait", job=ok, seconds=21) == "BAD_ARGUMENTS"  # never more than 20 s
    q.cancel(again["job"]["id"])


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="needs ffmpeg")
def test_deliver_reports_pictures_copies_and_asks_before_opening(box: Any, tmp_path: Path) -> None:
    """W.5 on generated media: a short report, ONE picture per answer, a verified copy to the delivery folder; open asks the person."""
    from resolve_studio_mcp import testmedia

    testmedia.make("bars", tmp_path / "out" / "renders", short=True)
    (tmp_path / "out" / "renders" / "RSMCP_bars_A.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n", encoding="utf-8")
    (tmp_path / "drive").mkdir()
    b = box(delivery_root=tmp_path / "drive")
    rep = b.call("deliver", action="report", file="outputs:renders/RSMCP_bars_A.mp4")
    assert 1.5 < rep["seconds"] < 2.5 and rep["subtitles"] == ["RSMCP_bars_A.srt"] and len(rep["sha256"]) == 64
    assert len(json.dumps(rep)) < 2000
    for action in ("still", "contact_sheet"):
        raw = b.raw("deliver", action=action, file="outputs:renders/RSMCP_bars_A.mp4", at_s=1)
        assert [c.type for c in raw.content].count("image") == 1
    copy = b.call("deliver", action="copy_to", file="outputs:renders/RSMCP_bars_A.mp4", to="delivery:Reels")
    assert copy["verify"] == "verified" and (tmp_path / "drive" / "Reels" / "RSMCP_bars_A.mp4").is_file()
    assert (tmp_path / "drive" / "Reels" / "RSMCP_bars_A.srt").is_file()
    again = b.call("deliver", action="copy_to", file="outputs:renders/RSMCP_bars_A.mp4", to="delivery:Reels")
    assert again["copied_to"].endswith("RSMCP_bars_A (2).mp4")  # never overwritten
    assert b.call("deliver", action="checksum", file="outputs:renders/RSMCP_bars_A.mp4")["sha256"] == rep["sha256"]
    assert b.code("deliver", action="open", file="outputs:renders/RSMCP_bars_A.mp4") == "WAITING_APPROVAL"  # the person approves first
    assert b.code("deliver", action="reveal", file="outputs:renders/RSMCP_bars_A.mp4") == "WAITING_APPROVAL"
    plan = b.envelope("deliver", action="proxy", file="outputs:renders/RSMCP_bars_A.mp4")
    assert plan.get("confirm_token") or (plan.get("result") or {}).get("confirm_token")
    assert b.code("deliver", action="copy_to", file="outputs:renders/RSMCP_bars_A.mp4", to="work:x") == "BAD_ARGUMENTS"
