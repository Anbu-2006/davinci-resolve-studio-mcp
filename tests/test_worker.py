"""W.2: the job worker. Jobs survive a server restart, wait for resources instead of crashing (the 0.4.1 'killed for low memory'
lesson), end as a whole process tree on cancel, never see API keys, and a job left running by a dead worker becomes orphaned."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from resolve_studio_mcp import worker
from resolve_studio_mcp.errors import ResolveError

PY = sys.executable
BIG = worker.Machine(ram_mb=64_000, vram_mb=8_000, disk_mb=10**7)


def until(w: worker.Worker, q: worker.JobQueue, job_id: str, states: tuple[str, ...], seconds: float = 30) -> dict:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        w.tick()
        j = q.get(job_id)
        if j["state"] in states:
            return j
        time.sleep(0.2)
    raise AssertionError(f"{job_id} stayed {q.get(job_id)['state']}")


def test_a_job_runs_and_survives_a_server_restart(tmp_path: Path) -> None:
    q = worker.JobQueue(tmp_path, start_worker=False)
    w = worker.Worker(tmp_path, machine=lambda: BIG)
    job = q.submit("probe", [PY, "-c", "print('hello from the job')"], {"cls": "io"})
    assert job.startswith("pr-") and q.get(job)["state"] == "queued" and q.get(job)["poll_after_s"] == 10
    done = until(w, q, job, ("succeeded", "failed"))
    assert done["state"] == "succeeded" and "hello from the job" in "\n".join(q.log(job))
    again = worker.JobQueue(tmp_path, start_worker=False)  # what a restarted server sees
    assert again.get(job)["state"] == "succeeded" and again.list()[0]["id"] == job


def test_a_gpu_job_waits_on_a_low_vram_machine_instead_of_crashing(tmp_path: Path) -> None:
    q = worker.JobQueue(tmp_path, start_worker=False)
    small = worker.Machine(ram_mb=64_000, vram_mb=300, disk_mb=10**7)
    w = worker.Worker(tmp_path, machine=lambda: small)
    job = q.submit("transcribe", [PY, "-c", "pass"], {"cls": "gpu_heavy", "vram_mb": 2000})
    w.tick()
    j = q.get(job)
    assert j["state"] == "waiting_resources" and "graphics memory 300 MB" in j["waiting_why"]
    assert worker.admit({"cls": "io", "ram_mb": 63_000}, small, {}) is not None  # not enough RAM either
    assert worker.admit({"cls": "gpu_heavy", "vram_mb": 2000}, worker.Machine(64_000, None, 10**7), {}).startswith("this job needs a graphics card")


def test_limits_per_kind(tmp_path: Path) -> None:
    assert worker.admit({"cls": "gpu_heavy"}, BIG, {"gpu_heavy": 1}) is not None
    assert worker.admit({"cls": "cpu_heavy"}, BIG, {"cpu_heavy": 1}) is None
    assert worker.admit({"cls": "cpu_heavy"}, BIG, {"cpu_heavy": 2}) is not None


def test_cancel_ends_the_whole_tree_within_a_second(tmp_path: Path) -> None:
    q = worker.JobQueue(tmp_path, start_worker=False)
    w = worker.Worker(tmp_path, machine=lambda: BIG)
    child = tmp_path / "child.pid"
    script = (f"import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
              f"open(r'{child}', 'w').write(str(p.pid)); time.sleep(60)")  # fmt: skip
    job = q.submit("ffmpeg", [PY, "-c", script], {"cls": "cpu_heavy"})
    until(w, q, job, ("running",))
    end = time.monotonic() + 10
    while not child.exists() and time.monotonic() < end:
        time.sleep(0.1)
    grandchild = int(child.read_text())
    t0 = time.monotonic()
    q.cancel(job)
    done = until(w, q, job, ("cancelled",), 5)
    assert done["state"] == "cancelled"
    end = time.monotonic() + 1.0
    while worker.pid_alive(grandchild) and time.monotonic() < end:
        time.sleep(0.05)
    if os.name == "nt":
        assert not worker.pid_alive(grandchild), "the Job Object should end the grandchild too"
    assert time.monotonic() - t0 < 3


def test_a_job_never_sees_api_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_PEXELS_KEY", "secret-123")
    q = worker.JobQueue(tmp_path, start_worker=False)
    w = worker.Worker(tmp_path, machine=lambda: BIG)
    job = q.submit("probe", [PY, "-c", "import os; print(os.environ.get('RESOLVE_STUDIO_MCP_PEXELS_KEY', 'none'))"], {})
    until(w, q, job, ("succeeded",))
    assert "secret-123" not in "\n".join(q.log(job)) and "none" in "\n".join(q.log(job))


def test_a_job_left_running_by_a_dead_worker_is_orphaned_and_can_be_retried(tmp_path: Path) -> None:
    q = worker.JobQueue(tmp_path, start_worker=False)
    job = q.submit("transcode", [PY, "-c", "pass"], {})
    with worker.connect(tmp_path) as db:
        db.execute("UPDATE jobs SET state = 'running', pid = 999999 WHERE id = ?", (job,))
    worker.Worker(tmp_path, machine=lambda: BIG).recover()
    assert q.get(job)["state"] == "orphaned" and q.get(job)["error"]["next"] == "jobs action=retry"
    again = q.retry(job)
    assert again != job and q.get(again)["state"] == "queued" and q.get(again)["created_by"] == f"retry of {job}"
    with pytest.raises(ResolveError):
        q.retry(again)  # a queued job is not retried


def test_wait_counts_database_time_and_does_not_sleep_past_its_deadline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    elapsed = 0.0
    q = worker.JobQueue(tmp_path, start_worker=False)

    def tick(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds

    def get(_job: str) -> dict:
        tick(0.0625)
        return {"state": "running"}

    monkeypatch.setattr(worker, "time", SimpleNamespace(monotonic=lambda: elapsed, sleep=tick))
    monkeypatch.setattr(q, "get", get)
    assert q.wait("a-job", 20)["state"] == "running"
    assert elapsed <= 20


VM_STAT = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               10000.
Pages active:                            200000.
Pages inactive:                          150000.
Pages speculative:                         2000.
Pages wired down:                         90000.
"""


def test_free_memory_on_a_mac_counts_free_inactive_and_speculative_pages() -> None:
    # macOS has no SC_AVPHYS_PAGES: free_ram_mb() said 0 there, so every job waited for memory forever (GitHub macOS runner).
    assert worker.mac_free_mb(VM_STAT) == (10000 + 150000 + 2000) * 16384 // 2**20
    assert worker.mac_free_mb("no numbers here") == 0


def test_free_memory_on_linux_uses_memavailable() -> None:
    text = "MemTotal:       16000000 kB\nMemFree:          500000 kB\nMemAvailable:    9000000 kB\n"
    assert worker.linux_available_mb(text) == 9000000 // 1024
    assert worker.linux_available_mb("MemTotal: 1 kB\n") is None


def test_the_real_worker_process_starts_runs_and_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RSMCP_WORKER_IDLE", "3")  # the worker stops 3 s after its last job here
    q = worker.JobQueue(tmp_path)  # starts python -m resolve_studio_mcp.worker
    job = q.submit("probe", [PY, "-c", "print('real worker')"], {"cls": "io"})
    end = time.monotonic() + 45
    while q.get(job)["state"] not in ("succeeded", "failed") and time.monotonic() < end:
        time.sleep(0.5)
    assert q.get(job)["state"] == "succeeded" and q.worker_alive()
    assert q.wait(job, 60)["state"] == "succeeded"  # wait returns at once for a finished job (and never waits over 20 s)
    end = time.monotonic() + 30
    while q.worker_alive() and time.monotonic() < end:
        time.sleep(1)
    assert not q.worker_alive()  # it stopped by itself
