# DESIGN — `resolve-studio` MCP server for DaVinci Resolve Studio 21.x

Status: **draft for approval** (Phase 5). Nothing below is built yet except `indexer.py`.
Evidence base: `INSTALL_MAP.md`, `REA_CONTROL_SURFACES.md`, `CAPABILITY_MAP.md`, `WEB_RESEARCH.md`, and earlier
static/live findings recorded in `BUILD_STATE.md`.

## 1. Goals and non-goals
**Goals.** Let any MCP-capable AI plan and carry out complex edits in DaVinci Resolve Studio using as much of Resolve
as is reachable (routes A–K), safely, with every write verified. One package, one install command per client.

**Non-goals.** No patching, injection, hooking, memory access or licence handling. No network listeners, no telemetry,
no update checks. No redistribution of Blackmagic files: everything Resolve-specific (stubs, docs, effect lists, the
Fusion registry, the keyboard catalog) is read **from the user's own installation** at install/start time.
No proxy to Resolve's native MCP: it reaches nothing beyond the public API (REA_CONTROL_SURFACES §3).

## 2. Package
- Name `resolve-studio-mcp`, import package `resolve_studio_mcp`, server name **`resolve-studio`**, licence MIT.
- Python `>=3.10,<3.13` (3.13+ allowed with a warning: Resolve's `fusionscript` ABI is lowest-risk on 3.10–3.12).
- Runtime dependency: `mcp>=1.30,<2` only. Optional extras: `[ui]` = `pywinauto` (Windows UI Automation, opt-in);
  `[dev]` = `pytest`, `ruff`.
- Transport: stdio only.
- Entry points: `resolve-studio-mcp` (server), `resolve-studio-mcp-setup` (installer/configurator),
  `resolve-studio-mcp-livetest` (live test harness for a licensed Studio).
- Install: `uvx --python 3.12 --from git+https://github.com/<owner>/resolve-studio-mcp resolve-studio-mcp` or
  `pip install git+https://github.com/<owner>/resolve-studio-mcp`.

## 3. Architecture
```
MCP client ──stdio──> server.py (FastMCP tools/resources/prompts)
                         │
                         ├─ safety.py      risk policy, confirm tokens, project allowlist, path allowlist, audit log
                         ├─ validation.py  method/arg checks against the capability index
                         ├─ handles.py     stable object ids, revalidation, re-resolution
                         ├─ serialize.py   Resolve values -> compact JSON (objects -> handles), pagination, images
                         ├─ index.py       load/refresh capability index (indexer.py + live introspection)
                         ├─ connection.py  locate + load fusionscript, ONE worker thread, watchdog, reconnect
                         ├─ routes/        fusion.py, effects.py, grade.py, files.py, render.py, ui.py (opt-in)
                         └─ workflows/     rough_cut, markers, titles, captions, multicam, audio, ai_ops, reformat
```

### 3.1 Connection (`connection.py`)
- **Detection** (Windows / macOS / Linux, documented default paths, env overrides `RESOLVE_SCRIPT_API`,
  `RESOLVE_SCRIPT_LIB`, `RESOLVE_STUDIO_MCP_APP_DIR`): find `fusionscript` and load it with
  `importlib.machinery.ExtensionFileLoader` (the same mechanism Blackmagic's `DaVinciResolveScript.py` uses; we do not
  copy that file), then `scriptapp("Resolve")`.
- **One worker thread** owns every Resolve call (the scripting bridge is not thread-safe). Tool handlers submit
  closures and wait on a future.
- **Watchdog**: per-call timeout (`RESOLVE_STUDIO_MCP_CALL_TIMEOUT`, default 30 s; long operations are async, §6).
  A timed-out call cannot be aborted inside the C bridge, so the worker is flagged `busy`; new calls fail fast with
  `RESOLVE_BUSY` until it returns. `status` reports the stuck call.
- **Reconnect**: before each call, a cheap liveness probe (`GetVersionString`) at most every 5 s; on failure,
  re-`scriptapp` once, then report. Handles are re-validated (§3.3).
- **Clear errors** (code + one-line fix):
  `RESOLVE_NOT_RUNNING` (no process) · `SCRIPTING_UNAVAILABLE` (process running, `scriptapp` returns None → "Free
  edition (external scripting is Studio-only since 21.1) or Preferences > System > General > External scripting using ≠
  Local") · `NOT_STUDIO` (product name lacks "Studio") · `PYTHON_ABI` (3.13+ and bridge failed) · `RESOLVE_BUSY`.
- **Never launches Resolve** (lesson from earlier testing: auto-launch surprised users). Opt-in
  `RESOLVE_STUDIO_MCP_ALLOW_LAUNCH=1` enables `status(action="launch")` only.

### 3.2 Capability index (`indexer.py` + `index.py`)
- Built by `resolve-studio-mcp-setup` and on first start, stored in the user cache
  (`%LOCALAPPDATA%\resolve-studio-mcp`, `~/Library/Caches/resolve-studio-mcp`, `~/.cache/resolve-studio-mcp`).
- Rebuilt when the stub hash or the live `GetVersionString` changes.
- Static layer (already implemented): 530 methods with signature, doc, `added_in`, `studio_only`, `needs_extras`,
  `risk` (safe/write/destructive), async status pairs; 65 TypedDicts; Fusion tools/controls from the Fusion Tool
  Reference; typed Fusion + UIManager stubs from the local native-MCP archive (if present); file-route READMEs.
- Live layer (first connect, cached per version): `dir()` of each reachable object type diffed against the stub
  (**route B**: undocumented methods are recorded but callable only with `RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED=1`);
  `GetEffectsList("video"/"audio"/"photo")` (route D ids); Fusion tool registry (`fusion.GetRegList`) and per-tool
  inputs on demand (route C); render formats/codecs/presets; Fairlight presets; keyboard catalog parsed from
  `ExportKeyboardPreset` into a temp file (route J).
- The capability map (`data/capability_map.json`, our own data) links ~100 features to routes and tools.

### 3.3 Object handles (`handles.py`)
- Handles are short strings: `resolve`, `pm`, `project`, `pool`, `storage`, `gallery`, `tl:<uid>`, `ti:<uid>`,
  `mpi:<uid>`, `fld:<uid>`, `graph:<owner>:<layer>`, `fx:<owner>:<n>`, `comp:<owner>:<n>`, `album:<n>`, `still:<album>:<n>`.
- Stable where Resolve offers `GetUniqueId` (Timeline, TimelineItem, MediaPoolItem, Folder, Project); ephemeral
  otherwise, with a *locator* recipe (owner handle + accessor + args) so they can be rebuilt.
- **Revalidation before use**: cheap getter; if the object is stale (e.g. after `ApplyGradeFromDRX`, which invalidates
  the `Graph`), re-resolve from the locator; if that fails → `HANDLE_STALE` with the locator in the error.

### 3.4 Results (`serialize.py`)
- Compact JSON envelope: `{"ok": true, "result": ..., "handles": {...}, "verify": {...}, "warnings": [...]}` /
  `{"ok": false, "error": {"code", "message", "fix", "retryable"}}`.
- Resolve objects become handles; lists paginate (`limit`, `cursor`, `total`); large strings truncate with a marker;
  image results (frame exports, thumbnails) are written to the output folder and returned as MCP image content
  (downscaled) plus the path.

## 4. Tools (26, plus 1 opt-in)
Descriptions teach the loop **plan → `capabilities` → `api_describe` → dry-run → execute → verify (read-back +
`export_frame`)**.

### Core (18)
| Tool | Purpose |
|---|---|
| `status` | Connection, product/version/edition, current project/page/timeline, enabled flags, busy state, index age. |
| `capabilities` | Search features/methods/Fusion tools/effects/commands by keyword; returns the best route, the tool to use, edition, risk. |
| `api_describe` | Class / method / TypedDict / Fusion tool / effect detail: signature, doc, `added_in`, risk, live availability. |
| `call` | Call any documented method on a handle. Validated (exists, arg count/types, TypedDict keys), risk-gated, auto read-back for `SetX` with a matching `GetX` → `verify` = `verified` / `SILENT_FAILURE` / `unverifiable`. |
| `batch` | Many calls in one round trip; `$n` references to earlier results; `stop_on_error`; one confirm token covers a destructive batch; auto project backup first. |
| `state_snapshot` | Project/timelines/tracks/items/markers/media-pool tree summary; sections + pagination. |
| `find` | Find clips, timeline items, timelines, markers, stills by name / property / time range; returns handles. |
| `fusion_catalog` | Fusion tool list/search and per-tool controls (index + live registry). |
| `fusion_call` | Structured comp operations on an item comp or the Fusion page comp: add/delete/connect tools, set/get inputs, keyframes, expressions, read-back. No code execution. |
| `effects` | Route D: list available effects, add to item, list on item, enable/disable, reorder, set parameters through `Effect.GetFusionComp()`, remove (destructive). |
| `grade` | Node graph read, CDL set/read (`GetCDL`), LUT set, node label/colour/enable, DRX apply, auto colour, copy grades, versions, grab/export stills. |
| `import_assets` | Media, subtitles (SRT), timelines (OTIO/FCPXML/EDL/AAF/DRT/XML/ADL), DRX/stills, LUT/DCTL (into a namespaced `resolve-studio-mcp` sub-folder + refresh), Fusion macros/templates, Fusion comps. |
| `render_and_verify` | Build a job (preset/format/codec/range/target dir), dry-run preview, start (confirm token), poll, verify the file (exists, size, duration/frames via ffprobe if available). |
| `export_frame` | Timeline/item/clip `ExportFrame`, `ExportThumbnails`, current-frame still; returns image content for vision checks. |
| `project_backup` | Export the current project to `.drp` in the backup folder; list backups; restore is destructive (token). |
| `command` | Route J/K, **off unless `RESOLVE_STUDIO_MCP_ENABLE_UI=1`**: list catalog, run a shortcut, UIA tree dump/invoke (extra `[ui]`). |
| `async_jobs` | Status of long Resolve operations started by any tool (transcription, scene cuts, smart reframe, quick export) via the 21.1.1 `Get…Status` pairs. |
| `guide` | Returns recipes/quirks/route guide as text (mirrors the resources for clients without resource support). |

### Workflow (8) — each has `dry_run` (default true), read-back and `verify`
| Tool | Does |
|---|---|
| `rough_cut` | Build a new timeline from a cut list (clip, in, out, track) or transcript selections; never edits the source timeline. |
| `markers_bulk` | Add/update/delete markers on timeline/items/clips from a list; colour/name/note/custom data. |
| `titles` | Text+ titles (Fusion title template or Text+ tool in a comp) at given times, with style controls. |
| `captions` | Auto-captions (`CreateSubtitlesFromAudio`, Studio) or SRT import; read back caption text/timing. |
| `multicam` | Create multicam clip, auto-align, SmartSwitch, flatten (21.1 APIs). |
| `audio_cleanup` | Voice isolation (track/item), normalize levels, analyse levels, ripple-delete silence (21.1.2). |
| `ai_ops` | Transcribe, scene-cut detection, smart reframe, audio classification, IntelliSearch/slate (Extras checked first); async with status polling. |
| `social_reformat` | Duplicate timeline → custom resolution (e.g. 1080×1920) → smart reframe items → optional render. |

### Opt-in
| Tool | Gate |
|---|---|
| `script` | Registered only when `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1`. Runs Python in the server process with `resolve` bound. Clearly labelled unrestricted. |

## 5. Resources and prompts
- Resources: `resolve-studio://capability-map`, `://route-guide`, `://recipes/{name}`, `://quirks`, `://index/stats`,
  `://fusion/tool/{id}`, `://api/{Class.Method}`.
- Prompts: `rough_cut`, `color_pass`, `reformat_9x16`, `captions`, `music_sync`, `cleanup` — each a checklist that walks
  the plan → dry-run → execute → verify loop with the right tools.
- Quirks shipped as our own data (attributing facts first published by samuelgursky/davinci-resolve-mcp, MIT):
  `DuplicateTimeline` moves the current-timeline pointer; `StartRendering` may return False with a Ready job; render
  "Complete" must be verified on disk; no-arg `GetProperty()` returns False on 21.2 → use `GetProperties()`; centred
  transitions need handles; Fusion comp edits must be proven by a rendered/exported frame; `ApplyGradeFromDRX`
  invalidates the `Graph` object; timeline settings need `useCustomSettings=1`.

## 6. Long operations
Transcription, scene cuts, smart reframe, subtitles, slate analysis and quick export are non-blocking in 21.1.1+.
Tools start them, return a `job_id`, and `async_jobs` polls the matching `Get…Status`; renders poll
`GetRenderJobStatus`. The worker thread is never blocked waiting.

## 7. Safety model
| Gate | Rule |
|---|---|
| Risk classes | From the index: `safe` runs; `write` needs the project allowlist; `destructive` needs a confirm token. |
| Confirm token | First call returns a **preview** (what, where, blast radius, backup plan) + token (HMAC over method/args/targets, TTL 300 s, single use). |
| Project allowlist | `RESOLVE_STUDIO_MCP_PROJECTS="MCP_TEST,Promo"`: writes/destructive only when the current project is listed; unset → allowed everywhere with a warning in `status`. |
| Auto backup | Before any destructive call or batch: `.drp` export of the current project to the backup folder (skipped only with an explicit `backup=false` + token). |
| Code execution | None, unless `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1`. |
| UI routes | Off unless `RESOLVE_STUDIO_MCP_ENABLE_UI=1`; act only when the foreground window belongs to the Resolve process (checked immediately before each key event); rate-limited (default 2 events/s); never type text into other windows; Escape-only abort. |
| Undocumented methods | Callable only with `RESOLVE_STUDIO_MCP_ALLOW_UNDOCUMENTED=1`. |
| Files | Writes only under allowed folders (`RESOLVE_STUDIO_MCP_ALLOWED_DIRS`; default `<Documents>/resolve-studio-mcp` and the system temp dir); LUT/DCTL/macro installs only into a namespaced sub-folder; reads unrestricted (media must be importable). |
| Network | No listeners, no outbound calls. |
| Audit | JSONL audit log (tool, method, handles, risk, token id, result, duration) in the cache folder. |
| Launch | Never launches/quits Resolve unless `ALLOW_LAUNCH=1`; `Quit` is always destructive. |

## 8. Performance
Targets on a local machine: `status` p95 < 50 ms, simple `call` p95 < 100 ms, 20-call `batch` p95 < 500 ms.
Measured live by the harness (p50/p95 over 50 runs) and offline against the fake Resolve; reported in
`LIVE_TEST_REPORT.md`.

## 9. Setup (`resolve-studio-mcp-setup`)
Detect OS → Resolve install + file version → Python version → (if Resolve is running) product name/edition via the API →
remind "Preferences > System > General > External scripting using = Local" → build the index → print the client
config for Claude Code (`claude mcp add-json resolve-studio … --scope user`), Claude Desktop, Cursor, VS Code, Codex →
**ask before writing any config**, back up each file it edits.

## 10. Testing
- **Offline (CI)**: a fake Resolve generated from a *synthetic* stub authored for the tests (no Blackmagic text),
  with stateful behaviour for projects, timelines, items, markers, settings, properties, render jobs and Fusion comps
  (so read-back and SILENT_FAILURE detection are exercised). Covers every tool, validation, handles, batch `$refs`,
  confirm tokens, allowlists, path rules, the watchdog (a fake call that sleeps past the timeout), reconnect,
  pagination. `pytest` + `ruff` must pass. If a real index exists locally, an extra suite checks it (skipped in CI).
- **Live (licensed Studio only)**: `resolve-studio-mcp-livetest --project <TEST_PROJECT>` refuses to run unless that
  project is the current one, exports a `.drp` backup first, generates test media with ffmpeg (or takes paths), then
  runs groups: G0 precheck · G1 every safe method reachable with no required args · G2 route proofs A–I (J/K only with
  `--ui`) · G3 every write method with a read-back pair · G4 end-to-end edit (import, rough cut, markers, title, effect,
  LUT+CDL, captions, 2 s render verified with ffprobe + frame export) · G5 AI ops (`--ai`) · G6 latency. Output:
  `LIVE_TEST_REPORT.md` + `live_results.json`, counts computed by the harness; optional cleanup of only what it created
  (`--cleanup`, asks first).

## 11. Repository layout
```
pyproject.toml  README.md  AGENTS.md  llms.txt  CHANGELOG.md  LICENSE  NOTICE  SECURITY.md  .gitignore
.github/workflows/ci.yml
src/resolve_studio_mcp/  __init__ server connection handles validation serialize safety index indexer
                         routes/{fusion,effects,grade,files,render,ui}.py  workflows/*.py  setup_cli.py
                         livetest.py  data/{capability_map.json,quirks.json,recipes/*.md}
tests/  fixtures/synthetic_stub.pyi  fake_resolve.py  test_*.py
docs/   DESIGN.md CAPABILITY_MAP.md INSTALL_MAP.md REA_CONTROL_SURFACES.md WEB_RESEARCH.md BUILD_STATE.md
examples/  client configs, cut-list/marker CSV samples
scripts/  dev helpers (no machine paths)
```

## 12. Open questions for approval
1. Tool count: 18 core + 8 workflow + 1 opt-in = 27 tools. OK, or merge `guide` into resources only?
2. Allowlist default when `RESOLVE_STUDIO_MCP_PROJECTS` is unset: allow everywhere with a warning (proposed), or
   refuse all writes until it is set?
3. `script` tool: keep as opt-in, or drop entirely?
4. Live harness default project name: `RSMCP_LIVETEST` (proposed).
