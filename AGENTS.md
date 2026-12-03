# Notes for coding agents
- Tests: `pytest` and `ruff check .`. No Resolve needed; `tests/fake_resolve.py` is the stand-in.
- Never commit Blackmagic files (API file, documentation, DLLs, projects). The index is built on each user's computer.
- A tool is a function with `@tool(...)` in `src/resolve_studio_mcp/toolsets`. Call Resolve only through `c.api(obj, "Class.Method", ...)`
  or `c.put(...)`. That is where all safety rules are.
- Destructive tools: take `confirm: Confirm = False` and call `c.ask(...)` before the first change. The AI never sees `confirm`: the
  server sets it when the token belongs to a plan that showed the deletion.
- Changes that are not Resolve calls (files, Fusion): call `c.changing(...)` first, so that a dry run stops there.
- Never use `hasattr` on Resolve objects: the bridge answers yes to every name. Use `c.supported(...)`.
- Resolve frames and plan frames: convert only with `editplan.absolute`, `editplan.relative` and `common.end_frame`.
- Read every change back. If that is impossible, say `unverifiable`.
- Parameters: plain types and Literal only. No unions except `X | None = None`.
- After changing tools: `python -m resolve_studio_mcp.coverage docs/API_COVERAGE.md`, and add each action to `tests/test_every_tool.py`.
- Guides and recipes are in `src/resolve_studio_mcp/data`; a test checks that they only name real tools.
- Skills are in `src/resolve_studio_mcp/data/skills`. After changing one: `python scripts/sync_skills.py` (copies them into the plugin).
- Count with a script, never by hand.
- A new tool needs a written page: add it to `src/resolve_studio_mcp/data/notes/tools.json` (when, when_not, verify, examples). Tests run every example.
- After a live test: `python tools/catalog/live_tools.py`.
