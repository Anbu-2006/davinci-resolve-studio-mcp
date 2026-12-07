# ADR 0002: the job worker talks to the server through a shared SQLite file, not a named pipe

Date: 2026-12-07. Status: decided.

## Context
Change order 1, W.2: a detached worker owns long jobs so they survive a chat reconnect and a server restart; it suggests a per-user
named pipe with a random token, and a SQLite journal.

## Decision
The server and the worker share ONE SQLite file, `<data folder>/worker/jobs.sqlite3` (WAL mode). The server inserts a job (state
queued) and reads its state; the worker starts, watches, cancels and finishes jobs and writes their state, a heartbeat and its pid.
No pipe, no token, no listening port.

## Why
- Same security boundary: the file lives in the person's own data folder (per-user NTFS permissions), exactly who could open a
  per-user pipe. A pipe adds a second channel to secure; the journal is needed anyway.
- A restarted server needs nothing from the old one: it reads the same file. A worker that died leaves 'running' rows that the next
  worker marks 'orphaned' (pid check), so nothing waits forever.
- Fewer moving parts on Windows (no pipe ACLs, no reconnect logic); tested in tests/test_worker.py, including a real worker process.

## Consequences
- The AI never sends a command line: the server builds argv from typed recipes (W.3) and inserts it; the worker only runs rows.
- A job runs in a Windows Job Object (tree ends together, below-normal priority, a memory limit), never sees *_KEY/_TOKEN/_SECRET
  variables, and the PC stays awake while jobs run. The worker stops 5 minutes after its last job.
