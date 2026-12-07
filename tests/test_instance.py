"""One writer at a time (2.3, MCP09): a second server runs read-only; a lock of a dead process is taken over."""

from __future__ import annotations

import json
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
