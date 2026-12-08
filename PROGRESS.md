# PROGRESS v0.5.0
Change order 1 active (docs/BUILD_PROMPT_v0.5.0_CHANGE_1.md wins over docs/BUILD_PROMPT_v0.5.0.md): the builder only builds the
MCP; no video editing; chat Claude is the first client; the build ends with the hand-over.

Phase: 13 — Package and hand-over   Step: version 0.5.0; HANDOVER.md, README chat section, chatsim README in the plugin;
`dist/resolve-studio-mcp-0.5.0.mcpb` and `dist/resolve-studio-editor-skill.zip` built; STOP queued (user installs the build,
final full CI, built-extension smoke, local commit/tag, final hand-over)   Status: working
(Phase 0: everything done except the Resolve probes and the user's items in docs/USER_TODO.md; Phases 3-6 committed in fe53b2b/a986a32,
Phases 7, H, 8 and 9 are in the working tree until the user agrees to run the full CI again. Phase 8 is offline complete: 173 cards,
149 chat-capable, 24 need the PC, 40 still need full route proof. Live 2026-12-08 (docs/LIVE_PHASE8.md): Resolve started on the
person's instruction, all 173 perform_read plans answered live, blade/close-gaps/ripple perform_write routes verified on generated
media, markers returned the honest hand-off; the rich42 timeline was not edited.)

How the user wants the build run (2026-12-07, plan approved with changes):
- Work on alone. Everything that needs the user goes into docs/USER_TODO.md (exact steps); keep building what does not depend on it.
- Hard STOP only for: an install that is not pre-approved, any driver or admin install, a scope or legal decision, a blocking user
  action with nothing else left to build, or the usage limit (5-hour > 85% or week > 80%: finish the task, commit, update this file, stop).
- Do NOT ask for /usage (user, 2026-12-07: "just continue and complete everything"). On "continue": read CLAUDE.md, PROGRESS.md and docs/USER_TODO.md.
- Right after Phase H: docs/HANDOVER_PREVIEW.md, rebuild the dev .mcpb, add "install preview + test in chat" to USER_TODO, go on
  with Phases 8-13; chat Claude's findings come back as GAP_LOG items.
- Phase reports short: done, proof, USER_TODO items added, usage advice.
- Pre-approved (R30): PyYAML, pytest-timeout, pip-audit, nvidia-ml-py, the Windows Hello bindings, a pinned Python; mcp 2.x only if
  the Phase 0 probe passes (else 1.x with the reason recorded); MCP Inspector via npx; the conformance suite only if MIT/Apache/BSD;
  Windows voices for local test clips only (never shipped or committed); NVIDIA cuBLAS/cuDNN pip wheels on this PC only, never in
  the repo or .mcpb, AFTER showing a one-line summary of NVIDIA's licence terms; faster-whisper + large-v3 by reusing the existing
  model copy after a hash check; phone channel = ntfy with a long random private topic, sending only the code and a short action
  name (never file names, paths or footage). Anything else needs its own card.
- Later decisions: the virtual display driver card in Phase 10; MIDI: Windows' built-in MIDI loopback if present, else a loopMIDI card.
Last green commit: fe53b2b (W.3-W.9 + Phase 3 core), a986a32 (Phases 4-6). Full CI GREEN on 2026-12-09 after Phases 7-H-13:
2,033 passed on Python 3.12; 2,031 passed + 2 skipped on 3.10 and 3.13; ruff, tool lint/lock, inspector strict and conformance
all green. The v0.5.0 local commit and tag follow in the same step. Nothing was pushed.
Branch: v0.5.0 (from v0.4.1). On it: 88d0782 change order 1 (word for word), then the build setup commit.
Next 3 actions:
1. DONE 2026-12-09: the final full CI is GREEN (above). The local v0.5.0 commit and tag are made now; nothing is pushed or published.
2. The person installs `dist/resolve-studio-mcp-0.5.0.mcpb` and uploads `dist/resolve-studio-editor-skill.zip` (docs/USER_TODO.md),
   then runs stage B from docs/CHAT_ACCEPTANCE_TEST.md in a real linked chat.
3. Remaining live work stays queued honestly: Phase 5 model cards, Phase 7 techniques, Phase H certification/ablation, Phase 8
   40-card proof + chat walk, Phase 9 pinned items, Phase 11 forced-rung/nightly runs, Phase 12 simulator runs. See docs/USER_TODO.md
   and docs/GAP_LOG.md.
3. Phase 10 packages A/B/C were installed with `requirements-ui.lock` after the person's approval. UIA tree/find/OCR reads are
   live-proven. A controlled idle probe proved a named-control PostMessage click on DIM (0→1→0) with focus, cursor and input
   unchanged; a UIA toggle on the same control changed the foreground, so UIA invoke/toggle/value and key/text remain locked.
   MIDI has no loopback; foreground burst and teach mode are not built. Phase 11.1 (card coverage document + CI) is built;
   acceptance 11 (100 % live, 0 false ok over 3 nights) is not met and needs the live sessions below. Phase 12.1 (L3-L5
   certification tasks) and phase 12.5 (docs/CHAT_ACCEPTANCE_TEST.md) are built offline; 12.1-12.4 live runs wait for Resolve
   and the person.
STOP waiting for me: Phase 5 model cards + diarization/cloud_watch; Phase 7 network + Resolve for 15 techniques; Phase H live
certification + ablation; Phase 8 live card checks + the chat-simulator card walk; Phase 9 real catalog items, live installs, EICAR
and admin/UAC; Phase 10 UIA-pattern safety, MIDI loopback and foreground-burst decision; Phase 12 live simulator runs, K-Z (O and Q
with the person) and stage B after hand-over. User actions queue: docs/USER_TODO.md.
Open gaps (GAP_LOG ids): 1-9 are 0.4.1 history; 12, 15, 16, 17 (Phase 4); 21-24 (Phase 5: models, dossier, Tamil font);
30, 31 (Phase 7 live); 35, 37 (Phase H live); 38-40 (Phase 8: 40 cards without live proof, three executable card operations,
chat-simulator card walk not run); 41-44 (Phase 9: no pinned external data item yet, data-only installs, no admin helper, no live
install/EICAR/chat run); 45 (media.clone live refusal); 46-49 (Phase 10: UIA patterns unsafe, key/text refused, foreground
burst/teach not built, no MIDI loopback, no Tamil OCR); 50-52 (Phase 11: forced-rung runs, nightly harness + scheduled task, and
acceptance 11 not met).
Crashes this phase: none. Resolve 21.2.0.6 was started on the person's instruction on 2026-12-08 and remains open on MCP_TEST.
Read-only UIA/OCR kept the foreground, cursor and last-input unchanged after the DPI measurement fix. One unproven UIA action
changed the foreground and did not change the page; background actions are now locked.
Usage at phase start (/usage): Phase 0 2026-12-07: 5-hour 70%, week 60%. Phase 1 2026-12-07: 5-hour above 80% (user).
Push guard proven: 2026-12-06 20:11, both tests blocked (Bash `echo "git push proof"`, PowerShell `Write-Output "git -C . push proof"`:
  "Blocked by project rule R29"); field names checked on code.claude.com/docs/en/hooks for Claude Code 2.1.337 (args, onFailure).

## Stopped work (change order 1, R33) and the state it was left in
- rich42 Tamil transcript: the retry (faster-whisper large-v3 on the processor) was stopped by Claude Code for low memory on
  2026-12-06 and wrote no files; it was NOT restarted. No transcription, download or install is running (checked 2026-12-07: only
  the resolve-studio MCP server processes run).
- NVIDIA/CUDA libraries: never installed.
- Edit plan: a draft (EDIT_PLAN_draft.md) was written on 2026-12-06 before the stop; it stays where it is, unused.
- Left untouched for chat Claude (nothing deleted, moved or changed): the footage folder, ~/Documents/RSMCP_out/rich42/
  (Resolve's Tamil .srt, the weak whisper .srt/.json of IMG_2178, EDIT_PLAN_draft.md, sfx/, the empty tries/ folder), the
  "RSMCP rich42 look" timeline and its 24 subtitles, MCP_TEST (30 fps, color managed), the licence ledger entries.

## Task list (new order: 0 -> 1 -> 2 -> W -> 3 -> 4 -> 5 -> 6 -> 7 -> H -> 8 -> 9 -> 10 -> 11 -> 12 -> 13)
- [x] 0.0 a prompt saved (on this PC only), CLAUDE.md with compact instructions + change order line, PROGRESS.md
- [x] 0.0 c skills present  [x] 0.0 d no-push guard proven  [x] 0.0 e verify skill + scripts\ci.ps1  [x] 0.0 f log-reader agent
- [x] 0.0 b /doctor run 2026-12-07 (setup healthy; 23 unused skills and 3 unused plugins off, auto mode default, ~/.claude/CLAUDE.md imports ~/AGENTS.md)  [x] 0.0 h dev server registered (already, local scope)  [ ] 0.0 i optional /fewer-permission-prompts
- [x] 0.1 0.4.1 closed: tag v0.4.1, docs/PUBLISH.md; rich42 items marked "moved to chat Claude"
- [x] 0.2 a format + frame-rate + rotation + fill guard  b caption gate  c uncut guard (48b4a35; check_guards, GATE_FAILED)
- [~] 0.3 probes: offline ones done (docs/PROBE_0.5.0.md); enable_diag_tools + diag_payload built; Resolve probes wait for
      the user to open Resolve; chat probes a-g, paint stroke, Fairlight preset queued in docs/USER_TODO.md
- [~] Phase 1: [x] 1.0 test media (754e6d2) [x] 1.1 briefs (a20c830) [x] 1.6 chat simulator (b18ab3a, 1e11a16) [x] 1.2-1.4 harness,
      judging, plugin eval cases (522079b, 032af3b) [ ] 1.5 baselines (Resolve open) [ ] 1.6c Skill variant (H.6) [ ] 1.6d test approver (W.7). Was: (generated media), 1.2-1.4 harness + judging, 1.6 chat simulator, 1.5 baselines; STOP
- [ ] Phase 2: SDK, tool surface (chat profile), reliability + journal, OWASP, tests, chat smoke; STOP
- [~] Phase W: roots + validator, job worker, typed recipes, package manager, deliver, status/stop_all/audit, approval broker,
      staged helpers, terminal-only features as tools; STOP (phone test)
- [x] Phase 3 edit file (live test queued)  [x] Phase 4 live eyes (offline + agent view focus check; STOP queued: 10-minute use)  [~] Phase 5 understanding (built without models; STOP: cards queued)  [x] Phase 6 planner + gates (offline; tests in test_planner.py)
- [~] Phase 7 curriculum + tutorials (offline built; STOP: network + Resolve for 15 techniques)  [~] Phase H hand-over kit (offline built; STOP: live certification + ablation)
- [~] Phase 8 feature cards (offline built: 173 cards, chat_ok, phone hand-off, generated routes, perform_read/perform_write,
      capabilities/guide/routes card answers, 159 gap queries at 30 % held out, card schema + report, CI checks; STOP: 40 live cards
      and the chat-simulator walk)  [~] Phase 9 outside tools (offline pipeline + acquire toolset; STOPs: real pinned items, live
      install/uninstall, EICAR, admin/UAC)  [~] Phase 10 background hands (approved A/B/C packages installed; UIA tree/find/OCR
      live-proven; named PostMessage click live-proven; UIA patterns and key/text locked; MIDI has no loopback; foreground
      burst/teach not built)  [~] Phase 11 coverage (11.1 card coverage document + CI built; 11.2 forced-rung runs and 11.3
      nightly harness + scheduled task are live/user-gated; acceptance 11 not met)  [~] Phase 12 hand-over readiness (L3-L5 tasks and
      CHAT_ACCEPTANCE_TEST.md built; live simulator runs and stage B are user/Resolve-gated)
- [~] Phase 13 package (version 0.5.0, HANDOVER.md, README chat section, chatsim README in the plugin; .mcpb + Skill zip built;
      built-extension smoke, full CI and local tag remain)
- [ ] Phase 12 live simulator runs (STOP)  [ ] Phase 13 built-extension smoke, full CI, local tag and the final hand-over STOP

Notes for the next session (read docs/BUILD_PROMPT_v0.5.0.md, then docs/BUILD_PROMPT_v0.5.0_CHANGE_1.md, then this file):
- Built-in commands are typed by the user: write "Please type: <command>" and wait. Skills (/superpowers:..., /anthropic-skills:...)
  are run by the builder.
- The full test suite takes about 25 minutes per Python (many tests wait on timers); run the three Pythons side by side.
- The tools the AI sees at start (core + edit) were 18,025 tokens after Phase 4; trimmed to under 18,000 in 0.4.1. Phase 2 redesigns
  the tool surface anyway (<= 40 default tools, short names).
- Windows 11 Home: no child session, no Windows Sandbox (those probes are "skipped: Home edition").
- GitHub main = 6484005 (pushed from this PC, not by the builder); GitHub has no tags. docs/PUBLISH.md has the commands.

## Earlier stop (usage limit, 2026-12-07) - RESOLVED: both red tests fixed in dfde261
- Done and tested, not committed: idempotency_key on every changing tool + SQLite journal (journal.py; test in test_safety.py
  passes); wait_seconds max 45 / default 20 (tests and live scripts adjusted); 7 tools out of the default toolset (39 now);
  catch-alls destructive + open-world; toolcheck.py (lint + tools.lock.json, wired into scripts/ci.ps1; lock --write --why writes
  the CHANGELOG line); docs/adr/0001-mcp-sdk.md is committed (aa2979a).
- In progress: untrusted.py (R25 cleaning + content_note) wired into server.py answer path; its test in test_safety_evals.py
  FAILS (KeyError 'result' from `find kind=media` in the fake - check the find arguments first).
- Full suite on the state BEFORE untrusted.py: 1,700 passed, 1 failed: tests/test_server.py::test_annotations_are_honest (probably the new catch-all open-world hints; check that test first).
- Next: fix that test, run the full suite, commit Phase 2.2/2.3 work; then docs/SECURITY_OWASP.md (2.4), the rest of 2.3
  (watchdog, single-writer lock, logs/metrics), 2.5 tests, the chat smoke; then Phase W.

## Done since the last checkpoint (2026-12-07)
- Phase 2: dfde261 (tool surface, idempotency, waits, content labelling, one writer, metrics, OWASP table), ae87c0b (sessions survive
  a restart), 6471501 (Inspector strict 0 errors), 777d04f (conformance suite with baseline), 418d833 (soak script, crash test),
  64bbd40 (CHAT_SMOKE.md, dev .mcpb). Full suite 1,702 passed at dfde261. Chat simulator smoke 6/6 (Haiku).
- Phase W: f603c8e (paths.py + files/files_change, worker.py + jobs; ADR 0002).
- W.3-W.9 (in the commit after 4b6a81d): media recipes, transcribe, packages, deliver, workbench_status, stop_all, audit, the
  approval broker (the old blocking windows now go through it, never block: WAITING_APPROVAL then the same call), helpers,
  resolve_app, standing permission allow_renders, the chat simulator's scratch-only test approver (repo only, never in the .mcpb),
  one composite picture per result, the extension settings.
- The user (2026-12-07, corrected): never check or touch the licence/ownership of DaVinci Resolve Studio itself. Every other
  licence check stays (R27 classes, the avoid-list CI check, NVIDIA terms, LICENSING.md/NOTICE in 13.6). The NVIDIA one-line
  summary was shown to the user on 2026-12-07; the CUDA wheels still install only through `packages` with the person's approval.
- Not done on purpose: class 1 work sessions (MCP_TEST) still ask once (stricter than "never asks"); class 2 real-project
  sessions still need the project in session_projects (allow_real_project_edits is in the settings but not used yet: Phase 3).
