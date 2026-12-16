# Changelog
## 0.5.0 (in progress)
- Tool surface changed (1 tools: vision_capture_viewport): vision_capture_viewport: the description names the background capture exactly
- Tool surface changed (3 tools: manage_timeline, ui_look, vision_capture_viewport): ui_look and vision_capture_viewport read Resolve's own window in the background while the person keeps other windows in front (measured live); manage_timeline says the original stays open after a duplicate
- Tool surface changed (2 tools: files_change, media_tool): files_change append_text adds sections to a report without overwriting; media_tool volume_curve builds a volume curve into a copy of a sound file (Resolve's scripts cannot write volume keyframes)
- Tool surface changed (1 tools: build_catalog): build_catalog: the catalog builder ships with the server, so every install can build its keys, menus and effects
- build_catalog (workbench): the catalog builder moved from tools/catalog into the package (resolve_studio_mcp.catalogkit), so every install, not only the source checkout, builds the catalog of its own Resolve as a background job; the old script names stay as the same modules. A build without pypdf or without a menu walk keeps what an earlier build found and says what it skipped. Proved live on 21.2.1.7: 24683 entries, 0 problems, 14 s.
- Seeing Resolve while the person works in other windows (GAP 86): ui_look and vision_capture_viewport read Resolve's own window
  in the background (PrintWindow) instead of refusing; measured live with other windows in front. start_here says what the
  certification level really gates (GAP 88); write_text makes a new folder (GAP 89); manage_timeline's description is right
  about which timeline stays open after a duplicate (GAP 90). Research: reports/Seeing Resolve in the background.md.
- From a real Claude Desktop test (rebuilding a CapCut edit in Resolve, GAP 79-85): a change Resolve applies a moment later
  (clip speed) is read again for up to a second before it is called silent_failure; a plan's timeline CDL goes on every placed
  clip instead of being skipped without a word; files_change append_text adds to a report; import_media names HDR (HLG/PQ)
  files with the measured fix; media_tool volume_curve builds a volume curve into a copy of a sound file (Resolve's scripts
  cannot write volume keyframes). Feature cards: colour management (clip input colour space) and mix automation (volume curve).
- One writer, taken at the first change: the writer lock is no longer taken when a server starts but by the first one that
  changes something (a dry run counts); another server gets READONLY naming the process that holds it and takes over when that
  process is gone. Found live: Claude Desktop on Windows starts two copies of the server, the second came up read-only with 70
  tools, and the chat talked to it, so it could never edit. Every server now lists every tool; status shows settings.writer.
- build_catalog status answers while Resolve is closed (it reads only files; found on the installed server: it said
  RESOLVE_NOT_RUNNING); build still says Resolve is closed. docs/ACCESS_REPORT_PROMPT.md: a one-chat report of what the AI
  can reach, see and change, for any install (self_test needs the checkout).
- docs/CONNECT_ANY_AGENT.md: clients that read the tool list only once (many SDK adapters) start the server with
  RESOLVE_STUDIO_MCP_TOOLSETS=all, so every tool is there from the first call. The installed wheel's catalog builder was tried in
  a clean environment without the source checkout (it built and wrote only into its own data folder).
- Tests: the work-session helper repeats a waiting approval for up to a minute instead of 10 quick tries (GitHub run 49443556677
  failed once on windows-3.10 when the stand-in window answered late). Pillow: grey pixels are read with tobytes, not getdata,
  which Pillow 14 removes (no more DeprecationWarning in pictures.compare and the SSIM check). color_dctl's search phrase
  "power window" was nearly a held-out search question ("draw a power window") and made the search score look better than it
  is (test_search leak check); it is now "window correction". color_dctl still comes second for "draw a power window".
- Generated files brought up to date: the README table (it lagged the 21.2.1.7 catalog) and the colour cards and COVERAGE_CARDS (color_dctl routes had been written into feature_routes.json by hand).
- Tool surface changed (1 tools: color_dctl): color_dctl: curves, RGB mixer, qualifier and window corrections as a generated DCTL
- color_dctl (color): curves, RGB mixer, HSL qualifier corrections and static power windows, which Resolve's scripts
  cannot set, written as a DCTL from numbers only (dctl.py), installed into Resolve's LUT folder after the user's yes and put on
  a node. Live on 21.2.1.7: all four kinds changed the picture; a window changed it exactly where it was placed. Quirk
  validate-dctl-shallow: Resolve's ValidateDCTL accepts broken code, so the picture before and after is the proof.
- Live self-test on Resolve 21.2.1.7 (2026-12-15), seven runs: from 169 checks over 93 tools to 287 passed over 169 tools; what is
  left is two Resolve quirks (insert audio at the playhead, photo render settings), approvals that only the person gives, and
  jobs that wait for free memory by design. Fixes found by it (GAP 70-75): run_recipe takes the timeline; planar_track refuses
  titles and generators (it ended Resolve); Fusion tools accept the fc: handle as comp; gather_clips makes a new target bin; the
  live test counts approvals as NEEDS_PERSON and missing optional programs as N/A; scripts/live_more.py covers the rest of the
  tools. Catalog: New Features Guide headings ("AI CineFocus") link to their effects; an older build's menu walk and live sweep
  stand in for a new build with their true build named. Two measured quirks: h264-preview-out-of-memory, planar-track-title-crash.
- Tool surface changed (2 tools: gather_clips, run_recipe): run_recipe takes the timeline handle (a Fusion comp lives on a timeline); gather_clips makes a missing target bin
- self_test (workbench): the whole live test (scripts/integration_test.py with live_pro and live_rest) as one background job in the
  open allowed project, through a second server copy with its own data folder; answers with counts, every failure, what was not
  tried, and the report path. RESOLVE_STUDIO_MCP_PROJECTS accepts patterns ('MCP_TEST,RSMCP_*': the AI may make its own RSMCP_
  projects, the person's stay closed). docs/FULL_TEST_PROMPT.md is now a one-chat test for any client (the seven-chat version
  is gone). Tool surface changed (1 tool: self_test).
- Resolve 21.2.1 follow-up (access audit, 2026-12-15): Get/SetLeftOffset and Get/SetRightOffset now fail on titles, generators,
  Fusion and adjustment clips, so timeline_edit ripple_trim and the roll route trim those with SetStart/SetEnd (the shorter clip
  first), and set_item refuses trim_start/trim_end on them with a pointer to start_edge/end_edge; media clips keep their handles.
  capabilities: after a Resolve update the catalog of the same major version stands in (each hit names its build), so keyboard
  commands, menu items and effects no longer vanish from the search. The index dates a method by changelog bullets that name its
  own class (Folder.SetName is 21.2.1, not 20.2); index format 6.
- Tool surface changed (3 tools: arrange_items, manage_media, render_jobs): Resolve 21.2.1 API: manage_media rename_bin (Folder.SetName), arrange_items decompose (DecomposeInPlace), render_jobs workstations/set_workstation (remote rendering)
- Live run in MCP_TEST on 21.2.1.7 (integration_test.py --write --render + live_pro.py): ROI frames, beat strip, unique-id lookup,
  safe copy with a taken name (_v2, no dialog), ffmpeg master and segment audit passed; OGraf and ProRes 4444 placement passed after
  GAP 65-68 (media storage import, OGraf 'Geometry' renders, taken spot refused first, encode checks every frame); review no longer
  declares an output schema it cannot keep next to pictures (GAP 69: the official MCP client rejected it).
- Pro upgrade M4: docs/CONNECT_ANY_AGENT.md (Claude Agent SDK, OpenAI Agents SDK, Google ADK, LangChain, ChatGPT; pictures and video
  per client); README and llms.txt name every MCP client; 10 new quirks in guide topic='quirks' (each says measured or reported);
  insert_ograf_or_lottie refuses a Lottie .json and any Geometry import (quirk lottie-json-is-geometry, measured on 21.2.0.6);
  the desktop extension gets 'Let Gemini watch previews' and the Gemini key; scripts/live_pro.py adds the pro checks to
  integration_test.py --write --render. Repository: unused research and build-preview documents removed (archived outside).
- Tool surface changed (4 tools: apply_drx_safe, audio_master_ffmpeg, insert_ograf_or_lottie, render_alpha_overlay): pro upgrade M3: insert_ograf_or_lottie, render_alpha_overlay, audio_master_ffmpeg, apply_drx_safe
- Pro upgrade M3: insert_ograf_or_lottie (EBU OGraf v1 checked by Resolve's own rules: non-real-time, goToTime and
  setActionsSchedule, at most 20 properties, no internet, no video or audio; Lottie; .drfx and folders packed to .ograf; imported into a
  reused bin and placed with an exact frame range, read back), render_alpha_overlay (HyperFrames, Remotion, Manim, Blender on Windows
  itself, then ProRes 4444 by one law: prores_ks yuva444p10le, 16-bit alpha, qscale 9, vendor ap10, checked for real transparency;
  WebM VP9 and ProRes 422/HQ refused), audio_master_ffmpeg (voice high-pass, music ducked by the voice, amix normalize=0, two-pass
  loudnorm, ebur128 proof, 48 kHz stereo WAV) and apply_drx_safe (clip-level ApplyGradeFromDRX on all layers, LUTs at least 33^3,
  GetNodeEnabled and GetCDL read back). external_render uses the same ProRes law.
- Tool surface changed (2 tools: vision_inspect_frame, vision_segment_audit): pro upgrade M2: wording of vision_inspect_frame and vision_segment_audit
- Tool surface changed (6 tools: cloud_watch, vision_beat_strip, vision_capture_viewport, vision_inspect_frame, vision_segment_audit, vision_title_bbox): pro upgrade M2: six vision tools (vision_inspect_frame, vision_beat_strip, vision_segment_audit, vision_capture_viewport, vision_title_bbox, cloud_watch)
- Pro upgrade M2 (active vision, toolset vision): vision_inspect_frame (ExportFrame with ROI/size/quality; Rec.709 legal range, black
  frame, SSIM, platform safe-zone guides on a copy), vision_beat_strip (up to 48 labelled frames via ExportThumbnails, else stitched),
  vision_segment_audit (3-30 s preview render; LUFS, true peak, black, frozen, constant frame rate, pan strobing), vision_capture_viewport
  (dxcam DXGI / Windows Graphics Capture of Resolve's own front window, never GDI; optional extra [capture], card 14), vision_title_bbox
  (offline Pillow/FreeType title box against the safe zones) and cloud_watch (Google Gemini watches a short preview; off until the person
  sets ALLOW_CLOUD_UPLOAD, ENABLE_NETWORK and their key, and agrees per file). Every picture also comes as numbers and a file path;
  return_base64=false leaves the picture out for apps that cannot show one. No OpenCV: Pillow and ffmpeg only.
- Tool surface changed (2 tools: analyze_timeline, transcribe): universal languages: analyze_timeline and transcribe name no language specially
- Languages are universal: no language is blocked or treated specially. Subtitles in every language go through one caption gate;
  machine captions in every language are marked for the person's proofreading; only English may use the smaller Whisper model.
- Pro upgrade M1 (Resolve 21.2.1 watchdogs): every Resolve call is checked first: a taken timeline name is never sent to Resolve
  (NAME_TAKEN with a free 'name_v2'), a bin that exists is reused, Timeline.Export never replaces a file without overwrite=true,
  SetStart/SetEnd stay clear of the neighbours (WOULD_OVERLAP), live title boxes on 21.2.x are blocked, fonts are checked against the Windows font folders. Copies of timelines carry their metadata (read back). Handles use
  GetTimelineFromUniqueId/GetItemsByUniqueIds when the API file and the running Resolve have them; capabilities shows these flags.
- Tool surface changed (4 tools: interchange, resolve_by_uid, safe_duplicate_timeline, set_item): pro upgrade M1: resolve_by_uid and safe_duplicate_timeline (advanced); set_item start_edge/end_edge with the neighbour check; interchange overwrite; capabilities shows the 21.2.1 API flags
- Titles, text and generators go in when Resolve is on the Color page: there the playhead stops one frame short of the end, so the
  insert now opens the Edit page and tries once more instead of failing with "the playhead did not move" (GAP #64).
- A closed Resolve is reported as RESOLVE_NOT_RUNNING even without the API file; background jobs no longer wait forever on macOS
  (free memory from vm_stat; MemAvailable on Linux); the test suite passes on machines without Resolve or ffprobe.
- Certification: `certify start` names a lower level that is still missing; each trial of the new-timeline task must make its
  own timeline (the graded one is removed), and a new run clears the exam's own leftover timelines.
- Course and certification: task setup finds video clips in every bin (it read only the root bin, so a scratch project with
  bins could never be certified); an empty MCP_TEST gets generated colour bars once; a graded exam task removes its own timeline.
- Desktop extension manifest: the settings `max_render_minutes` and `call_timeout` now have the description the MCPB schema
  requires (found by the official `mcpb validate` 2.1.2); a test checks every setting.
- Tool surface changed (13 tools: acquire_fetch, asset_import, asset_login, asset_preview, asset_search, fetch_media, gemini_watch, start_resolve, stock, tutorial_read, tutorial_search, ui_act_write, ui_read): The tool lint and lock now cover every registered tool, including the network, launch and background-UI tools behind switches that are off by default
- Test runs (`evals/chatsim/run.py`, `evals/run.py`) default to the cheap `haiku` model; `RSMCP_TEST_MODEL` or `--model`
  changes it, and `--model default` uses the account's own default model.
- Tool surface changed (1 tools: jobs): Keep jobs available for read-only inspection and polling while guarding cancel and retry
- Package builder supports a new candidate path and byte-for-byte source verification without replacing existing archives.
- Test media includes a dedicated generated fixture for the filename-injection smoke case; it is not part of the default media set.
- Resolve 21.2.1: use the project-library API with a legacy database fallback, preserve project settings on timeline import and
  snapshot restore, and size generated edit-plan titles with the new end-frame API. Direct calls that can overwrite clips, switch a
  library, or route a render remotely require confirmation.
- Tool surface changed (1 tools: resolve_app): Require opt-in and one-time user approval for Resolve startup, including the older
  `start_resolve` route. Refuse disabled restart before attempting to save or quit.
- Confine technique card reads and writes, storyboard keyframes, and recursive footage inputs to their approved storage or media directories.
- Score smoke tests on tool evidence and return a failing exit code when a selected case fails.
- Tool surface changed (1 tools: slow_echo): Add an opt-in background mode to the slow_echo diagnostic for smoke verification
- More card executors for `perform_write`: in/out marks to a duration marker through the API, constant speed with GetSpeed
  read-back, and a roll between adjacent clips with both edges read back. These are fake-tested; live proof is queued.
- Tool surface changed (1 tools: certify): Phase 12.1: L3-L5 exam levels
- Phase 12.1/12.5 (offline part): certification now has L3 (zoom and a Fusion TextPlus), L4 (speed, timeline resolution, CDL) and
  L5 (marker/zoom/saturation finish, and a new 1080x1920 timeline with 2 clips and a title) tasks, all graded on Resolve's state;
  `docs/CHAT_ACCEPTANCE_TEST.md` is the stage-B hand-over test with the stage-A record table and pass rules.
- Phase 11.1 coverage: `tools/catalog/coverage.py` generates `docs/COVERAGE_CARDS.md` from the cards (one row per feature, one
  column per rung, P/F/-/H, live proofs); a CI check fails if the document disagrees with the cards or any route claims a live
  pass without a proof in coverage.json. 133 of 173 features have a live pass or a checked hand-off; 40 are still untested.
- Phase 10 background hands: `ui_read` (UIA tree/find and Windows OCR of a panel) live-proven with no focus or cursor change;
  `ui_act_write` offers a named-control PostMessage click, live-proven on DIM with focus/cursor/input unchanged. UIA
  invoke/toggle/value and typing are locked because a UIA toggle stole focus in the controlled probe. Approved
  pywinauto/comtypes/pywin32/six, WinRT OCR and mido/python-rtmidi installed from `requirements-ui.lock` (no admin or driver).
  No MIDI loopback on this PC; foreground burst and teach mode are not built.
- Tool surface changed (5 tools: acquire_find, acquire_install, acquire_status, acquire_uninstall, activate_toolset): Phase 9 safe outside assets (acquire toolset)
- Tool surface changed (4 tools: perform, perform_read, perform_write, routes): Phase 8 feature cards and the route ladder
- Tool surface changed (2 tools: perform_read, perform_write; routes changed): Phase 8 feature cards and route ladder: 173 cards
  (chat_ok/why, ladder order with reasons, phone hand-off words, live status), generated feature_routes.json and `tools/catalog/
  cards.py --check` in CI; perform_read plans a climb and perform_write obeys it; capabilities, guide/learn, routes and the edit file
  use the same cards; 159 gap-feature retrieval questions, 30 % held out. `perform` stays as the old advanced alias; `review` moved
  to analysis so the default set remains 40 tools. Live on 21.2.0.6: 173/173 read plans, blade/close-gaps/ripple writer routes
  verified on generated media, markers hand-off checked (docs/LIVE_PHASE8.md).
- Tool surface changed (5 tools: acquire_find, acquire_status, acquire_fetch, acquire_install, acquire_uninstall): Phase 9 safe
  outside assets: allow-listed sources, pinned catalog items, quarantine job, archive/file/signature/Defender inspection, licence
  classes, approval broker, data-asset install with backup and rollback ledger, exact uninstall. Only data kinds install in this
  build; code/plugins and the UAC admin helper are refused or wait for a live item.
- Tool surface changed (2 tools: certify, course): Phase H.3/H.4/H.7: course and certify (hidden randomised exam, graded in Resolve, the L2 gate with require_certification), errors that teach (what, next, learn)
- Tool surface changed (1 tools: techniques): H.5 knowledge pipeline: techniques approve (the person) and signed cards; forged and stale cards are not served
- Tool surface changed (2 tools: handover, learn): Phase H.2/H.6/H.8: learn levels 1-3 and the hand-over pages, the claude.ai Skill zip, handover (checklist, skill_zip, limits, report_gap)
- Tool surface changed (2 tools: memory, start_here): Phase H.1/H.5: start_here (rules, limits, map, certification, memory, ONE next call; its text is the server instructions) and memory (user and project, on this PC)
- Tool surface changed (1 tools: techniques): Phase 7: tutorial_search, tutorial_read (network gated, nothing kept), techniques (own-words cards, replays, trusted after 3)
- Tool surface changed (2 tools: plan_edit, quality_gate): Phase 6: plan_edit (any depth, per-beat template, storyboard, first edit file) and quality_gate (one gate table, budget counted on the timeline, pacing band, evidence-only done)
- Tool surface changed (2 tools: critique_edit, understand_footage): 5.6 style profiles: understand_footage action=style; critique_edit style_profile
- Tool surface changed (1 tools: critique_edit): Phase 5.9 critique_edit: output-blind rubric, hard checks, craft scores with evidence, weakest moments, verdict
- Tool surface changed (1 tools: understand_footage): Phase 5.1 understand_footage: footage as text (shot records, cached by file hash) as a worker job
- Tool surface changed (2 tools: agent_view, resolve_app): Phase 4.4 agent view for the person; resolve_app action=restore (no focus)
- Tool surface changed (4 tools: live_eyes, screen_now, watch, what_changed): Phase 4 live eyes: background pictures of Resolve's window (screen_now, what_changed, live_eyes, watch)
- Tool surface changed (1 tools: edit_file): Phase 3: edit_file (the edit file: schema, validate, plan, apply only what changed, export, preview)
- **Phase H, the hand-over kit (offline part)**: `start_here` (rules, chat limits, a toolset map, the certification level, memory,
  open jobs and approvals, ONE next call; its text IS the server instructions), `learn` levels 1-3 with new pages (approach,
  chat limits, approvals, troubleshooting, Resolve basics per page), `course` (graded exercises on MCP_TEST; the chat's
  preflight), `certify` (30 hidden randomised tasks per level, 3 trials each, graded in Resolve; pass^3 >= 85 %, overclaims
  <= 5 %; records per server version, reported model and date), the L2 gate on work sessions in the person's projects (setting
  `require_certification`, default on), `memory` (user and project, on this PC, 90-day expiry, no secrets), signed technique
  cards (the person approves; HMAC; forged and stale cards are not served), errors that teach (`what`, `next`, `learn` next to
  the old fields), the claude.ai Skill zip (`python -m resolve_studio_mcp.skillzip`, from the server's own texts) and `handover`
  (checklist, skill_zip, limits, report_gap). `client_diag` moved to the advanced toolset (the default set stays at 40).
- **Phase 7, teach and learn (offline part)**: the editor's contract (12 lines, each naming its check; one source in
  `contract.py`, copied into the server instructions, `learn topic=contract` and the router skill, a test keeps them equal);
  12 curriculum skills (`craft-*`, modules 1-12, each with a checklist, validator loop, recipe ids and an eval brief on generated
  media); playbooks per video type (`data/playbooks/*.yaml`, `learn topic=playbook-<id>`, incl. the interior walkthrough
  Reel); platform specs with a source URL and verified_on date for every value and a 90-day staleness check; the Blackmagic
  training index (links only, `learn topic=training`); `tutorial_search` and `tutorial_read` (network gated, metadata and
  captions only, nothing kept) and `techniques` (own-words cards with credit, replays, trusted after 3 on this build).
- **Phase 6, the planner and the gates**: `plan_edit` (quick, standard, pro, agency) turns a footage report into story beats with
  the full per-beat template (shots and durations, cut type, on-screen text checked against the safe area, motion, SFX, music
  action, grade, caption state; "none" only with a reason; Murch trade-offs named), every effect with why, route and check, a
  storyboard picture and a first edit file. `quality_gate`: one gate table with evidence ids (format, captions with Tamil
  proofreading, length, plan implemented, beat template, motion, cuts, safe areas, loudness, licence, the depth's feature budget
  COUNTED ON THE TIMELINE, pacing band from a reference or the genre playbook, the critic with at least one real revision);
  "done" only with the full evidence pack. Data: `platform_specs.yaml`, `playbooks/budgets.yaml`, `playbooks/pacing.yaml` (bands
  marked "proposal"). Each edit-file apply is kept in a short history.
- The handle table is bounded (4,096 entries): long sessions no longer keep every object they listed (found by the soak).
- The journal keeps one database connection and truncates its write-ahead log; the audit file rotates at 10 MB (soak).
- The audit log is written under a lock (threads could mix two lines), and `audit` skips a damaged line instead of failing.
- **Phase 5 (no new models yet)**: `understand_footage` (a worker job: facts, rotation, HDR, shots with source timecodes,
  black/frozen/silent parts, loudness, exposure and sharpness per keyframe, contact sheets, shot records `shot_record.v1`,
  scenes, a report of a few KB; cached by file hash), `critique_edit` (an output-blind rubric saved with its hash; hard checks:
  format and black bars, length, captions, a checked render; craft scores with evidence: pacing, hook, titles, motion, grade,
  sound; the three weakest moments; "done" only with every hard check passed and a checked render), and the licence avoid-list
  check (`python -m resolve_studio_mcp.licencecheck`, also a CI test). Model-based understanding waits for the dependency cards
  (docs/plans/DEPENDENCY_CARDS_5.md).
- **Phase 4, live eyes**: `screen_now`, `what_changed`, `live_eyes` (start, stop, events as text, one strip picture) and `watch`
  (steps the playhead, one timed grid with a motion summary, the playhead put back). Pictures of Resolve's OWN window, taken in
  the background with PrintWindow: Resolve is never brought to the front, no key, no click, the cursor never moves. A minimised
  window answers `WINDOW_MINIMISED`; `resolve_app action=restore` brings it back without the focus (the person approves). A
  black capture is reported, never guessed. All of them are off until the setting "Allow pictures of Resolve's window". The
  picture's file path is in the text. `agent_view`: a small click-through window for the person (never takes the focus) with
  Resolve's picture, the AI's cursor and a frame (amber = working, blue = waiting for the person).
- **Phase 3, the edit file**: `edit_file` (YAML or JSON -> edit plan; validate with line numbers, plan, apply only what changed,
  export round trip, one preview picture); stable ids in a small file per timeline; the unlicensed-song rule (private renders
  plus a version without it).
- **Phase W, the workbench (W.3-W.9)**: typed media recipes (12 YAML manifests, ffmpeg pinned by sha256, `-n` never overwrites),
  `transcribe` (a compute ladder by free VRAM; Tamil never gets a smaller model), the catalog-only package manager (hash pins,
  quarantine, a Windows Defender scan, a ledger, adopting an existing model copy after a hash check, a hash-locked tools Python),
  `deliver`, `workbench_status`, `stop_all` (the kill switch: read-only on every call, survives a restart, trips by itself after 5
  refusals in 2 minutes or under 5 GB free disk), `audit`, the **approval broker** (bound to one action digest, single use, 5
  minutes, never blocks: `WAITING_APPROVAL`, then the AI repeats the same call; channels: the PC window and a 6-digit code to the
  person's ntfy topic; no approve action for the AI), staged `helpers` (allow-list scan, sha-locked, approved by the person),
  `resolve_app` (start or restart Resolve, class 4). The old blocking approval windows (work sessions, briefs, imports, final
  renders) now go through the broker. Standing permission `allow_renders` (with `max_render_minutes`) lets short renders pass
  without a question; uploads are always asked. The chat simulator's scratch-only test approver exists only in the repo
  (`evals/chatsim/approver.py`, `RSMCP_CHATSIM=1`) and never in the `.mcpb` (a test checks it).
- Results with several pictures now send ONE composite picture (R35), with the count and order in the text.
- The extension asks for the roots, the standing permissions and the approval channel (each setting has a safe default).
- The soak test drops the fake's own scratch timelines, so it measures only the server's memory.
- Tool surface changed (3 tools: approvals, helpers, resolve_app): W.3-W.9: media recipes, transcribe, packages, deliver, workbench_status, stop_all, audit, approvals broker, helpers, resolve_app, extension settings
- Tool surface changed (3 tools: audit, stop_all, workbench_status): W.6 workbench_status, stop_all (kill switch, persists until the person re-arms it) and audit; every changing call is refused in read-only mode
- Tool surface changed (2 tools: deliver, media_tool): W.5 deliver tool (report, still, contact sheet, review proxy job, checksum, copy to the delivery root, open/reveal with the person's approval); review_proxy recipe
- Tool surface changed (1 tools: packages): W.4 packages tool: catalog-only installs (whisper large-v3, CUDA 12 libraries, faster-whisper) with the person's approval
- Tool surface changed (2 tools: media_tool, transcribe): W.3 typed recipes: media_tool (11 shipped recipes) and transcribe (compute ladder by free VRAM) as worker jobs
- Tool surface changed (1 tools: jobs): W.2 jobs tool (list, get, wait <= 20 s, log, cancel, retry, recent) for the detached job worker
- Tool surface changed (2 tools: files, files_change): new workbench toolset (W.1): files (read-only) and files_change (copy, move, rename, mkdir, write_text, trash; no delete, no overwrite, footage read-only)
- Tool surface changed (1 tools: planar_track): planar_track waits at most 45 s (default 20) and says when tracking still runs; status gains metrics, protocol and second_instance
- Tool surface changed (15 tools: analyze, analyze_media, analyze_timeline, audio_premix, edit_job, enhance_clips, external_render, master_audio, reframe_timeline, render_in_place, render_overlay, render_timeline, retime_media, review, watch_render): wait_seconds: at most 45, default 20 (R35: jobs wait <= 20 s, sync calls <= 45 s)
- Tool surface changed (92 tools: add_modifier, analyze, analyze_media, analyze_timeline, animate, append_clips, apply_grade, arrange_items, asset_credits, audio_premix, batch, begin_work_session, brief, bulk_set, call, clip_effects, clip_zoom, clone_media, cloud_projects, color_groups, duplicate_tool, edit_audio, edit_fusion, edit_job, edit_markers ...): every changing tool takes idempotency_key (R35); call, batch, api_describe, export_execution_report, get_grade, set_grade and fusion_templates left the default toolset (<= 40); catch-alls are destructive and open-world; status describes facts only
- **Three guards (build step 0.2)**, from what the user saw in 0.4.1: a 16:9 timeline for a Reel, uncut clips, looping subtitles.
  - *Format:* a Reels/Shorts/TikTok timeline must be 1080x1920 (or the asked size); the frame rate must be the footage's unless the
    brief's deliverable gives `fps_reason`; a clip with a rotation tag must not lie on its side; no black bars unless zoomed enough.
  - *Captions:* a line fails when over 30% of its words repeat the line before, one word comes 3+ times in a row, it is read faster
    than 20 characters per second, it needs more than 2 rows (or sits outside the safe zone), or its script is not the language's.
    `plan_parts action=captions` refuses failing captions (new `language`); `analyze_timeline op=subtitles` grades Resolve's
    subtitles right after the job (`caption_gate`, `captions_usable: false` and the way out when they fail).
  - *Uncut:* a timeline more than 20% over the longest allowed length is not "done".
  - `edit_job action=approve_final` runs the format and uncut guards on the live timeline; the plan check refuses a frame rate
    that differs from the footage without `fps_reason`. New read-only tool `check_guards` (analysis toolset) runs all of them on
    any timeline. New error code `GATE_FAILED` with the report (at most 8 problems or bad lines).
- One-time `ruff format` of the code (100 files); CI checks the format from now on (the dispatch template is excluded: the
  formatter's quotes broke its placeholders).
- **Chat limit probes (0.3):** the extension setting `enable_diag_tools` ("Allow the test tools", off) turns on `slow_echo` (now up
  to 300 s) and the new `diag_payload` (a long text past the server's own size cap, 1-4 pictures in one answer, a resource link, an
  embedded resource). A turned-off test tool names that setting, not an environment variable (chat Claude cannot set one).
  docs/PROBE_0.5.0.md holds the probe results.
- **Test media factory (1.0):** `resolve_studio_mcp.testmedia` (also `python -m resolve_studio_mcp.testmedia <set> <folder>`) makes
  seeded RSMCP_* media with ffmpeg and a manifest of the ground truth: colour bars with id and timecode; a room walkthrough with
  KITCHEN/BEDROOM/... signs, pans, known cuts and a spoken line per room; a sideways 29.97 fps HEVC 10-bit HLG clip with a rotation
  tag (like a phone); English speech with its transcript (Windows voices, local only); a click bed with a known BPM; a generated
  "song" marked unlicensed_private; a looping and a clean Tamil caption file; the recipe of the known-bad timeline (four faults).
  Tests check the manifest against ffprobe/ffmpeg measurements. The builder tests only with this (R33). A "long" set (13
  walkthroughs) feeds the long-form brief.
- **Evals (1.1-1.4):** 14 briefs on generated media (4 held out), a schema, and `evals/run.py`: a brief runs through the chat
  simulator (or Claude Code headless) and the harness checks its gates itself (check_guards on the new timeline, loudness of the
  renders, unchanged sources; later-phase gates are `not_checked`, never passed). `--server-src` runs another version's server
  (the 0.4.1 baseline). The same briefs as `claude plugin eval` cases (always `--no-publish`).
- **Production core (Phase 2, part 1):** stays on mcp 1.x (docs/adr/0001-mcp-sdk.md: 2026-07-28 clients already work).
  Default toolset 39 tools; catch-alls destructive and open-world; `toolcheck` lint + `tools.lock.json` in CI. Every changing tool
  takes `idempotency_key` (a retry answers again without acting twice; SQLite journal). Waits at most 45 s (default 20). Content
  from projects and media is cleaned and labelled as data (`content_note`, R25). One picture per result, never next to
  structuredContent. A second server on the same PC runs read-only and status says so; status shows per-tool metrics.
  docs/SECURITY_OWASP.md: one row per OWASP MCP item with its control and test.
- **Workbench (Phase W, part 1):** named roots set only by the person (footage read-only, work, outputs, scratch, delivery) and ONE
  path validator (paths.py) for every file tool: no UNC or device paths, no streams, no reserved names, no trailing dots, no escapes,
  realpath(strict) + commonpath, never through links, junctions or hard links, never overwrite. New tools `files` (list, search,
  tree, info, probe, read_text) and `files_change` (copy, move, rename, mkdir, write_text, trash; no delete). A detached job worker
  (worker.py, docs/adr/0002-job-worker.md) owns long jobs: SQLite journal, scheduler with RAM/VRAM/disk admission, Windows Job
  Objects, keep-awake, orphan recovery, no keys in a job's environment; the `jobs` tool lists, waits (<= 20 s), reads logs (secrets
  hidden), cancels, retries, and says what already happened after a time-out (recent). Work sessions survive a restart.
- **Chat simulator (1.6):** `evals/chatsim/` - a proxy that shows Claude Code only what a chat sees (no instructions, resources,
  prompts or alwaysLoad; the chat's client; a cut at 55 s; one picture), a headless runner with only this server and tool search,
  and the smoke set.

## 0.4.1 (2026-12-06)
- **Closed early, on purpose.** 0.4.1 ends after Phase 4. The builder no longer edits videos. Moved to chat Claude (the Claude
  desktop app and cloud chats linked to the PC, which edit the user's videos through this server): the rich42 Reel, its transcript
  and its plan. What Phase 4 left in RSMCP_out/rich42 stays there, unchanged. Also not done in 0.4.1: the eval re-runs (moved to
  v0.5.0) and the chat test in the desktop app and a cloud chat.
- The tools an AI sees at the start (core and edit) are back under their size limit: the Phase 4 option `extended_languages` had
  made them 18,025 tokens (limit 18,000); shorter wording for it and for `wait_seconds`, nothing else changed.
- **Phase 0 (clean start, 2026-12-05).** MCP_TEST backed up and cleaned: 78 RSMCP timelines, 36 RSMCP folders and 3 copies of test
  footage deleted (list in RSMCP_out/cleanup_20261205.json); the user's own clips were kept. The old work session had already ended
  with its server process (sessions live in the server's memory).
- **'Original untouched: no' (real-AI eval jobs 2 and 7) settled live:** a Resolve read quirk, not a change. `GetIsTrackEnabled`
  answers False for every track of a timeline that is not open (quirk `track-enabled-not-open`). `get_timeline` now gives
  `enabled: null` with `tracks_note` for such a timeline, and the eval compares footage without that flag.
- **A dry run that only moves the view** (`manage_timeline action=switch`) answered as if it had switched, without a token, and
  nothing moved. It now returns a plan and a token like every other change (found while settling the point above).
- `docs/API_CHANGES_21x.md` (made by `tools/catalog/api_changes.py`): the 121 methods the local CHANGELOG names for 21.1 to 21.2,
  with their .pyi line; every one is already called by a tool.
- **Phase 1 (feature catalog).** `docs/FEATURE_CATALOG.md` and `data/feature_catalog.json` (made by `tools/catalog/features.py`):
  173 features an editor uses, in our own words (what it does, when a pro uses it, manual chapter), and all 24466 entries of the live
  catalog attached to them (effects 1993, Fusion tools 536 and inputs 13347, Fusion actions 199, settings 1112, keyboard 506, menus 959,
  codecs 343, presets 59, manual headings 4370 counted only). Research with sources: `docs/RESEARCH_21x_SCRIPTING.md` (thin: the
  forum blocks automated reads). The catalog build stops when pypdf is missing instead of dropping 4446 manual entries, and a renamed
  search field no longer breaks it.
- **Phase 2 (how features can be driven).** `docs/HOW_FEATURES_WORK.md` and `data/feature_routes.json` (made by
  `tools/catalog/routes.py`, which checks that every feature has a route and every named tool exists): api 96, fusion 42, person 22,
  outside 5, file 3, ui 3, info 2. Live experiments: the PlanarTracker tracks from a script (pattern by .setting, then
  SetReferenceTimeToNow and TrackToEnd: 298 keys); the point Tracker's button does nothing; mask points and paint strokes written in
  .setting files load and render; a ResolveFX as a Fusion node takes its settings (frame proof); OFX effects added on the edit page
  only switch, order and copy. Three new quirks: ofx-effect-fusioncomp-windows, render-preset-export-folder, tracker-button-no-track.
- **Phase 3 (reach test).** Every one of the 173 features has a live status with proof (`docs/COVERAGE_MATRIX.md`, data
  `coverage.json`, made by `tools/catalog/reach.py`, an MCP client that uses this server's own tools): reached 107 (api 69,
  fusion 30, outside 5, file 3), ui_only 18, person_only 8, not_tested 40 (each with its reason), broken 0. A reached row has a
  read-back and, when it can be seen or heard, a frame difference or a loudness measurement. The sweep tried the 866 new video
  effects and 14 new Fusion tools: all verified.
- **New tools.** `planar_track` (Fusion's PlanarTracker from a script: the pattern by file, then Set and Track; refuses an empty
  Track curve, which crashes Resolve). `edit_fusion op=set_polyline` (points of a mask, a tracker pattern or a paint stroke, by
  the tool's settings file). `master_audio` (a finished file to -14 LUFS and -1 dBTP: loudnorm in two passes, a limiter round when
  the peaks are far above the loudness; the picture is copied).
- **Fixed from the live tests.** A loudness target in `edit_audio normalize` now chooses a loudness mode (Resolve's default
  normalizes peaks: asked -14 LUFS, a clip came out at -21.4). `apply_grade auto_color` opens the Color page for the call (Resolve
  refuses it elsewhere). Shape points are read even when Resolve sends 'Closed' beside them.
- **capabilities() agrees with the matrix**: tracking is 'partly' (planar_track), effect settings name the Fusion-node route,
  a new task for delivery loudness; every answer carries the live status of its tool (`coverage`), and a test keeps them in step.
- Quirks: color-science-switch-freeze (Resolve froze for over 10 minutes and was restarted; nothing was saved),
  auto-color-color-page. Evidence paths in the repo start with ~ (no user name).
- **Phase 4 (rich42).** MCP_TEST was set to the clips' 30 fps (only possible with no timelines: the RSMCP test timelines were
  deleted after a backup) and to Resolve color management for the iPhone HDR clips (Rec.2100 HLG found per clip, SDR 100 working
  luminance, DaVinci tone mapping: the white wardrobes keep their detail). Found and fixed on the way: Tamil subtitles need
  `extended_languages=true` (new option of analyze_timeline; Resolve refused them without it); a job that says 'Initializing'
  without a percentage is running, not finished (it was taken as finished with 0 subtitles); `asset_credits action=record` writes a
  file the user already has into the licence ledger, with a new licence kind `unlicensed` (a song without rights: blocked for
  commercial use, a review for a private test). Resolve's own Tamil subtitles repeated words in loops, so the transcript is made with
  faster-whisper large-v3 (`ta`) as the prompt allows. docs/GAP_LOG.md lists every gap of the edit.
## 0.4.0 (2026-12-04)
- **Claude chat.** The extension for the Claude desktop app starts with the same Python as the live tests, loads all tools if you want, and
  writes to a folder you choose. `client_diag` shows what the app can do, `vision_selftest` and `confirm_selftest` find out if its AI sees pictures.
- **Approvals.** If an app cannot ask you, a window on your computer does. Clicks made by a program do not count. No answer in 120 s means no.
  The old setting that let the AI pass on your words (`RESOLVE_STUDIO_MCP_CHAT_APPROVALS`) is gone.
- **Fewer calls.** `begin_work_session` asks you once, then titles, Fusion graphics and keys need one call each on a copy of your timeline.
  `place_title` puts a title on an exact track, at an exact start, with an exact length (also longer than 5 s), and checks that no other clip moved.
  `batch` takes many steps, also all-or-nothing. `activate_toolset` loads several groups at once.
- **Right target.** Fusion compositions have handles (`fc:...`). A guess with `current` comes with a warning.
- **Animation in Fusion.** `animate` (28 ready motions with easing), `set_keys` (keys with real curve handles), `fusion_build`,
  `fusion_update`, `fusion_export_spec`, `bulk_set`, `add_modifier`, `duplicate_tool`, `save_macro`, `node_layout`. A graph that does not read
  back as written is taken back completely.
- **Eyes for motion.** `preview_animation` (frames, all moments in one picture, changes, curves), `audit_motion`, `cut_review`, `scopes`,
  `safe_zone`, `compare`, `audio_view`, `start_preview_render` and `watch_render`. One picture per answer, never larger than 2576 pixels, and a
  text that is enough without it. `ui_look` only looks, at one panel, and refuses when another window lies over Resolve.
- **A manual for motion.** `learn` reads it: the skill `motion-graphics`, easing, Fusion basics, a node cookbook and 16 recipes (A to P),
  each with its spec, timing and checks. `run_recipe` does a recipe in one call. Also as resources (`resolve-studio://manual/...`) and three
  prompts. The other skills got a motion part, and review-qa a rubric for motion.
- **Search knows motion.** For a question about animation a fixed value never comes first, and the answer names the motion tools.
- **Stock and the licence ledger.** `asset_search` (Pexels, Pixabay, Coverr, Freesound; Unsplash when switched on) gives one sheet with
  licence badges; `asset_preview`, `asset_import` (licence check, a copy Resolve reads well, bin AI Assets/<kind>/<provider>, metadata, clip
  colour by risk), `asset_login` (Freesound originals; the token stays in the Windows Credential Manager). Shared rate limits per provider.
  The ledger has one full record per file (version 2; the old list is moved over).
- **Installers.** `install_font` (Google Fonts, for this user, licence saved; Fusion sees it without a restart), `install_lut` (checks the
  .cube rows), and `install_fusion_template` now unpacks .drfx packages and refuses script files unless the user agrees.
- **Generators (optional).** `generate_asset` with Kokoro, FLUX.1 schnell, SD 3.5, Wan 2.2, ACE-Step and Lottie. Models whose licence
  forbids the use are refused. `generate_speech` takes long texts in parts of 350 characters, and a custom voice only with a consent file.
- **Delivery.** `asset_credits` writes CREDITS.txt, a licence report and Resolve's metadata CSV. A commercial final render is refused while
  a file that forbids it is on the timeline. `fetch_media` checks a video first (title, channel, licence, thumbnail), knows your own
  channels and YouTube Creative Commons, and needs a proof file for anything else.
- **Next to other Resolve servers.** `resolve-studio-mcp-setup doctor` reads (never changes) the settings of Claude Desktop and Claude Code
  and reports other Resolve servers, key clashes, this server registered twice, and whether Blackmagic's run_script_unsafe may run
  without asking. The token of a dry run now also remembers the Fusion compositions it used: changed by somebody else, the run is
  refused. See docs/COEXIST.md.
- **A final render needs your yes.** `render_timeline` asks you in the app (or in the approval window) before every new final render,
  after the licence check. What the AI writes never counts.
- **Evals with a real AI.** `tests/evals/real_ai.py` runs Claude Code without a window on 12 editing jobs with your footage, checks the
  result in Resolve, and gives you a score sheet (docs/TASTE_SCORES.md). The chat test (docs/CHAT_ACCEPTANCE_TEST.md) now has parts D to J.
  Five safety evals for 0.4.0 are in tests/test_safety_evals.py.
- `status` starts with the five most important rules. Looking at Resolve's window has its own switch (`RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK`).
- **Search first.** Rule 1 of the server now says: status, then `capabilities` with the user's words, then `state_snapshot`. A first
  model eval (Claude Haiku 5.5 through OpenRouter, 77 of 200 questions) showed that models nearly never searched while the search was rule 6.
  `tests/evals/tool_selection.py` runs through OpenRouter too (`--via openrouter`), caches the tool list and keeps the results of a run
  that a money limit stops; read-only tools count as looking around, not as the choice.
- **Motion search.** More everyday words for motion (easing names, values over N frames, logo reveals, route lines, number counters,
  mask reveals): held-out motion questions 0.800 right first, 0.978 in the first five.
- **Coverr follows its own licence of 4 Nov 2026:** commercial use is allowed (credit with a free key), each real download is counted
  as the licence asks, and Coverr clips are never used to train or test AI (the real-AI eval refuses them).
- **Claude Code can ask you first** (`RESOLVE_STUDIO_MCP_CLIENT_GATE`, off): final renders, work sessions, installs, scripts, UI control
  and deletions are marked `anthropic/requiresUserInteraction`.
- **Found by the live chat steps in Claude Code (2026-12-05) and fixed:** a final render without a range now covers the whole timeline (a
  test render had left its marks, and the final file was 5 s of 15 s), and its check compares the file's length with the job's range;
  `append_clips` compares a clip of another frame rate in timeline frames (no false mismatch); `animate pop` with `ease_name="out_back"`
  keeps the asked overshoot; `cut_review` on a timeline with one clip looks at its start and its end.
- **A crash of Resolve, found by the real-AI eval:** measuring a title's box rendered a frame in Fusion (`Output.GetValue`), and on a
  lower third of a 9:16 timeline that killed Resolve 21.2 (reproduced three times). `safe_zone`, `audit_motion` and `preview_animation`
  no longer do it unless `RESOLVE_STUDIO_MCP_FUSION_BOXES=1`; they say the box is not measured. Quirk `fusion-getvalue-crash`.
- `preview_animation` failed with INTERNAL (KeyError) on a route line: a path keyed with shapes is not a number curve. It is now left out
  of the curves and `audit_motion` lists it as `shapes_animated` (found by the real-AI eval, checked live on the same clip).
- The real-AI eval saves after every run, goes on when one run fails, checks only V1 and the audio for 'original untouched', and audits
  animation on V1 clips too (a punch-in or a route line is on the clip itself).
- **Resolve closed:** `routes` lists every route with `needs_resolve`; `list_projects(what="backups")` and `plan_parts` answer too.
- The chat test has a status table (docs/CHAT_ACCEPTANCE_TEST.md) and one message to paste (docs/CHAT_TEST_PROMPT.txt). The real-AI eval
  counts only calls of this server (not the app's own ToolSearch).
- StartUndo/EndUndo, GetToolList, Image.DataWindow and FontManager are documented in Blackmagic's Fusion 8 Scripting Guide; the notes now
  say so. A batch closes Fusion's undo groups even when Fusion itself fails in the middle.
## 0.3.0
- **More ways to work.** `timeline_edit`, `gather_clips`, `file_apply`, `grade_library`, `fusion_action`, `retime_media`, `render_in_place`,
  `external_render` (graphics with versions from pil, ffmpeg, HyperFrames, Blender or Manim).
- **Keys, menus and mouse** (Windows, off by default): `menu`, `keyboard_command`, `ui_look`, `ui_locate`, `ui_screen`, with eight recipes.
- **Signed jobs inside Resolve** (off by default): `run_inside`.
- **The next way takes over.** `perform` tries scripts, keys and menus in order and undoes a half-done try. `routes` shows what is open.
- **Log to Rec.709** LUTs for S-Log3, V-Log, LogC3, Canon Log 3 and DaVinci Intermediate, calculated from published formulas.
- Fixed: Resolve started by the server was closed together with the AI app. It now stays open.
- Fixed: importing a Fusion composition replaced the old one without asking. It now asks and keeps a copy.
- **The whole edit with checks:** `brief` and `edit_job`. The user approves the brief, the strategy and the final render, asked in the app
  itself. About 20 measured checks of a test render, at most three corrections, an honest list of what is left, and a report.
- Fixed: the test render of `review` was refused by Resolve.
- **Search:** 1115 test questions, search by example questions, and a better small model (34 MB, optional). Scores: docs/EVAL_REPORT.md.
- **Thirty editing jobs** in a real Resolve, each checked by the picture, the timeline or the file: `scripts/live_tasks.py`.
- More safety tests, and an eval with a real model that is off by default.
- Fixed: a transition was asked for in the wrong category, so even Cross Dissolve failed unless the category was given.
- Fixed: `import_media` did not find a sound file again that was in the pool already (new: `already_there`).
- **Tried live, one by one:** every effect for video and sound, transition, title, generator, Fusion tool, render codec and keyboard command.
  The README table is made from the two reports only.
- Fixed: `run_fusion_script` answered before the script had run.
- Found: Resolve 21.2 refuses the photo export settings. `render_photos action=settings` does not work.
- Fixed: adding a Fusion tool such as Loader opened a file window that blocked Resolve.
- Fixed: `status` failed while Resolve had no page open.
- Fixed: Fusion tools that Resolve has but its documentation does not list were refused.
- **A help page for every entry** (tools, tasks, effects, commands, settings, API methods): `guide(topic=<id>)`, or the resource
  `resolve-studio://cap/{id}`. All 113 tools and more than 300 other entries have a written page; the rest says that it is auto-generated.
- **Better search.** `capabilities` has filters (kinds, page, route, status), three levels of detail and pages of results.
- **Fusion expressions and modifiers:** `fusion_call`.
- The live test now covers every way to work, with pictures before and after.
## 0.2.0
- **Plan first.** Every change is a dry run. It gives a plan and a token that works once, for five minutes, for exactly that plan.
- **Named timeline.** A change names its timeline by its handle. Snapshots before each change, with a list of changes and a way back.
- **Edit plans.** `edit_plan` checks a JSON plan, builds it as a new timeline and compares the result. `review` looks at the frames.
- **Media tools.** Speech to text, pauses, filler words, scenes, beats, loudness, faces, proxies, ducking, transparent overlays.
- **Rights.** Downloads only with confirmed rights; stock media with a licence list and credits. The network is off by default.
- **Own material.** Six Fusion titles, six looks, zooms with keyframes.
- **15 skills** for kinds of video, also as MCP resources.
- About 35 tools at the start, the rest with `activate_toolset`.
- Known Resolve problems are attached to answers, or refused until they are accepted.
- Claude desktop extension, Claude Code plugin, setup and `doctor` for six AI apps, optional HTTP on this computer.
- First run on a real Resolve (21.2.0.6). It found three problems, all fixed: every placed clip was one frame short; a title cut
  the clip under it and pushed later clips back; AI apps refused the previews of four tools.
- Only part of the tools was tried. docs/LIVE_TEST_REPORT.md lists what passed and what was not tried.

Changed from 0.1.0
- An empty allow-list now allows no change.
- The free-form Fusion script tool is off unless you turn it on.
- Data moved from the old cache folder to `%LOCALAPPDATA%\resolve-studio-mcp`.
## 0.1.0
First version.
