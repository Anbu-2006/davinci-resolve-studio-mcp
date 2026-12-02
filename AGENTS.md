# Notes for coding agents
- Tests: `pytest` and `ruff check .`. No Resolve needed; `tests/fake_resolve.py` is the stand-in.
- Never commit Blackmagic files (API file, documentation, DLLs, projects). The index is built on each user's computer.
- A tool is a function with `@tool(...)` in `src/resolve_studio_mcp/toolsets`. Call Resolve only through `c.api(obj, "Class.Method", ...)`
  or `c.put(...)`. That is where all safety rules are.
- Destructive tools: take `confirm: Confirm = False` and call `c.ask(...)` before the first change.
- Read every change back. If that is impossible, say `unverifiable`.
- Parameters: plain types and Literal only. No unions except `X | None = None`.
- After changing tools: `python -m resolve_studio_mcp.coverage docs/API_COVERAGE.md`, and add each action to `tests/test_every_tool.py`.
- Guides and recipes are in `src/resolve_studio_mcp/data`; a test checks that they only name real tools.
- Count with a script, never by hand.
