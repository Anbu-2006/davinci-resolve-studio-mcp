# Soak test (v0.5.0 2.5)

2026-12-07 08:08: 120 minutes against the fake Resolve, 182835 calls (reads, guard checks, and a scratch
timeline made with its token and an idempotency key every 25 calls). Result: **FAIL**.

- failed calls that should succeed: 0 []
- memory 115.9 MB at 10.0 min -> 261.0 MB at 120.0 min (+125%); handles 215 -> 217 (+1%)
- data folder (journal, sessions, logs) 8.43 MB at the end; traces kept in memory: 200

| minute | memory MB | handles | data MB | traces |
|---|---|---|---|---|
| 0.0 | 81.5 | 212 | 0.05 | 3 |
| 1.7 | 91.5 | 213 | 0.47 | 200 |
| 4.2 | 98.7 | 210 | 0.88 | 200 |
| 7.5 | 108.9 | 212 | 1.32 | 200 |
| 13.8 | 117.9 | 217 | 1.7 | 200 |
| 17.2 | 128.0 | 216 | 2.11 | 200 |
| 21.0 | 135.5 | 208 | 2.53 | 200 |
| 25.2 | 144.4 | 208 | 2.94 | 200 |
| 29.5 | 152.2 | 217 | 3.35 | 200 |
| 34.1 | 161.3 | 217 | 3.77 | 200 |
| 39.3 | 169.8 | 216 | 4.18 | 200 |
| 44.9 | 179.3 | 217 | 4.59 | 200 |
| 51.0 | 190.4 | 216 | 5.01 | 200 |
| 57.5 | 199.7 | 214 | 5.42 | 200 |
| 64.2 | 204.1 | 212 | 5.83 | 200 |
| 71.4 | 212.9 | 209 | 6.24 | 200 |
| 79.3 | 223.7 | 214 | 6.65 | 200 |
| 87.5 | 231.9 | 217 | 7.09 | 200 |
| 97.9 | 238.1 | 215 | 7.48 | 200 |
| 107.4 | 249.8 | 211 | 7.89 | 200 |
| 116.9 | 256.7 | 213 | 8.3 | 200 |

The 1-hour soak against real Resolve (MCP_TEST) waits until Resolve is open (docs/USER_TODO.md).
