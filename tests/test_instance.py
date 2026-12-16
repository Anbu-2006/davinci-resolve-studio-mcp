"""One writer at a time (2.3, MCP09): a second server runs read-only; a lock of a dead process is taken over."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from resolve_studio_mcp import instance


def test_the_first_server_writes_and_a_second_one_only_reads(tmp_path: Path) -> None:
    assert instance.claim(tmp_path) == {"role": "writer"}
    assert instance.claim(tmp_path) == {"role": "writer"}  # the same process again
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        (tmp_path / "writer.lock").write_text(json.dumps({"pid": other.pid, "since": "now"}), encoding="utf-8")
        role = instance.claim(tmp_path)
        assert role["role"] == "reader" and role["writer_pid"] == other.pid
    finally:
        other.kill()
        other.wait()
    assert instance.claim(tmp_path) == {"role": "writer"}  # its process is gone: taken over
    instance.release(tmp_path)
    assert not (tmp_path / "writer.lock").exists()


def test_status_shows_call_metrics(box) -> None:
    b = box()
    b.call("get_timeline")
    b.call("get_timeline")
    m = b.call("status")["metrics"]
    row = next(r for r in m["busiest"] if r["tool"] == "get_timeline")
    assert row["calls"] == 2 and row["p95_ms"] >= row["p50_ms"] >= 0 and m["calls"] >= 2


def test_the_lock_is_taken_at_the_first_change_not_at_start(box, tmp_path: Path, monkeypatch) -> None:
    # Claude Desktop on Windows starts two copies of the server and its chat may talk to the second one (live, 2026-12-16):
    # with the lock taken at start-up that chat could never change anything.
    monkeypatch.setattr(instance, "FOLDER", None)
    instance.take()  # without a data folder (tests, other programs) nothing is locked
    b = box()
    instance.use(tmp_path)
    lock = tmp_path / "writer.lock"
    st = b.call("status")
    assert not lock.exists() and st["settings"]["readonly"] is False and st["settings"]["writer"].startswith("free")
    b.call("edit_markers", action="add", markers=[{"frame": 10, "color": "Blue", "name": "RSMCP lock"}])
    assert json.loads(lock.read_text(encoding="utf-8"))["pid"] == os.getpid() and instance.holds()
    assert b.call("status")["settings"]["writer"] == "this server"
    instance.release(tmp_path)


def test_a_second_writer_is_refused_with_its_process_and_takes_over_when_it_is_gone(box, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(instance, "FOLDER", None)
    b = box()
    names = set(b.server.specs)
    instance.use(tmp_path)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        (tmp_path / "writer.lock").write_text(json.dumps({"pid": other.pid, "since": "now"}), encoding="utf-8")
        st = b.call("status")
        assert st["settings"]["readonly"] is True and str(other.pid) in st["second_instance"]
        assert instance.writable(False) is False and instance.other_writer()["pid"] == other.pid
        out = b.call("edit_markers", action="add", markers=[{"frame": 12, "color": "Blue", "name": "RSMCP lock"}])
        assert out["error"]["code"] == "READONLY" and str(other.pid) in out["error"]["message"]
        assert "repeat the same call" in out["error"]["fix"]
        assert set(b.server.specs) == names  # every tool stays listed: the role can change while the server runs
    finally:
        other.kill()
        other.wait()
    out = b.call("edit_markers", action="add", markers=[{"frame": 12, "color": "Blue", "name": "RSMCP lock"}])
    assert out["ok"] and instance.holds()  # the other process is gone: this server took the lock over
    instance.release(tmp_path)
