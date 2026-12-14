"""Soak test (v0.5.0 2.5): mixed calls against the fake Resolve for a long time; watches memory, Windows handles and log size.

    python scripts/soak.py --minutes 120 --out docs/SOAK.md
Pass: no failed call that should succeed, memory and handles flat (growth under 20% from the first 10 minutes to the end).
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def memory_mb() -> float:
    if os.name != "nt":
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    class PMC(ctypes.Structure):  # noqa: N801 - Windows struct
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
            "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]  # fmt: skip

    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    me = current_process()
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    ctypes.windll.psapi.GetProcessMemoryInfo(me, ctypes.byref(pmc), pmc.cb)
    return pmc.WorkingSetSize / 2**20


def current_process() -> int:
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p  # a 64-bit pseudo handle; without this it is cut to 32 bits
    return k.GetCurrentProcess()


def handles() -> int:
    if os.name != "nt":
        return len(os.listdir("/proc/self/fd")) if Path("/proc/self/fd").exists() else -1
    n = ctypes.c_ulong()
    ctypes.windll.kernel32.GetProcessHandleCount.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    ctypes.windll.kernel32.GetProcessHandleCount(current_process(), ctypes.byref(n))
    return n.value


def main() -> int:
    import logging

    import tests.conftest as cf

    logging.disable(logging.INFO)  # one line per Resolve call would fill gigabytes over two hours
    p = argparse.ArgumentParser()
    p.add_argument("--minutes", type=float, default=120)
    p.add_argument("--out", type=Path, default=ROOT / "docs" / "SOAK.md")
    p.add_argument("--rate", type=float, default=0, help="calls per second (0 = as fast as possible: a stress run)")
    a = p.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="rsmcp_soak_"))
    from resolve_studio_mcp import journal

    # The journal keeps each change's reply for 24 h (replay protection). The soak makes about 60 changes a second, so it would
    # pile up months of real use within minutes: keep 2 minutes here, so the run reaches the steady state it is meant to measure.
    journal.KEEP_SECONDS = 120
    b = cf.Box(tmp, cf.CapabilityIndex({}))
    # ONE event loop for the whole run, like the real server: a new loop per call (asyncio.run) opens a loopback socket pair on
    # Windows each time, and tens of thousands of them use up the local ports until accept() waits forever (seen 2026-12-07).
    runner = asyncio.Runner()

    def raw(tool: str, /, **args: Any) -> Any:
        return runner.run(b.server.call_tool(tool, args))

    b.raw = raw  # type: ignore[method-assign]
    end, n, bad, samples, t0 = time.time() + a.minutes * 60, 0, [], [], time.time()
    calls = [("status", {}), ("get_timeline", {}), ("list_timelines", {}), ("find", {"kind": "clips", "query": "a"}),
             ("get_project_settings", {}), ("check_guards", {"timeline": "current", "platform": "reels"})]  # fmt: skip
    while time.time() < end:
        name, args = calls[n % len(calls)]
        if a.rate:
            time.sleep(1 / a.rate)
        d = b.envelope(name, **args)
        if not d.get("ok") and name != "check_guards":
            bad.append(f"{name}: {(d.get('error') or {}).get('code')}")
        if n % 25 == 0:  # a change too: create and delete a scratch timeline with its tokens
            made = b.envelope("manage_timeline", action="create", name=f"RSMCP soak {n}", dry_run=True)
            tok = made.get("confirm_token") or (made.get("result") or {}).get("confirm_token")
            r = b.envelope("manage_timeline", action="create", name=f"RSMCP soak {n}", dry_run=False, confirm_token=tok, idempotency_key=f"soak-{n}")
            if not r.get("ok"):
                bad.append(f"create: {(r.get('error') or {}).get('code')}")
        if n % 200 == 0:
            b.app.log.clear()  # the fake's own record of calls grows forever; it is not the server's memory
            proj = b.app.project  # the fake keeps every scratch timeline; drop them so only the SERVER's memory is measured
            proj.timelines[:] = [t for t in proj.timelines if not t.GetName().startswith("RSMCP soak")] or proj.timelines[:1]
            logs = sum(f.stat().st_size for f in (tmp / "data").rglob("*") if f.is_file()) / 2**20
            samples.append((round((time.time() - t0) / 60, 1), round(memory_mb(), 1), handles(), round(logs, 2), len(b.rt.traces)))
        n += 1
    b.rt.conn.shutdown()
    runner.close()
    first = next((s for s in samples if s[0] >= min(10, a.minutes / 4)), samples[0])
    last = samples[-1]
    grow_mem, grow_h = (last[1] - first[1]) / max(1, first[1]), (last[2] - first[2]) / max(1, first[2])
    ok = not bad and grow_mem < 0.2 and grow_h < 0.2
    rows = "\n".join(f"| {m} | {mem} | {h} | {lg} | {tr} |" for m, mem, h, lg, tr in samples[:: max(1, len(samples) // 20)])
    a.out.write_text(
        f"""# Soak test (v0.5.0 2.5)

{time.strftime("%Y-%m-%d %H:%M")}: {a.minutes:g} minutes against the fake Resolve, {n} calls ({f"{a.rate:g} per second" if a.rate else "as fast as possible: a stress run"}) (reads, guard checks, and a scratch
timeline made with its token and an idempotency key every 25 calls). Result: **{"PASS" if ok else "FAIL"}**.

- failed calls that should succeed: {len(bad)} {bad[:5]}
- memory {first[1]} MB at {first[0]} min -> {last[1]} MB at {last[0]} min ({grow_mem:+.0%}); handles {first[2]} -> {last[2]} ({grow_h:+.0%})
- data folder (journal, sessions, logs) {last[3]} MB at the end; traces kept in memory: {last[4]}

| minute | memory MB | handles | data MB | traces |
|---|---|---|---|---|
{rows}

The 1-hour soak against real Resolve (MCP_TEST) waits until Resolve is open (docs/USER_TODO.md).
""",
        encoding="utf-8",
    )
    print("PASS" if ok else "FAIL", n, "calls", bad[:3])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
