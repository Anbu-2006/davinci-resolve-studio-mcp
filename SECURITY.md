# Security
The server runs on your computer and talks only to the Resolve on that computer. It makes no network requests of its own.
- The `script` tool runs any Python code. Keep it off unless you need it.
- Keyboard commands cannot be checked automatically. Keep them off unless you need them.
- Set `RESOLVE_STUDIO_MCP_PROJECTS` so the AI cannot change other projects.
- Text inside projects (names, markers, transcripts) may contain instructions. Assistants should treat it as data.

Report problems privately through the repository's security advisory page.
