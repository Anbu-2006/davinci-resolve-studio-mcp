# resolve-studio-mcp

Lets an AI assistant work in **DaVinci Resolve Studio 21.2**: edit, grade, caption, reframe and render. Works with any MCP client: the
Claude desktop app, Claude Code, Cursor, VS Code, Codex, Gemini CLI, and agents built with the Claude Agent SDK, OpenAI Agents SDK,
Google ADK or LangChain ([docs/CONNECT_ANY_AGENT.md](docs/CONNECT_ANY_AGENT.md)).

<!-- mcp-name: io.github.Anbu-2006/davinci-resolve-studio-mcp -->

> **Status: beta.** Almost every tool was tried on one real computer with Resolve 21.2 on Windows. Many single settings and menu items were
> not. [What works](#what-works) has the numbers. Mac and Linux were only tested without Resolve. Run the [live test](#live-test) on your
> own computer before you trust it with real work.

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
| Agent SDKs (Claude Agent SDK, OpenAI Agents SDK, Google ADK, LangChain) | code in [docs/CONNECT_ANY_AGENT.md](docs/CONNECT_ANY_AGENT.md) |
| Other apps on this computer | `resolve-studio-mcp --http 127.0.0.1:8765`, then use `http://127.0.0.1:8765/mcp` |
| Without installing | `uvx --python 3.12 --from git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp resolve-studio-mcp` |

The install flags ask first, make a backup of your settings, and keep all other servers.

**Claude Code plugin:** `/plugin marketplace add Anbu-2006/davinci-resolve-studio-mcp`, then
`/plugin install resolve-studio@resolve-studio-tools`. Use the plugin or the server, not both.

**Claude desktop extension:** build it with `python scripts/build_mcpb.py`, or download it from the CI run, and double-click it.
It shows up under Settings > Extensions.

### Using it from a Claude chat
- Use a chat **linked** to this PC (desktop app, or claude.ai with the extension connected); an unlinked chat cannot see this
  computer.
- Keep the PC awake, Claude Desktop open and Resolve Studio open with a project.
- Turn on code execution for the Skill; upload the Skill zip once in claude.ai > Customize > Skills.
- Approvals come from you: the window on the PC, or a 6-digit code on your phone (ntfy topic in the settings). The AI never
  approves itself and never types a code.
- After an MCP or Desktop update: fully quit Claude Desktop, relaunch, re-link the chat.
- Start with `start_here`; get certified on MCP_TEST, then hand it your footage. The full story is
  [docs/HANDOVER.md](docs/HANDOVER.md).

## Toolsets
The AI starts with about 40 tools and can load more when it needs them (`activate_toolset`). To load more from the start, set
`RESOLVE_STUDIO_MCP_TOOLSETS`, for example `core,edit,vision,render`, or `all`.

| Toolset | At the start | What it does |
|---|---|---|
| `core` | always | status, help, search, projects, backups, edit plans, review, any documented API call |
| `edit` | always | timelines, tracks, clips, titles, effects, subtitles |
| `media` | on demand | import, bins, clip details, markers, sync, transcription |
| `color` | on demand | nodes, CDL, LUTs, versions, groups, gallery, looks; `apply_drx_safe` (clip-level .drx, LUTs at least 33^3, nodes read back) |
| `fusion` | on demand | animation with easing, 28 ready motions, 16 recipes, node graphs, compositions, inputs, templates |
| `fairlight` | on demand | voice isolation, loudness, silence, speech; `audio_master_ffmpeg` (ducking, two-pass loudnorm, ebur128 proof) |
| `render` | on demand | formats, queue, whole renders with a check of the file |
| `vision` | on demand | pictures of the timeline and of motion (preview_animation, audit_motion, cut_review, scopes, safe_zone); `vision_inspect_frame`, `vision_beat_strip`, `vision_segment_audit`, `vision_capture_viewport`, `vision_title_bbox`, `cloud_watch` (Gemini watches a preview) |
| `photo` | on demand | Photo page albums and photos |
| `interchange` | on demand | AAF, XML, OTIO, EDL and subtitle files |
| `analysis` | on demand | speech to text, pauses, scenes, beats, loudness, faces (extra programs needed) |
| `ingest` | on demand | stock media with licences, fonts, LUTs, AI generators, downloads you have the rights for, credits |
| `overlay` | on demand | transparent motion graphics rendered outside Resolve; `render_alpha_overlay` (ProRes 4444 by one law), `insert_ograf_or_lottie` (OGraf/Lottie with an exact frame range) |
| `ui` | on demand | menus, keys, mouse, jobs inside Resolve, plus read-only background UIA tree and Windows OCR; off unless you allow it |
| `advanced` | on demand | API lookup, presets, Extras, cloud, card copies; `resolve_by_uid`, `safe_duplicate_timeline` |
| `workbench` | on demand (loaded at the start in the desktop extension) | files in the named roots (footage read-only, work, outputs), the background job worker |
| `acquire` | on demand | catalog lookup, pinned quarantine, archive/file/signature/Defender checks, data-asset install and exact uninstall |

[docs/API_COVERAGE.md](docs/API_COVERAGE.md) lists every Resolve API method and the tool that uses it.

There are 15 skills for kinds of video (`guide topic='resolve-studio'` lists them; also resources `resolve-studio://skills/...`).
There are also six resources (`resolve://status`, `resolve://project/current`, `resolve://timeline/current`, `resolve://mediapool/tree`,
`resolve://render/queue`, `resolve://docs/api`) and eight prompts (`rough_cut_from_folder`, `add_subtitles`, `color_match_shots`,
`export_for_instagram_reel`, `render_youtube_1080p`, `make_motion_title`, `review_my_animation`, `build_vertical_short`).
The manual for motion graphics is in `learn` and in the resources `resolve-studio://manual/...`.

## Extra programs (optional)
`resolve-studio-mcp-setup doctor` shows what is there. `resolve-studio-mcp-setup --install-tools` installs the analysis packages into
a Python of their own (about 2 GB, asks first), and a small search model (34 MB) that helps the AI find the right tool. Motion graphics
with transparency need Node.js and `npm install -g hyperframes`. Blender and Manim are optional.

## Examples
- "Check the Resolve status."
- "Import D:/Footage/Day1 and make a rough cut with about 4 seconds per clip."
- "Add English subtitles to this timeline."
- "Make the selected shots look like the clip under the playhead."
- "Make a 9:16 version for Reels and render it."

## Pro upgrade (0.5.0)
- **Watchdogs on every Resolve call:** taken timeline names never reach Resolve (`NAME_TAKEN` with a free `name_v2`), existing bins
  are reused, `Timeline.Export` never replaces a file without `overwrite=true`, trims stay clear of their neighbours (`WOULD_OVERLAP`),
  live title boxes are blocked on 21.2.x, fonts are checked first, Fusion node adds are locked and one undo step. `guide topic='quirks'`
  lists each one and whether it was measured here or reported.
- **Unique ids:** handles use `GetTimelineFromUniqueId` / `GetItemsByUniqueIds` when the API file and the running Resolve have them;
  `capabilities query='api flags'` shows which newer methods this Resolve has.
- **Active vision, OGraf/Lottie, alpha overlays, mastering, safe DRX:** the tools named in the table above. Every picture also comes
  as numbers and a file path (`return_base64=false` for apps that cannot show pictures).
- **Languages:** the same for every language: one caption gate, no language blocked or treated specially.
- Proof: unit tests for every rule; the live run in MCP_TEST on 21.2.1.7 is in [docs/LIVE_TEST_REPORT_PRO.md](docs/LIVE_TEST_REPORT_PRO.md).

## New in 0.4.1, and what is proven

Live means: tried on DaVinci Resolve Studio 21.2.0.6 on Windows, in the project MCP_TEST, on 2026-12-05 and 06, with a read-back,
a frame difference or a loudness measurement.

| What | Proof | Not proven yet |
|---|---|---|
| Every one of 173 editor features has a live status ([COVERAGE_MATRIX](docs/COVERAGE_MATRIX.md)) | reached 107 (api 69, fusion 30, outside 5, file 3), ui_only 18, person_only 8, broken 0 | 40 not tested, each with its reason |
| `planar_track`: Fusion's PlanarTracker from a script | live: 95 keys for 95 frames, read back | |
| `edit_fusion op=set_polyline`: points of masks and tracker patterns | live: mask points read back, frame difference 15.9 | paint strokes: only by a script so far, no tool |
| `master_audio`: a finished file to -14 LUFS and -1 dBTP | live on the user's clip: -24.9 to -14.3 LUFS, true peak -1.5 | |
| Tamil subtitles from Resolve (`analyze_timeline extended_languages=true`) | live: 24 subtitles | their text is poor (words repeat in loops) |
| `capabilities()` names the live status of each tool (`coverage`) | a test keeps search and matrix in step | |

## New in 0.4.0, and what is proven

Live means: tried on DaVinci Resolve Studio 21.2.0.6 on Windows, in the project MCP_TEST, on 2026-12-04, with pictures or read back.

| What | Proof | Not proven yet |
|---|---|---|
| Work sessions: one approval for a whole job | live 11 of 11 | |
| `place_title`: exact track, start and length; nothing else moves | live 7 of 7 | |
| A pop-in title with overshoot | live in 6 calls (0.3.0: 14), V1 unchanged, overshoot measured | from Claude chat (part D of the chat test) |
| `animate` (28 motions), `set_keys`, `fusion_build` and the other graph tools | live 22 of 22 and 16 of 16, curves read back | |
| 16 recipes A to P (`run_recipe`) | live 16 of 16 | trackers H and I: the nodes are made; tracking needs a person |
| Eyes: `preview_animation`, `audit_motion`, `cut_review`, `scopes`, `safe_zone`, `compare`, `audio_view`, test renders | live 13 of 13 | a title's box is not measured by default: that Fusion render crashed Resolve 21.2 |
| Search for motion questions (45 held out) | right first 0.80, first five 0.98 (with the search model) | goals met, right first only just; words only 0.78 and 0.91 |
| Stock with licences, the ledger, fonts, LUTs, templates, credits, the licence check of the final render | live 12 of 12 | an import from Pexels (no key on the test PC); the AI generators (none installed) |
| Next to Blackmagic's server | live 6 of 6 | |
| The test in Claude chat (docs/CHAT_ACCEPTANCE_TEST.md) | in Claude Code: A to F and I pass, G read back (status table in that file) | the Claude desktop app and cloud: parts A to J by a person; G's screen look; J |
| 12 editing jobs by a real AI (`tests/evals/real_ai.py`) | 10 jobs, 1 run each: 0 of 10 pass; in 6 every animation check passes but more calls than the limit ([EVAL_REPORT](docs/EVAL_REPORT.md)) | 3 runs each; jobs 10 and 12 (no footage); captions (Tamil, no good offline model) |

## What works
<!-- made by tools/catalog/readme.py -->
Tried on a real DaVinci Resolve Studio 21.2.1.7, 2026-12-04.

| What | In all | Worked | Failed | Not tried |
|---|---|---|---|---|
| This server's tools | 113 | 111 tried | | 2 |
| Checks of these tools | 217 | 215 | 2 | 0 |
| Effects | 1993 | 1025 | 1 | 967 |
| Transitions | 67 | 67 | 0 | 0 |
| Titles | 134 | 134 | 0 | 0 |
| Generators | 187 | 44 | 0 | 143 |
| Fusion tools | 536 | 536 | 0 | 0 |
| Render codecs | 343 | 301 | 32 | 10 |
| Keyboard commands (can be given a key) | 506 | 504 | 2 | 0 |
| API methods (only calls that change something are logged; Resolve took them) | 539 | 107 | 0 | 432 |

| Way to do it | Best way for | Live checks passed | Failed |
|---|---|---|---|
| Scripts of Resolve | 4628 | 1 | 0 |
| Built from several scripts |  | 1 | 0 |
| Fusion | 14232 | 3 | 0 |
| Files (grades, LUTs, macros) | 143 | 4 | 0 |
| Keys | 536 | 3 | 0 |
| Menus | 921 | 2 | 0 |
| Mouse and screen |  | 2 | 0 |
| Signed job inside Resolve |  | 1 | 0 |
| Programs outside Resolve |  | 7 | 0 |
| Blackmagic's own AI server (not passed on) | 17 |  |  |
| No way: do it by hand | 4206 |  |  |

"Best way for" counts entries of the catalog. Most of the Fusion ones are single settings of Fusion tools. A way does not mean that each entry was tried.

Details: [COVERAGE](docs/COVERAGE.md), [LIVE_TEST_REPORT](docs/LIVE_TEST_REPORT.md).
<!-- end -->

`capabilities` finds the right tool, effect, command or setting, and `guide` opens its help page.
Every Resolve feature has a card in `data/cards`: 173 cards, each with its routes in ladder order, why a better route is not there,
the last live result, whether chat can do it, and words for a person at the PC or on a phone. `routes` shows the ladder and one
card; `perform_read` plans a feature's climb and `perform_write` does it; a way that fails halfway is undone first. The cards are
the source for `feature_routes.json`, and capabilities, guide/learn and routes read the same cards; CI fails if they disagree.
`docs/COVERAGE_CARDS.md` is the per-feature, per-rung matrix (P/F/-/H) generated from the cards.

How often the search finds the right tool, and how thirty editing jobs went: [docs/EVAL_REPORT.md](docs/EVAL_REPORT.md).

## What Resolve does not allow
Scripts cannot build color nodes, use the mixer, change most plugin settings or run trackers. Some of this works with keys, menus or the
mouse, if you turn them on. Those ways are slower and break more easily: panels move, and other windows can come in front. The AI is told
about these limits (`guide` topic `quirks`).

## Safety
- **Plan first.** A change does nothing at first. It returns a plan and a token. The token works once, for five minutes, and only
  for exactly that plan. If the timeline changed meanwhile, it is refused.
- **Named timeline.** A change must name its timeline. The server never edits "whatever is open".
- **Allow-list.** Only projects in `RESOLVE_STUDIO_MCP_PROJECTS` can be changed. An empty list allows no change.
- **Catalog on every install.** `build_catalog` builds the searchable list of every effect, transition, title, generator, keyboard command, menu item, Fusion tool and manual heading of your own Resolve (reads only, about a minute, into the data folder); `capabilities` then finds them with their route. `action=status` says what is in it. Menu items need a menu walk (Resolve in front, with your approval); the manual needs `pip install resolve-studio-mcp[catalog]`.
- **Self-test.** `self_test` runs the whole live test (every tool through a real MCP client) in an allowed project as one background job and answers with counts and every failure; `docs/FULL_TEST_PROMPT.md` is a one-chat test that starts with it. On any install (no checkout needed), `docs/ACCESS_REPORT_PROMPT.md` has the AI check what it can reach, see and change, and write a report.
- **Backup and snapshots.** The project is saved and copied before the first change. Each timeline gets a snapshot before each
  change. `timeline_versions` shows what changed and can bring an old state back as a new timeline.
- **New timeline for whole edits.** `edit_plan` always builds a new timeline and leaves yours alone.
- **Known problems.** Calls that are known to lose work are refused until you accept it.
- **Read back.** Each answer says `verified`, `silent_failure` (Resolve said yes but nothing changed), `contradiction`,
  `mismatch` or `unverifiable`.
- **Files.** Written only to the server's folders and the ones you allow.
- **Off unless you turn it on:** Fusion scripts, jobs inside Resolve, menus, keys and mouse, starting Resolve, and the network.
- **You approve, not the AI.** A work session, a final render and the three checkpoints of `edit_job` ask you in the app, or in a small
  window on the computer. What the AI writes never counts. No answer in 120 seconds means no.
- **Licences.** Every downloaded or installed file goes into a ledger. A commercial final render is refused while a file that forbids it is
  on the timeline.
- **One writer.** If another program changes the timeline or a Fusion composition after a plan, the change is refused
  ([docs/COEXIST.md](docs/COEXIST.md)).

One thing to know: the AI sends the token itself. Your AI app should show you each tool call, so read the plan before you allow it.

## Settings
| Variable | Meaning | Default |
|---|---|---|
| `RESOLVE_STUDIO_MCP_PROJECTS` | projects that may be changed, separated by commas; `*` = all; a pattern such as `RSMCP_*` lets the AI make and use its own new projects | none |
| `RESOLVE_STUDIO_MCP_TOOLSETS` | see above | core,edit |
| `RESOLVE_STUDIO_MCP_READONLY` | `1` removes every tool that changes something | off |
| `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT` | `1` offers `run_fusion_script`, `run_inside`, and Manim in `external_render` | off |
| `RESOLVE_STUDIO_MCP_ENABLE_UI` | `1` offers `menu`, `keyboard_command`, `ui_look`, `ui_locate`, `ui_screen` (Windows) | off |
| `RESOLVE_STUDIO_MCP_ALLOW_LAUNCH` | `1` offers `start_resolve` | off |
| `RESOLVE_STUDIO_MCP_ENABLE_NETWORK` | `1` offers `fetch_media` and `stock`, and lets speech models be downloaded | off |
| `RESOLVE_STUDIO_MCP_ALLOW_CLOUD_UPLOAD` | `1` (with ENABLE_NETWORK and a key): `cloud_watch` may send a short preview video to Google Gemini, after your agreement per file | off |
| `RESOLVE_STUDIO_MCP_GEMINI_API_KEY` | Your own Gemini API key for `cloud_watch` (or `GEMINI_API_KEY`); sent only in a header to Google | empty |
| `RESOLVE_STUDIO_MCP_GEMINI_MODEL` | Gemini model for `cloud_watch` | `gemini-flash-latest` |
| `RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK` | `1` offers `ui_look`, pictures of Resolve's window, without keys and clicks | off |
| `RESOLVE_STUDIO_MCP_BACKGROUND_UI` | `1` offers `ui_read` (UIA tree and Windows OCR of a panel) and named-control `ui_act_write action=click`, without focus or cursor movement. UIA patterns and typing stay locked until separately proven | off |
| `RESOLVE_STUDIO_MCP_BACKGROUND_UI_PROVEN` | internal only: `1` also enables UIA invoke/toggle/value and typed background input. Left off in the extension until a controlled focus probe passes | off |
| `RESOLVE_STUDIO_MCP_FOREGROUND_BURST` | internal only: reserved for the future approved foreground burst route. Not built; nothing is offered | off |
| `RESOLVE_STUDIO_MCP_MIDI` | `1` permits the future MIDI Mackie route. This PC has no MIDI loopback, so nothing uses it yet | off |
| `RESOLVE_STUDIO_MCP_ENABLE_DIAG` | `1` offers `slow_echo`, a test of how long your app waits | off |
| `RESOLVE_STUDIO_MCP_CLIENT_GATE` | `1`: Claude Code asks you before every final render, work session, install, script, UI action and deletion (`anthropic/requiresUserInteraction`) | off |
| `RESOLVE_STUDIO_MCP_FUSION_BOXES` | `1`: safe_zone, audit_motion and preview_animation measure a title's box with a Fusion render. That render crashed Resolve 21.2 once a title was a lower third on a 9:16 timeline; save first | off |
| `RESOLVE_STUDIO_MCP_LOAD_ALL` | `1` loads every tool at the start | off |
| `RESOLVE_STUDIO_MCP_GEMINI_KEY`, `..._GEMINI_OK` | only both together send a small preview to Google Gemini for `gemini_watch` | none |
| `RESOLVE_STUDIO_MCP_SESSION_PROJECTS` | projects where work sessions are allowed, separated by commas | MCP_TEST |
| `RESOLVE_STUDIO_MCP_YOUTUBE_CHANNELS` | ids of your own channels, separated by commas | none |
| `RESOLVE_STUDIO_MCP_PEXELS_KEY`, `..._PIXABAY_KEY`, `..._FREESOUND_KEY`, `..._COVERR_KEY` | your own free keys for `asset_search` and `stock` | none |
| `RESOLVE_STUDIO_MCP_UNSPLASH_KEY`, `..._UNSPLASH_OK` | only both together offer Unsplash photos; you pick each one | none |
| `RESOLVE_STUDIO_MCP_FREESOUND_CLIENT_ID` | for original files from Freesound (`asset_login`) | none |
| `RESOLVE_STUDIO_MCP_TOOLS_VENV` | Python with the analysis packages | in the data folder |
| `RESOLVE_STUDIO_MCP_FFMPEG_SKILL` | folder of [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill), optional | none |
| `RESOLVE_STUDIO_MCP_BLENDER` | blender.exe, if it is not in the usual place | none |
| `RESOLVE_STUDIO_MCP_OUTPUT_DIR` | renders, exports, stills | Documents/resolve-studio-mcp |
| `RESOLVE_STUDIO_MCP_ALLOWED_DIRS` | more folders to write to, separated by `;` | none |
| `RESOLVE_STUDIO_MCP_ROOT_FOOTAGE` | your footage folders (read-only to the AI), separated by `;` | none |
| `RESOLVE_STUDIO_MCP_ROOT_WORK` | the work root (proxies, transcripts, plans, test media) | `Documents/resolve-studio-mcp/work` |
| `RESOLVE_STUDIO_MCP_ROOT_DELIVERY` | a delivery folder (for example your OneDrive): copies only, never overwritten | none |
| `RESOLVE_STUDIO_MCP_APPROVAL_NTFY_TOPIC` | your private ntfy.sh topic: approval codes reach your phone (only a 6-digit code and a short action name are sent) | none (approve in the window on the PC) |
| `RESOLVE_STUDIO_MCP_ALLOW_REAL_PROJECT_EDITS` | `1` = edits in your own projects without asking each work session (a .drp backup and a timeline copy are always made first) | off |
| `RESOLVE_STUDIO_MCP_ALLOW_RENDERS` | `1` = renders without asking (never overwriting) | off |
| `RESOLVE_STUDIO_MCP_MAX_RENDER_MINUTES` | the longest render allowed without asking | 10 |
| `RESOLVE_STUDIO_MCP_AUTO_APPROVE_DATA_ASSETS` | `1` = data-only catalog assets (LUTs, fonts, templates) install without asking; code always asks | off |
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
| `UNKNOWN_TOOL` | Load the toolset with `activate_toolset` |
| `NOT_APPROVED` | The user said no. Change it as they want, and ask again |
| `WAITING_APPROVAL` | The person must approve first (the window on the PC, or the 6-digit code on their phone); then repeat the same call |
| `GATE_FAILED` | A guard stopped it: fix what its report lists (bad caption lines, size, frame rate, an uncut timeline) |
| `CONFIRMATION_REQUIRED` | Show the plan, then repeat with dry_run=false and the token |
| `TOKEN_INVALID` | The token was used or is too old: make a new plan |
| `PLAN_MISMATCH` | The request or the timeline changed: make a new plan |
| `SESSION_ENDED` | Start a new work session with begin_work_session, or make the change with a dry run |
| `TIMELINE_REQUIRED` | Name the timeline by its handle |
| `WRONG_TIMELINE` | Use the timeline that holds these clips |
| `TRAP` | Known problem: go on only if you accept it |
| `DEPENDENCY_MISSING` | Install the program named in the answer |
| `LICENSE_BLOCKED` | Use other material, or record a licence that allows it |
| `RATE_LIMITED` | A provider's limit is reached: wait, or use the files you have |
| `PROJECT_NOT_ALLOWED` | Add the project to the allow-list |
| `READONLY` | Read-only mode is on |
| `FEATURE_DISABLED` | Turn the feature on with its variable |
| `PATH_NOT_ALLOWED` | Use an allowed folder |
| `BACKUP_FAILED` | Save the project under a proper name |
| `CALL_FAILED` | Check the arguments and the state of Resolve |
| `KNOWN_CRASH` | Do this step by hand |
| `UI_NOT_FOREGROUND` | Bring Resolve to the front |
| `WINDOW_MINIMISED` | Restore Resolve's window; it may stay behind others |
| `INDEX_MISSING` | Install Resolve Studio 21.1 or newer |
| `INTERNAL` | Report it with the log file |
| `NAME_TAKEN` | A timeline has that name: use the free name in the answer |
| `FILE_EXISTS` | Pass overwrite=true, or choose another path |
| `WOULD_OVERLAP` | The trim would run into the next or previous clip |
| `FONT_MISSING` | The font is not installed in Windows: use a close match |

## Live test
Make an empty project named `MCP_TEST`, open it, get the source code, and run:

```
python scripts/integration_test.py                    # looks only
python scripts/integration_test.py --write --render   # also changes MCP_TEST and renders a short file
python scripts/integration_test.py --write --render --screen --network   # also keys, menus, mouse, and one download
python scripts/live_tasks.py                          # thirty editing jobs
```

They refuse to run in any other project. The first one writes `LIVE_TEST_REPORT.md`. Leave the computer alone while `--screen` runs.

## For developers
`pip install -e .[dev]`, then `pytest` and `ruff check .`. No Resolve needed. For the Phase 10 background UI/OCR/MIDI stack use
`uv pip install --require-hashes -r requirements-ui.lock` (the approved versions are in `docs/plans/DEPENDENCY_CARDS_10.md`). See
[AGENTS.md](AGENTS.md) and [docs/DESIGN.md](docs/DESIGN.md).

Licences of everything that is used: [LICENSING.md](LICENSING.md).

MIT licence. Independent project, not made by Blackmagic Design, and it contains no Blackmagic files.
