---
name: verify
description: Run the local CI of resolve-studio-mcp (scripts\ci.ps1 - ruff check, ruff format --check, pytest, the tool lint and the tools.lock check, then the tests on Python 3.10 and 3.13) and report green or red. Use it before every commit, and whenever you are about to say that work is done, fixed or passing.
---

# Verify (local CI)

1. Run, from the repo folder, in PowerShell:
   `powershell -NoProfile -File scripts\ci.ps1`
   Use `-Fast` (only the repo's own Python) between small steps; before a commit run it without `-Fast`.
   It takes several minutes: run it in the background if your client would cancel a long call, and wait for it to finish.
2. Read the last lines. `CI GREEN` with exit code 0 means green. `CI RED: <steps>` means red.
3. If it is red, do not commit. Give the output to the log-reader subagent when it is long, fix the cause
   (superpowers:systematic-debugging), and run it again.
4. `tools.lock check` red after a deliberate tool change: run `python -m resolve_studio_mcp.toolcheck lock --write --why "..."`
   (it writes the CHANGELOG line naming the changed tools).
5. Report in one or two lines: green or red, the step names that failed, and the time.

Never change a test only to make it pass. Never skip hooks (`--no-verify`). Never push: CI here is local only.
