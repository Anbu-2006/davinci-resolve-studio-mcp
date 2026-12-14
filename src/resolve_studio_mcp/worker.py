"""The job worker (v0.5.0 W.2): a small detached process that owns long jobs, so they survive a chat reconnect and a server restart.

The MCP server and the worker share one SQLite file in the person's own data folder (jobs.sqlite3): the server queues a job and
reads its state; the worker starts it, watches it and writes what happens. (The build prompt suggests a named pipe with a token;
the shared file has the same security boundary, the person's account, and fewer moving parts: docs/adr/0002-job-worker.md.)

Scheduler: at most 1 gpu_heavy job, 2 cpu_heavy, 2 io at a time. Before a job starts: free RAM >= need + 2 GB, free VRAM >= need +
512 MB (when the job needs the GPU), free disk >= 1.2 x need; otherwise it waits (waiting_resources) with a plain reason.
Every job runs inside a Windows Job Object (the whole process tree ends together, below-normal priority, a memory limit). While
jobs run the PC is kept awake. A job left 'running' by a worker that died becomes 'orphaned'.

    python -m resolve_studio_mcp.worker <folder>        (started by the server; stops by itself after 5 idle minutes)
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ResolveError

STATES = ("queued", "waiting_resources", "running", "succeeded", "failed", "cancelled", "orphaned")
LIMITS = {"gpu_heavy": 1, "cpu_heavy": 2, "io": 2}
IDLE_EXIT = float(os.environ.get("RSMCP_WORKER_IDLE", "300"))  # tests set a few seconds
HEARTBEAT_STALE = 15.0
WAIT_MAX = 19.75  # Leave a little of the 20 s MCP call budget for dispatch and serialization.
BELOW_NORMAL = 0x00004000
NO_WINDOW = 0x08000000
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT, recipe TEXT, params TEXT, argv TEXT, cwd TEXT, needs TEXT, outputs TEXT,
  state TEXT, progress REAL, eta_s REAL, phase TEXT, created REAL, started REAL, ended REAL, pid INTEGER,
  log TEXT, error TEXT, cancel INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0, created_by TEXT, waiting_why TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect(folder: Path) -> sqlite3.Connection:
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "jobs.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


# ------------------------------------------------------------------------------------ machine facts for the scheduler
def free_ram_mb() -> int:
    if os.name == "nt":

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]  # fmt: skip

        ms = MS()
        ms.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return int(ms.ullAvailPhys / 2**20)
    if sys.platform == "darwin":  # macOS has no SC_AVPHYS_PAGES; vm_stat is part of the system
        try:
            return mac_free_mb(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout)  # noqa: S603, S607
        except (OSError, subprocess.SubprocessError):
            return 0
    try:
        available = linux_available_mb(Path("/proc/meminfo").read_text(encoding="utf-8"))
    except OSError:
        available = None
    if available is not None:
        return available
    try:
        return int(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**20)
    except (ValueError, OSError):
        return 0


def mac_free_mb(vm_stat: str) -> int:
    """Free + inactive + speculative pages of `vm_stat` (memory macOS gives back at once), in MB; 0 when it cannot be read."""
    import re

    size = re.search(r"page size of (\d+) bytes", vm_stat)
    pages = sum(int(m.group(1)) for m in re.finditer(r"Pages (?:free|inactive|speculative):\s+(\d+)", vm_stat))
    return pages * int(size.group(1)) // 2**20 if size else 0


def linux_available_mb(meminfo: str) -> int | None:
    """MemAvailable of /proc/meminfo in MB (free memory plus cache the kernel can drop); None when the line is missing."""
    for line in meminfo.splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return None


def free_vram_mb() -> int | None:
    """Free graphics memory from nvidia-smi (no install needed); None when there is no NVIDIA card."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    try:
        out = subprocess.run([smi, "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                             creationflags=NO_WINDOW if os.name == "nt" else 0)  # fmt: skip
        return int(out.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def free_disk_mb(folder: Path) -> int:
    return int(shutil.disk_usage(folder).free / 2**20)


@dataclass
class Machine:
    """What the scheduler sees; tests pass their own (a faked low-VRAM machine)."""

    ram_mb: int
    vram_mb: int | None
    disk_mb: int

    @classmethod
    def now(cls, folder: Path) -> Machine:
        return cls(free_ram_mb(), free_vram_mb(), free_disk_mb(folder))


def admit(needs: dict[str, Any], m: Machine, running: dict[str, int]) -> str | None:
    """None = may start now; else the plain reason it must wait."""
    cls = needs.get("cls", "io")
    if running.get(cls, 0) >= LIMITS.get(cls, 1):
        return f"{running[cls]} {cls} job(s) already run (at most {LIMITS.get(cls, 1)} at a time)"
    if m.ram_mb < int(needs.get("ram_mb", 0)) + 2048:
        return f"free memory {m.ram_mb} MB; this job needs {needs.get('ram_mb', 0)} MB + 2 GB spare (close programs, or wait)"
    if needs.get("vram_mb"):
        if m.vram_mb is None:
            return "this job needs a graphics card with CUDA and none was found"
        if m.vram_mb < int(needs["vram_mb"]) + 512:
            return f"free graphics memory {m.vram_mb} MB; this job needs {needs['vram_mb']} MB + 512 MB (a render in Resolve may hold it)"
    if m.disk_mb < 1.2 * int(needs.get("disk_mb", 0)):
        return f"free disk {m.disk_mb} MB; this job needs {needs.get('disk_mb', 0)} MB x 1.2"
    return None


# ------------------------------------------------------------------------------------ Windows Job Objects
class WinJob:
    """A Job Object: KILL_ON_JOB_CLOSE (the whole tree ends with it) and a memory limit per process."""

    def __init__(self, memory_mb: int = 0) -> None:
        self.handle = None
        if os.name != "nt":
            return
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = ctypes.c_void_p
        self.handle = k.CreateJobObjectW(None, None)

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                        ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]  # fmt: skip

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]  # fmt: skip

        info = Extended()
        info.Basic.LimitFlags = 0x2000 | (0x100 if memory_mb else 0)  # KILL_ON_JOB_CLOSE | PROCESS_MEMORY
        info.ProcessMemoryLimit = memory_mb * 2**20
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info))  # JobObjectExtendedLimitInformation

    def add(self, proc: subprocess.Popen[bytes]) -> None:
        if self.handle:
            k = ctypes.windll.kernel32
            k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            k.AssignProcessToJobObject(self.handle, int(proc._handle))  # type: ignore[attr-defined]

    def kill(self) -> None:
        if self.handle:
            k = ctypes.windll.kernel32
            k.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            k.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            ctypes.windll.kernel32.CloseHandle(self.handle)
            self.handle = None


def keep_awake(on: bool) -> None:
    """While jobs run, Windows may not sleep (ES_CONTINUOUS | ES_SYSTEM_REQUIRED); off again when the last one ends."""
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))


def pid_alive(pid: int | None) -> bool:
    from .instance import alive

    return bool(pid) and alive(int(pid))


# ------------------------------------------------------------------------------------ the server's side
class JobQueue:
    def __init__(self, folder: Path, start_worker: bool = True) -> None:
        self.folder = folder
        self.start_worker = start_worker
        self.lock = threading.Lock()

    def _db(self) -> sqlite3.Connection:
        return connect(self.folder)

    def submit(self, kind: str, argv: list[str], needs: dict[str, Any], recipe: str = "", params: dict[str, Any] | None = None,
               outputs: list[str] | None = None, cwd: str = "", created_by: str = "") -> str:  # fmt: skip
        with self.lock, self._db() as db:
            n = db.execute("SELECT COUNT(*) FROM jobs WHERE kind = ?", (kind,)).fetchone()[0] + 1
            job_id = f"{kind[:2]}-{n:04d}"
            while db.execute("SELECT 1 FROM jobs WHERE id = ?", (job_id,)).fetchone():
                n += 1
                job_id = f"{kind[:2]}-{n:04d}"
            log = str(self.folder / "logs" / f"{job_id}.log")
            db.execute(
                "INSERT INTO jobs (id, kind, recipe, params, argv, cwd, needs, outputs, state, created, log, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (job_id, kind, recipe, json.dumps(params or {}), json.dumps(argv), cwd, json.dumps(needs), json.dumps(outputs or []), "queued", time.time(), log, created_by),
            )  # fmt: skip
        if self.start_worker:
            self.ensure_worker()
        return job_id

    def get(self, job_id: str) -> dict[str, Any]:
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise ResolveError("NOT_FOUND", f"There is no job {job_id}.", "List the jobs with jobs action=list.")
        return public(dict(row))

    def list(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [public(dict(r)) for r in rows]

    def wait(self, job_id: str, seconds: float) -> dict[str, Any]:
        """Wait at most 20 s; come back early when the state or the phase changes."""
        end = time.monotonic() + min(max(0.0, seconds), WAIT_MAX)
        current = self.get(job_id)
        while current["state"] in ("queued", "waiting_resources", "running"):
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.5, remaining))
            latest = self.get(job_id)
            changed = (latest["state"], latest.get("phase")) != (current["state"], current.get("phase"))
            current = latest
            if changed:
                break
        return current

    def log(self, job_id: str, lines: int = 50) -> list[str]:
        p = Path(self.get(job_id)["log"])
        if not p.is_file():
            return []
        return p.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self.lock, self._db() as db:
            db.execute("UPDATE jobs SET cancel = 1 WHERE id = ? AND state IN ('queued','waiting_resources','running')", (job_id,))
            db.execute(
                "UPDATE jobs SET state = 'cancelled', ended = ? WHERE id = ? AND state IN ('queued','waiting_resources')", (time.time(), job_id)
            )
        return self.get(job_id)

    def retry(self, job_id: str) -> str:
        old = self.get(job_id)
        if old["state"] not in ("failed", "cancelled", "orphaned"):
            raise ResolveError("BAD_ARGUMENTS", f"Job {job_id} is {old['state']}: only a failed, cancelled or orphaned job can be retried.")
        with self._db() as db:
            row = dict(db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())
        return self.submit(row["kind"], json.loads(row["argv"]), json.loads(row["needs"]), row["recipe"], json.loads(row["params"]),
                           json.loads(row["outputs"]), row["cwd"], f"retry of {job_id}")  # fmt: skip

    def cancel_all(self) -> int:
        """stop_all: every queued or running job ends (the kill switch, W.6)."""
        with self.lock, self._db() as db:
            n = db.execute("UPDATE jobs SET cancel = 1 WHERE state IN ('queued','waiting_resources','running')").rowcount
            db.execute("UPDATE jobs SET state = 'cancelled', ended = ? WHERE state IN ('queued','waiting_resources')", (time.time(),))
        return n

    def worker_alive(self) -> bool:
        with self._db() as db:
            row = db.execute("SELECT value FROM meta WHERE key = 'heartbeat'").fetchone()
        return bool(row) and time.time() - float(row[0]) < HEARTBEAT_STALE

    def ensure_worker(self) -> None:
        if self.worker_alive():
            return
        flags = (DETACHED | NO_WINDOW) if os.name == "nt" else 0
        subprocess.Popen([sys.executable, "-m", "resolve_studio_mcp.worker", str(self.folder)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)  # fmt: skip


def public(row: dict[str, Any]) -> dict[str, Any]:
    """A job as the AI sees it: state, progress, when to look again, and the error in plain words."""
    out = {k: row.get(k) for k in ("id", "kind", "recipe", "state", "progress", "eta_s", "phase", "log", "created_by", "waiting_why")}
    out["outputs"] = json.loads(row.get("outputs") or "[]")
    out["needs"] = json.loads(row.get("needs") or "{}")
    if row.get("error"):
        out["error"] = json.loads(row["error"])
    for k in ("created", "started", "ended"):
        if row.get(k):
            out[k] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row[k]))
    active = out["state"] in ("queued", "waiting_resources", "running")
    out["poll_after_s"] = 10 if active else None
    out["polls_left_hint"] = 90 if active else 0
    return out


# ------------------------------------------------------------------------------------ the worker's side
class Worker:
    def __init__(self, folder: Path, machine: Any = None) -> None:
        self.folder = folder
        self.machine = machine or (lambda: Machine.now(folder))
        self.procs: dict[str, tuple[subprocess.Popen[bytes], WinJob, Any]] = {}
        self.awake = False
        self.idle_since = time.monotonic()

    def recover(self) -> None:
        """Jobs a dead worker left running are orphaned (W.2: a crash never leaves a job 'running' forever)."""
        with connect(self.folder) as db:
            for row in db.execute("SELECT id, pid FROM jobs WHERE state = 'running'").fetchall():
                if row["id"] not in self.procs and not pid_alive(row["pid"]):
                    db.execute("UPDATE jobs SET state = 'orphaned', ended = ?, error = ? WHERE id = ?",
                               (time.time(), json.dumps({"what": "the worker stopped while the job ran", "next": "jobs action=retry"}), row["id"]))  # fmt: skip

    def tick(self) -> None:
        with connect(self.folder) as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES ('heartbeat', ?)", (str(time.time()),))
            db.execute("INSERT OR REPLACE INTO meta VALUES ('worker_pid', ?)", (str(os.getpid()),))
            for job_id, (proc, winjob, logf) in list(self.procs.items()):
                row = db.execute("SELECT cancel FROM jobs WHERE id = ?", (job_id,)).fetchone()
                if row and row["cancel"]:
                    winjob.kill()
                    proc.kill()
                code = proc.poll()
                if code is None:
                    continue
                logf.close()
                winjob.close()
                del self.procs[job_id]
                cancelled = bool(row and row["cancel"])
                state = "cancelled" if cancelled else ("succeeded" if code == 0 else "failed")
                err = (
                    None
                    if state != "failed"
                    else json.dumps(
                        {"what": f"the program stopped with code {code}", "why": tail(job_log(db, job_id)), "next": "jobs action=log, then retry"}
                    )
                )
                db.execute("UPDATE jobs SET state = ?, ended = ?, progress = ?, error = ? WHERE id = ?",
                           (state, time.time(), 100.0 if state == "succeeded" else None, err, job_id))  # fmt: skip
            running: dict[str, int] = {}
            for r in db.execute("SELECT needs FROM jobs WHERE state = 'running'").fetchall():
                cls = json.loads(r["needs"] or "{}").get("cls", "io")
                running[cls] = running.get(cls, 0) + 1
            waiting = db.execute("SELECT * FROM jobs WHERE state IN ('queued','waiting_resources') AND cancel = 0 ORDER BY created").fetchall()
            m = self.machine() if waiting else None
            for row in waiting:
                needs = json.loads(row["needs"] or "{}")
                why = admit(needs, m, running) if m else None
                if why:
                    db.execute("UPDATE jobs SET state = 'waiting_resources', waiting_why = ? WHERE id = ?", (why, row["id"]))
                    continue
                self.start(db, dict(row), needs)
                cls = needs.get("cls", "io")
                running[cls] = running.get(cls, 0) + 1
        busy = bool(self.procs)
        if busy != self.awake:
            keep_awake(busy)
            self.awake = busy
        if busy or waiting:
            self.idle_since = time.monotonic()

    def start(self, db: sqlite3.Connection, row: dict[str, Any], needs: dict[str, Any]) -> None:
        argv = json.loads(row["argv"])
        log = Path(row["log"])
        log.parent.mkdir(parents=True, exist_ok=True)
        logf = log.open("ab")
        env = {k: v for k, v in os.environ.items() if not k.endswith(("_KEY", "_TOKEN", "_SECRET"))}  # a job never sees keys
        flags = (BELOW_NORMAL | NO_WINDOW) if os.name == "nt" else 0
        cwd = row["cwd"] or str(self.folder / "scratch")
        Path(cwd).mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.Popen(argv, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd, env=env, creationflags=flags)
        except OSError as e:
            logf.close()
            db.execute("UPDATE jobs SET state = 'failed', ended = ?, error = ? WHERE id = ?",
                       (time.time(), json.dumps({"what": f"the program could not start: {e}", "next": "check the recipe"}), row["id"]))  # fmt: skip
            return
        winjob = WinJob(int(needs.get("ram_mb", 0)) * 2 if needs.get("ram_mb") else 0)
        winjob.add(proc)
        self.procs[row["id"]] = (proc, winjob, logf)
        db.execute("UPDATE jobs SET state = 'running', started = ?, pid = ?, attempts = attempts + 1, waiting_why = NULL WHERE id = ?",
                   (time.time(), proc.pid, row["id"]))  # fmt: skip

    def run(self) -> None:
        self.recover()
        while True:
            self.tick()
            if not self.procs and time.monotonic() - self.idle_since > IDLE_EXIT:
                break
            time.sleep(0.5)
        keep_awake(False)


def job_log(db: sqlite3.Connection, job_id: str) -> str:
    row = db.execute("SELECT log FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return row["log"] if row else ""


def tail(path: str, n: int = 400) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[-n:]
    except OSError:
        return ""


if __name__ == "__main__":
    Worker(Path(sys.argv[1])).run()
