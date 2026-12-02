# resolve-studio-mcp

Lets an AI assistant work in **DaVinci Resolve Studio 21.2**: edit, grade, caption, reframe and render. Works with the Claude desktop
app, Claude Code, Cursor, VS Code, Codex and Gemini CLI.

> **Status: beta.** Tested with a fake Resolve only. It has not been checked on a live Resolve yet. Run the
> [live test](#live-test) on your own computer before you trust it with real work.

## What you need
- DaVinci Resolve **Studio** 21 (the free edition cannot be controlled from outside)
- In Resolve: Preferences > System > General > *External scripting using* = **Local**
- 64-bit Python 3.10, 3.11 or 3.12, or [uv](https://docs.astral.sh/uv/), which gets Python by itself

## Install
Setting it up with an AI? Give it [INSTALL_FOR_AI.md](INSTALL_FOR_AI.md).

```
uv tool install --python 3.12 git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp
resolve-studio-mcp-setup --projects "MCP_TEST"
```

The setup program checks this computer, says `READY` or what to fix, and prints ready-to-paste settings for every AI app.
It changes nothing unless you add an install flag.

| AI app | How to connect |
|---|---|
| Claude desktop app | `resolve-studio-mcp-setup --projects "MCP_TEST" --install-claude-desktop`, or double-click the `.mcpb` file |
| Claude Code | `resolve-studio-mcp-setup --projects "MCP_TEST" --install-claude-code`, or the plugin (below) |
| Cursor, VS Code, Codex, Gemini CLI | paste what `resolve-studio-mcp-setup` prints |
| Other apps on this computer | `resolve-studio-mcp --http 127.0.0.1:8765`, then use `http://127.0.0.1:8765/mcp` |
| Without installing | `uvx --python 3.12 --from git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp resolve-studio-mcp` |

The install flags ask first, make a backup of your settings, and keep all other servers.

**Claude Code plugin:** `/plugin marketplace add Anbu-2006/davinci-resolve-studio-mcp`, then
`/plugin install resolve-studio@resolve-studio-tools`. Use the plugin or the server, not both.

**Claude desktop extension:** build it with `python scripts/build_mcpb.py`, or download it from the CI run, and double-click it.
It shows up under Settings > Extensions.

## Toolsets
Choose with `RESOLVE_STUDIO_MCP_TOOLSETS`. Fewer tools leave the AI more room to think.

| Toolset | On by default | What it does |
|---|---|---|
| `core` | always | status, help, pages, projects, settings, backups |
| `media` | yes | import, bins, clip details, markers, sync, transcription |
| `edit` | yes | timelines, tracks, clips, titles, effects, subtitles, AAF/XML/OTIO |
| `color` | yes | nodes, CDL, LUTs, versions, groups, gallery |
| `render` | yes | formats, queue, whole renders with a check of the file |
| `vision` | no | pictures of the viewer, so the AI can see its work |
| `fusion` | no | compositions, tools, inputs, keyframes, templates |
| `fairlight` | no | voice isolation, loudness, silence, speech |
| `photo` | no | Photo page albums and photos |
| `advanced` | no | API lookup, presets, Extras, cloud, card copies |

`vision` is worth adding. `all` turns on everything. [docs/API_COVERAGE.md](docs/API_COVERAGE.md) lists every Resolve API method and
the tool that uses it.

There are also six resources (`resolve://status`, `resolve://project/current`, `resolve://timeline/current`, `resolve://mediapool/tree`,
`resolve://render/queue`, `resolve://docs/api`) and five prompts (`rough_cut_from_folder`, `add_subtitles`, `color_match_shots`,
`export_for_instagram_reel`, `render_youtube_1080p`).

## Examples
- "Check the Resolve status."
- "Import D:/Footage/Day1 and make a rough cut with about 4 seconds per clip."
- "Add English subtitles to this timeline."
- "Make the selected shots look like the clip under the playhead."
- "Make a 9:16 version for Reels and render it."

## What Resolve does not allow
Scripts cannot use the razor, insert or overwrite edits, build color nodes, move wheels or curves, use the mixer, change most plugin
settings, draw Magic Mask strokes or run trackers. The AI is told about these limits (`guide` topic `quirks`).

## Safety
- **Allow-list.** Only projects in `RESOLVE_STUDIO_MCP_PROJECTS` can be changed. An empty list allows no change.
- **Backup.** Before the first change, the project is saved and copied to `%LOCALAPPDATA%\resolve-studio-mcp\backups`.
  If that fails, nothing is changed.
- **Confirm.** Deleting, overwriting and uploading return a preview first and need `confirm=true`.
- **Read back.** Each answer says `verified`, `silent_failure` (Resolve said yes but nothing changed), `mismatch` or `unverifiable`.
- **Files.** Written only to the server's folders and the ones you allow.
- **Off unless you turn it on:** raw API calls, Fusion scripts, keyboard commands, starting Resolve.

One thing to know: `confirm=true` is set by the AI. Your AI app should show you each tool call, so read it before you allow it.

## Settings
| Variable | Meaning | Default |
|---|---|---|
| `RESOLVE_STUDIO_MCP_PROJECTS` | projects that may be changed, separated by commas; `*` = all | none |
| `RESOLVE_STUDIO_MCP_TOOLSETS` | see above | core,media,edit,color,render |
| `RESOLVE_STUDIO_MCP_READONLY` | `1` removes every tool that changes something | off |
| `RESOLVE_STUDIO_MCP_ALLOW_RAW` | `1` offers `api_call` | off |
| `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT` | `1` offers `run_fusion_script` | off |
| `RESOLVE_STUDIO_MCP_ENABLE_UI` | `1` offers `keyboard_command` (Windows) | off |
| `RESOLVE_STUDIO_MCP_ALLOW_LAUNCH` | `1` offers `start_resolve` | off |
| `RESOLVE_STUDIO_MCP_OUTPUT_DIR` | renders, exports, stills | Documents/resolve-studio-mcp |
| `RESOLVE_STUDIO_MCP_ALLOWED_DIRS` | more folders to write to, separated by `;` | none |
| `RESOLVE_STUDIO_MCP_DATA_DIR` | backups, logs, index | %LOCALAPPDATA%/resolve-studio-mcp |
| `RESOLVE_STUDIO_MCP_CALL_TIMEOUT` | seconds per call | 30 |
| `RESOLVE_STUDIO_MCP_UI_RATE` | key presses per second | 2 |

## Error codes
Every error has a code, a message and a one-sentence fix.

| Code | What to do |
|---|---|
| `RESOLVE_NOT_RUNNING` | Start Resolve Studio and open a project |
| `SCRIPTING_UNAVAILABLE` | Set external scripting to Local and restart Resolve |
| `NOT_STUDIO` | Use Resolve Studio |
| `LIBRARY_NOT_FOUND` | Install Resolve Studio, or set RESOLVE_SCRIPT_LIB |
| `PYTHON_ABI` | Use 64-bit Python 3.10 to 3.12 |
| `RESOLVE_BUSY` | Wait, or close a dialog in Resolve |
| `TIMEOUT` | Close a dialog in Resolve and try again |
| `NOT_SUPPORTED_IN_THIS_VERSION` | Update Resolve, or use another tool |
| `NO_PROJECT` | Open a project |
| `NO_TIMELINE` | Open a timeline |
| `NOT_FOUND` | List again and use an exact name or handle |
| `AMBIGUOUS` | Use the handle, several objects have this name |
| `HANDLE_STALE` | The object is gone, list again |
| `BAD_ARGUMENTS` | Correct the arguments |
| `UNKNOWN_TOOL` | Turn on the toolset |
| `CONFIRMATION_REQUIRED` | Show the preview, then use confirm=true |
| `PROJECT_NOT_ALLOWED` | Add the project to the allow-list |
| `READONLY` | Read-only mode is on |
| `FEATURE_DISABLED` | Turn the feature on with its variable |
| `PATH_NOT_ALLOWED` | Use an allowed folder |
| `BACKUP_FAILED` | Save the project under a proper name |
| `CALL_FAILED` | Check the arguments and the state of Resolve |
| `KNOWN_CRASH` | Do this step by hand |
| `UI_NOT_FOREGROUND` | Bring Resolve to the front |
| `INDEX_MISSING` | Install Resolve Studio 21.1 or newer |
| `INTERNAL` | Report it with the log file |

## Live test
Make an empty project named `MCP_TEST`, open it, get the source code, and run:

```
python scripts/integration_test.py                    # looks only
python scripts/integration_test.py --write --render   # also changes MCP_TEST and renders a short file
```

It refuses to run in any other project and writes `LIVE_TEST_REPORT.md`.

## For developers
`pip install -e .[dev]`, then `pytest` and `ruff check .`. No Resolve needed. See [AGENTS.md](AGENTS.md) and [docs/DESIGN.md](docs/DESIGN.md).

MIT licence. Independent project, not made by Blackmagic Design, and it contains no Blackmagic files.
