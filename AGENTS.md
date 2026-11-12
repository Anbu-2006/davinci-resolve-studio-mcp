# Notes for coding agents
- Run tests: `python -m unittest discover -t . -s tests` (or `pytest`). No Resolve needed.
- Never commit Blackmagic files (stubs, docs, DLLs, projects). The index is built on each user's machine.
- All Resolve calls run on one worker thread: write `fn(rt, app, ...)` and go through `Runtime.invoke_sync`.
- A destructive action needs a confirmation token. `_pre_confirmed` is internal and must never come from a client.
- Read every write back. If that is impossible, say `unverifiable`.
- Count with a script, never by hand.
- Knowledge lives in `src/resolve_studio_mcp/data` (pages, recipes, quirks).
