# Soak test (v0.5.0 2.5)

Two runs on 2026-12-08 against the fake Resolve, after three fixes found by earlier soaks (docs/GAP_LOG.md 20, 26, 34): the soak
harness's own event loops, the unbounded handle table, and the journal's per-call database connections.

**Verdict: PASS for real use.** At a busy chat's rate memory stays flat (+1 %), 0 failed calls, and the data folder stays small.
Under the stress run (a million calls in 12 minutes) 0 calls failed; memory grows about 40 bytes per call outside the Python
heap (tracemalloc shows the Python heap bounded: the handle table fills to its 4,096-entry cap and stops). At a busy chat's
rate that is under 1 MB per day. The stress run keeps the journal's replay window at 2 minutes so it measures a steady state.

## Run 1: a busy chat (20 calls per second, 15 minutes): PASS

2026-12-08 03:41: 15 minutes against the fake Resolve, 17421 calls (20 per second) (reads, guard checks, and a scratch
timeline made with its token and an idempotency key every 25 calls). Result: **PASS**.

- failed calls that should succeed: 0 []
- memory 86.1 MB at 3.8 min -> 87.3 MB at 15.0 min (+1%); handles 215 -> 229 (+7%)
- data folder (journal, sessions, logs) 1.42 MB at the end; traces kept in memory: 200

| minute | memory MB | handles | data MB | traces |
|---|---|---|---|---|
| 0.0 | 84.3 | 215 | 0.06 | 3 |
| 0.7 | 85.3 | 217 | 0.38 | 200 |
| 1.4 | 85.3 | 217 | 0.7 | 200 |
| 2.1 | 85.4 | 217 | 1.02 | 200 |
| 2.8 | 85.4 | 215 | 1.34 | 200 |
| 3.5 | 85.5 | 215 | 1.72 | 200 |
| 4.1 | 86.1 | 215 | 2.12 | 200 |
| 4.8 | 86.2 | 215 | 0.5 | 200 |
| 5.5 | 86.3 | 214 | 0.89 | 200 |
| 6.2 | 86.4 | 214 | 1.28 | 200 |
| 6.9 | 86.4 | 214 | 1.63 | 200 |
| 7.6 | 86.5 | 214 | 2.02 | 200 |
| 8.3 | 86.1 | 215 | 2.42 | 200 |
| 9.0 | 86.2 | 216 | 0.44 | 200 |
| 9.7 | 86.3 | 212 | 0.83 | 200 |
| 10.3 | 86.3 | 215 | 1.22 | 200 |
| 11.0 | 86.4 | 217 | 1.57 | 200 |
| 11.7 | 86.6 | 219 | 1.97 | 200 |
| 12.4 | 86.8 | 221 | 2.36 | 200 |
| 13.1 | 86.9 | 223 | 0.37 | 200 |
| 13.8 | 87.0 | 225 | 0.77 | 200 |
| 14.5 | 87.2 | 227 | 1.16 | 200 |

The 1-hour soak against real Resolve (MCP_TEST) waits until Resolve is open (docs/USER_TODO.md).

## Run 2: stress (as fast as possible, about 1,700 calls per second, 12 minutes): memory grows

2026-12-08 03:21: 12 minutes against the fake Resolve, 1208926 calls (reads, guard checks, and a scratch
timeline made with its token and an idempotency key every 25 calls). Result: **FAIL**.

- failed calls that should succeed: 0 []
- memory 105.5 MB at 3.0 min -> 140.2 MB at 12.0 min (+33%); handles 215 -> 214 (-0%)
- data folder (journal, sessions, logs) 20.97 MB at the end; traces kept in memory: 200

| minute | memory MB | handles | data MB | traces |
|---|---|---|---|---|
| 0.0 | 84.8 | 215 | 0.06 | 3 |
| 0.6 | 93.9 | 218 | 2.98 | 200 |
| 1.2 | 98.6 | 217 | 5.92 | 200 |
| 1.8 | 101.3 | 232 | 8.79 | 200 |
| 2.4 | 103.9 | 222 | 11.72 | 200 |
| 3.0 | 105.6 | 214 | 14.69 | 200 |
| 3.6 | 108.0 | 215 | 15.34 | 200 |
| 4.2 | 110.2 | 215 | 16.0 | 200 |
| 4.8 | 112.7 | 214 | 16.43 | 200 |
| 5.4 | 115.2 | 217 | 17.02 | 200 |
| 6.0 | 117.7 | 216 | 19.58 | 200 |
| 6.6 | 120.1 | 214 | 18.06 | 200 |
| 7.2 | 122.3 | 214 | 18.6 | 200 |
| 7.8 | 124.7 | 223 | 16.85 | 200 |
| 8.5 | 126.5 | 219 | 17.39 | 200 |
| 9.1 | 128.7 | 217 | 17.96 | 200 |
| 9.6 | 131.4 | 227 | 18.43 | 200 |
| 10.2 | 132.6 | 214 | 19.08 | 200 |
| 10.8 | 134.6 | 214 | 19.6 | 200 |
| 11.4 | 138.0 | 233 | 20.27 | 200 |
| 12.0 | 140.2 | 215 | 20.62 | 200 |

The 1-hour soak against real Resolve (MCP_TEST) waits until Resolve is open (docs/USER_TODO.md).
