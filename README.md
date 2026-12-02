# resolve-studio-mcp

An MCP server that lets an AI assistant work in **DaVinci Resolve Studio 21.x**, safely, and explains Resolve to the AI as it goes.

> **Status: alpha.** The offline tests run against a fake Resolve. It has **not** been verified on a live Resolve yet.
> Run `resolve-studio-mcp-livetest` (below) before you trust it with real work.

## What it can do
- **Edit:** rough cuts, markers, titles, captions, multicam, trims, transitions, speed, vertical versions.
- **Fusion:** build and change compositions, text, keyframes and masks.
- **Color:** read node graphs, set CDL, LUT and labels, apply DRX grades, copy grades.
- **Audio:** voice isolation, loudness, silence removal.
- **AI tools:** transcription, scene cuts, Smart Reframe, subtitles.
- **Deliver:** render, then check the file that came out. Export OTIO, DRT, EDL, AAF and XML.
- **Explain itself:** `capabilities` searches everything; `guide` explains any page, feature, method or Fusion tool.

## What it cannot do
Resolve 21.2 gives scripts no access to: razor/split, insert and overwrite edits, adding or wiring grade nodes, wheels, curves and
windows, the Fairlight mixer, most plugin settings on clips, Magic Mask strokes and tracker runs. `guide('quirks')` lists these
limits and known Resolve bugs.

## Install
Using an AI assistant? Give it [INSTALL_FOR_AI.md](INSTALL_FOR_AI.md).

You need DaVinci Resolve **Studio** 21.x and 64-bit Python 3.10 to 3.12.

```
pip install "git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp.git"
resolve-studio-mcp-setup
```

Setup checks your machine, builds a local index from your own Resolve documentation and prints the line to add to your AI app.
It does not change that app's settings. In Resolve, set Preferences > System > General > *External scripting using* to **Local**.

## Safety
- Reading is free. Writing can be limited to named projects with `RESOLVE_STUDIO_MCP_PROJECTS`. If it is unset, writes are allowed
  everywhere, with a warning.
- Deleting, replacing and rendering need a confirmation token. Most also save a `.drp` backup first; the preview says if not.
- Workflows show their plan first (`dry_run=true`).
- Changes are read back where Resolve allows it. The result says `verified`, `silent_failure`, `mismatch` or `unverifiable`.
- Resolve is never started, patched or injected into. Every write is logged locally.

| Setting | Meaning |
|---|---|
| `RESOLVE_STUDIO_MCP_PROJECTS` | Projects the AI may change (comma separated) |
| `RESOLVE_STUDIO_MCP_OUTPUT_DIR` | Where backups, frames and renders go |
| `RESOLVE_STUDIO_MCP_ALLOWED_DIRS` | More folders it may write to |
| `RESOLVE_STUDIO_MCP_CALL_TIMEOUT` | Seconds per call (30) |
| `RESOLVE_STUDIO_MCP_ENABLE_UI` | `1` allows keyboard commands |
| `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT` | `1` adds a tool that runs Python (confirmed each time) |
| `RESOLVE_STUDIO_MCP_ALLOW_LAUNCH` | `1` lets it start Resolve |
| `RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED` | `1` allows methods missing from the API file |

## Live test
1. Create and open an empty project named `RSMCP_LIVETEST`.
2. Run `resolve-studio-mcp-livetest --yes` (add `--render` to test rendering).
3. Read `LIVE_TEST_REPORT.md` in the output folder. The program refuses to run in any other project.

## Troubleshooting
| Code | Do this |
|---|---|
| `RESOLVE_NOT_RUNNING` | Start Resolve and open a project |
| `SCRIPTING_UNAVAILABLE` | Set external scripting to Local, restart Resolve |
| `NOT_STUDIO` | Free Resolve has no external scripting from 21.1 |
| `PYTHON_ABI` | Use 64-bit Python 3.10 to 3.12 |
| `TIMEOUT`, `RESOLVE_BUSY` | Look for an open dialog in Resolve |
| `CONFIRMATION_REQUIRED` | Show the preview, then repeat with the token |
| `INDEX_MISSING` | Run `resolve-studio-mcp-setup` |

MIT licence. Not affiliated with Blackmagic Design. No Blackmagic files are included.
