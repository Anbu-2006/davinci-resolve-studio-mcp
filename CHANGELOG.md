# Changelog
## 0.2.0
- New tools in ten toolsets with typed inputs; resources and prompts; pictures of the viewer.
- One guarded path for every Resolve call: allow-list, backup before the first change, confirm, read-only mode.
- Claude desktop extension, Claude Code plugin, setup for six AI apps, optional HTTP on this computer.
- Tested with a fake Resolve. Not yet checked on a live Resolve.

Changed from 0.1.0
- `confirm=true` replaces confirmation tokens. An empty allow-list now allows no change.
- `call`, `batch` and `script` are gone: use the typed tools, or `api_call` if you turn it on.
- Data moved from the old cache folder to `%LOCALAPPDATA%\resolve-studio-mcp`.
## 0.1.0
First version.
