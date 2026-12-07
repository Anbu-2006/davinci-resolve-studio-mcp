# Plan for v0.5.0 (build prompt + change order 1)

Order: 0 -> 1 -> 2 -> W -> 3 -> 4 -> 5 -> 6 -> 7 -> H -> 8 -> 9 -> 10 -> 11 -> 12 -> 13. The builder only builds the MCP; it
never edits, transcribes, plans or renders the user's videos (R33). All tests use generated media (Phase 1.0) or RSMCP_ clips.

Hours are the builder's working time, rough, with tests; long test runs (the full suite takes about 25 minutes per Python) are
included. They are estimates, not promises: each phase report gives the real number. Usage limits will spread this over weeks.

| Phase | Hours (rough) |
|---|---|
| 0 Close 0.4.1, guards, probes | 8-12 |
| 1 Test media, evals, chat simulator | 15-22 |
| 2 Production core | 30-40 |
| W Workbench, approvals | 35-45 |
| 3 Edit file | 15-20 |
| 4 Live eyes | 18-25 |
| 5 Understanding | 20-30 |
| 6 Planner and gates | 15-20 |
| 7 Curriculum and tutorials | 20-30 |
| H Hand-over kit | 25-35 |
| 8 Feature cards | 20-30 |
| 9 Outside tools | 20-30 |
| 10 Background hands | 20-30 |
| 11 Coverage, nightly | 8-12 |
| 12 Hand-over readiness | 15-25 |
| 13 Package, HANDOVER.md, end | 10-15 |
| **All** | **about 290-420** |

---

## Phase 0 - close 0.4.1, the three guards, probes
- **Goal:** 0.4.1 closed; format, caption and "uncut" guards with tests; every unknown probed or "skipped because ...".
- **Tasks:** 0.1 done (tag v0.4.1, PUBLISH.md). The one-time `ruff format` of 101 files (CI checks format). 0.0 h register
  the dev server. 0.2 a/b/c guards proven on generated media (29.97 fps vertical HLG clips with a rotation tag; a generated Tamil
  SRT with loops and a clean one). 0.3 probes: .pyi changes, keyframe family, effects + GetFusionComp, ActionManager dump,
  tracker buttons, paint/polyline/MagicMask .setting test, UIA tree, window capture, posted input, presets export, restart
  timing, effect lists, template pickup, PathMap, extras packages (list only), Defender scan, PC facts; mcp 2.x in a scratch
  venv. New setting `enable_diag_tools` (off) for the chat limit probes a-g. Write docs/PROBE_0.5.0.md.
- **Risks:** Resolve freezes or crashes during probes (R16: backup, restart, log); Windows Home = no child session and no
  Windows Sandbox (those probes are "skipped: Home edition"); capture and posted input may need packages (cards first).
- **Needs you:** draw one paint stroke on an RSMCP_ comp; build one Fairlight preset by hand; OK or no for the virtual display
  driver and loopMIDI; run the chat probes a-g from desktop chat AND a linked cloud chat (after enable_diag_tools is on).
  STOP: PROBE table + this plan.

## Phase 1 - evals first, test media factory, chat simulator
- **Goal:** measure before writing big docs; make Claude Code see exactly what a chat sees.
- **Tasks:** 1.0 `resolve_studio_mcp/testmedia/` (ffmpeg recipes only, RSMCP_ names, a manifest with the ground truth):
  colour bars with IDs and timecode, a synthetic room walkthrough with KITCHEN/BEDROOM signs, vertical 29.97 HLG with a rotation
  tag, an English TTS speech clip with a known transcript, a click/music bed (known BPM, LUFS), a generated "song" marked
  unlicensed_private, a Tamil SRT with loops, the generated bad timeline (four faults). 1.1 14 briefs on generated or
  free-licensed media (4 held out). 1.2 harness `evals/run.py` (claude -p, stream-json). 1.3 judging (gates + your 10% spot
  check; AI judge only for regression). 1.6 chat simulator: the stdio proxy (no instructions, no resources/prompts, no
  elicitation/sampling/tasks, cut at 55 s, first image only), strict MCP config, all built-in tools denied, run from an empty
  folder; the smoke set. 1.5 baselines on 0.4.1: Claude Code headless and the chat simulator.
- **Risks:** the CLI flags for denying every built-in tool and for a strict MCP config must be checked on the docs page of
  Claude Code 2.1.337; eval runs spend your Claude usage (I stop early if a run costs too much).
- **Needs you:** OK on the Phase 1 dependency cards; a 10% spot-check score of the baseline runs. STOP: briefs + baseline table.

## Phase 2 - production core (protocol, tools, reliability, security)
- **Goal:** a server that fits every client's limits, chat first, and never dies when Resolve dies.
- **Tasks:** 2.1 SDK decision (mcp 2.x or stay on 1.x with a dated reason, docs/adr/0001-mcp-sdk.md). 2.2 tool surface: chat
  profile first, default <= 40 tools, short names (<= 24 characters target), titles and annotations on 100%, split catch-all
  tools, tools.lock.json, stable refs + etag, idempotency_key on every change, cursor pages, untrusted-content envelope.
  2.3 jobs (start < 2 s, wait <= 20 s), lazy connect, worker thread per Resolve call, crash/hang watchdog, single-writer lock,
  SQLite journal (sessions, jobs, approvals, keys), JSON logs, metrics. 2.4 OWASP MCP01-10 table, each row with a test.
  2.5 fake Resolve with injected failures, Inspector --strict, conformance suite, soak (2 h fake + 1 h real MCP_TEST),
  kill/hang tests, the chat-path tests (55 s call -> job; replay with the same key acts once; never 2 images; no
  structuredContent on images). Chat simulator smoke after every server change from now on.
- **Risks:** mcp 2.x may break Python 3.10 or the desktop app (then stay on 1.x); renaming tools breaks old prompts (aliases
  for one minor version); the soak needs Resolve for 1 hour.
- **Needs you:** OK on the Phase 2 cards; type /security-review (or /code-review max), /code-review high; install the dev
  .mcpb, fully restart Claude Desktop, re-link, run docs/CHAT_SMOKE.md in desktop chat and a linked cloud chat. STOP there.

## Phase W - workbench, chat path and approvals
- **Goal:** everything the builder did with a terminal in 0.4.1, as safe tools chat Claude can use.
- **Tasks:** W.1 named roots + ONE path validator (every Windows trap: UNC, \\?\, ADS, reserved names, trailing dot, links,
  junctions, hard links, realpath strict, commonpath, never startswith); `files`, `files_change` (no delete, trash only).
  W.2 job worker process (named pipe + token, SQLite journal, scheduler with RAM/VRAM/disk admission, Job Objects,
  keep-awake, resume); `jobs`. W.3 typed recipes (`media_tool`, `transcribe`; YAML manifests hashed in tools.lock; pinned exe;
  argv only; ffmpeg protocol whitelist; whisper compute ladder by free VRAM). W.4 catalog-only package and model manager
  (`packages`: plan/install/verify/remove/gc; hashes, quarantine, Defender scan, ledger). W.5 `deliver`. W.6
  `workbench_status`, `stop_all`, `audit`. W.7 approval broker (classes 0-5 in data/policy.yaml; standing permissions; PC
  window; MCP Apps panel with a nonce the model never sees; one-time code to your ntfy or Telegram; Windows Hello for class 5;
  `approvals` without any "approve" action). W.8 staged helpers. W.9 every terminal-only feature becomes a tool or setting.
  W.10 tests incl. the faked low-VRAM machine and the 3 GB resumable download.
- **Risks:** the biggest security surface of the build (paths, recipes, installs, approvals); NVIDIA library licence terms
  must be checked before they enter the catalog; the approval panel may not render on web or phone (then desktop-only extra).
- **Needs you:** OK on the Phase W cards; type /security-review for W.1, W.3, W.4, W.7 and /code-review high; at the STOP:
  install the dev .mcpb, restart Desktop, re-link, set roots and standing permissions, set up the code channel on your phone,
  and test one approval per channel from a linked cloud chat on your phone.

## Phase 3 - edit like code (the edit file)
- **Goal:** one readable edit file; validate, plan, apply in the background, read a live timeline back, incremental re-apply.
- **Tasks:** JSON Schema `schemas/edit_spec.v1.json`; building blocks mapped to feature cards; tools for validate, plan,
  apply, export, preview; the optional `rsmcp_edit` builder library in a sandbox subprocess; tests on generated media.
- **Risks:** round trip of things Resolve cannot read back (effects settings); incremental apply on a changed timeline.
- **Needs you:** nothing planned.

## Phase 4 - live eyes (background)
- **Goal:** see Resolve's viewer and panels while you use other apps.
- **Tasks:** Windows.Graphics.Capture of Resolve's windows only (PrintWindow fallback), panel map from UIA, watch /
  screen_now / what_changed (one image per result), the agent view window, a 30 s ring buffer, screen events as text (4.7).
- **Risks:** capture of the GPU viewer may come back black; the yellow capture border; capture packages need cards.
- **Needs you:** STOP: use your PC normally for 10 minutes while the AI watches in the background; send your notes.

## Phase 5 - understand footage and its own edit
- **Goal:** read video as text first (per-shot records), pictures as evidence.
- **Tasks:** understand_footage as a job; the local stack (scene cuts, transcript, captions, CLIP/SigLIP, beats, OCR ...);
  per-shot record schema; find_moments ("the KITCHEN sign" on the generated walkthrough); analyze_reference; program dossier;
  critique_edit on the generated bad timeline; optional cloud_watch (off).
- **Risks:** many models; 4 GB of VRAM limits model sizes; every model must be commercial-OK.
- **Needs you:** STOP before any model download: the dependency cards with total size; your yes/no on diarization (Hugging
  Face token) and on cloud_watch.

## Phase 6 - planner, enforcement, quality gates
- **Goal:** plans at four depths that the server enforces, and "done" only with evidence.
- **Tasks:** plan_edit; plan card via the approval broker (+ panel where it renders, text + one storyboard image); per-beat
  template rejected when incomplete; feature budgets counted on the timeline; pacing checks; gates; the evidence pack; tests on
  the generated walkthrough set at all four depths.
- **Risks:** budgets and pacing bands need tuning by the evals.
- **Needs you:** nothing planned.

## Phase 7 - curriculum and tutorials
- **Goal:** the editing manual lives in the server (learn/course are the primary copies); tutorials become tested recipes.
- **Tasks:** the editor's contract; 12 curriculum modules (skill-creator, writing-skills); playbooks; platform_specs.yaml with
  sources and dates; Blackmagic training index (links only); tutorial_search / tutorial_read / tutorial_to_recipe; 15 seeded
  techniques with live replay proof; trend cards; eval re-run (also in the chat simulator).
- **Risks:** tutorial access without your YouTube key; licence rules for tutorial content (R22: own words, links only).
- **Needs you:** turn the server's network on for this phase and off at the end; optionally a YouTube Data API key.

## Phase H - hand-over kit
- **Goal:** a fresh chat Claude learns Resolve from the MCP, proves it on generated media, and remembers between chats.
- **Tasks:** start_here; learn levels 1-3; course L0-L5 with server-side checks; certify with a hidden pool (L0-L2 now) and
  the level gate on real projects; server memory (user, project); the signed knowledge pipeline; errors that teach; handover
  tool; the claude.ai Skill zip; tests incl. the ablation (full kit vs tools only vs no gates).
- **Risks:** a hidden pool must stay unreadable by every tool; pass^3 at 85% may need several rounds.
- **Needs you:** approve the first drafted knowledge cards. STOP: certification table and ablation numbers.

## Phase 8 - every feature by some route
- **Goal:** one card per feature with a live-passed route or an honest hand-off (chat_ok + phone-friendly hand_off text).
- **Tasks:** cards from the 0.4.1 catalog; the ladder; perform/routes/capabilities/learn/compiler generated from the cards
  (CI agreement check); new routes with live proof; retrieval queries (top-1 >= 0.80); every card reached once in the
  chat simulator.
- **Risks:** features that only a person can do (honest pause cards).
- **Needs you:** nothing planned beyond pause-card steps.

## Phase 9 - outside tools and assets, safely
- **Goal:** find, check, install, use and remove plugins, templates, LUTs/DCTLs, fonts, VST3, models and programs.
- **Tasks:** allow-listed catalog; the 13-step pipeline reusing W.4 (quarantine, hashes, Defender, ledger, approval broker);
  destinations from the PathMap probe; restart handling; staged AI-written code; tests per kind incl. "find a free LUT, install,
  use" in the chat simulator.
- **Risks:** malicious or mislabelled downloads (ClawHavoc); admin installs need your UAC click.
- **Needs you:** a click before each code install, admin install and Resolve restart; OK before the EICAR test.

## Phase 10 - background hands
- **Goal:** act in Resolve without stealing focus or moving your cursor.
- **Tasks:** sensors (UIA, OCR, template match); posted input by rung; the agent cursor in the agent view; virtual display and
  child-session modes only if Phase 0 passed (Home edition: no child session); foreground bursts only when idle; teach mode;
  safety list; pause cards also sent to your phone; the "PC visit list".
- **Risks:** Qt reads modifier keys from the real keyboard; focus steals must be 0.
- **Needs you:** STOP: the 10-minute own-window test with UI actions on.

## Phase 11 - 100% coverage and nightly checks
- **Goal:** every card proven on the current build; nightly regression including the chat simulator smoke and 5 certification
  tasks.
- **Tasks:** generated coverage table; forced-rung runs; the nightly scheduled task (only when you are away and Resolve idle).
- **Risks:** nightly runs on your PC need your OK for the scheduled task.
- **Needs you:** OK for the scheduled task.

## Phase 12 - hand-over readiness (no real edits)
- **Goal:** prove in the chat simulator that a fresh chat Claude can do the work.
- **Tasks:** certification run L0-L4; the synthetic end-to-end Reel 3 of 3 (generated media, song rule with the generated
  track); chat tests K-Z (O and Q with you); the full eval suite x 3 vs both baselines + enforcement A/B + one non-Claude
  client; write the stage-B chat test for after the hand-over.
- **Risks:** pass rates; cost of many headless runs.
- **Needs you:** tests O (background change while you type) and Q (kill switch). STOP: readiness table, you decide on 13.

## Phase 13 - package, HANDOVER.md, the end
- **Goal:** shippable but not shipped.
- **Tasks:** one version everywhere; the .mcpb with bundled dependencies, user_config (roots, permissions, approval channels,
  network, flags; safe defaults), self-signed dev signature; the plugin (+ Skill folder, chat simulator README); server.json
  validate only; uv.lock, pip-audit, SBOM, prepared release workflows; README, CHANGELOG, SECURITY, LICENSING, NOTICE,
  INSTALL_FOR_AI; the Skill zip; chat simulator smoke on the BUILT .mcpb; final reviews; local commit + tag v0.5.0;
  PUBLISH.md; docs/HANDOVER.md; the final STOP (13.12).
- **Risks:** a public release needs a CA code-signing certificate (you buy it; never a fake one).
- **Needs you:** /code-review max, /security-review; then the hand-over itself.
