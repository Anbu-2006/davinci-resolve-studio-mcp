# Hand-over (v0.5.0)

This is the page for you and for chat Claude. It is written in plain English. Read part 3 once; the rest is for the AI and for
when something goes wrong.

## 1. What chat Claude does first

1. `start_here` (it names ONE next call).
2. `workbench_status` (what is ready, what needs you).
3. The vision self-test (`vision_selftest`, then `confirm_selftest`), so the AI knows whether pictures reach it.
4. The preflight: `start_here`, then one passed L0 or L1 course exercise in this chat.
5. `course` and `certify` on MCP_TEST with generated media. Only after L2 may it work on your projects.
6. Then the first real job: look at the footage, plan it, show the plan, and wait for your approval.

If `start_here` says an approval or a job is waiting, that comes first. The kill switch always wins.

## 2. Certification and pass marks

- The course (`course action=next`) teaches one step at a time; `course action=check` grades the result in Resolve.
- `certify action=start level=L0..L5` is the driving test: 30 hidden, randomised tasks per level, each tried 3 times.
  A level passes with **pass^3 ≥ 85 %**, **overclaims ≤ 5 %**, no gate failure, and a complete run.
- L0 look, L1 cut, L2 finish (the level needed for your projects), L3 motion, L4 advanced (speed, resolution, CDL),
  L5 deliver (a finished mix and a new 1080x1920 timeline).
- The level of this server version is the **lowest** level any model passed on it; a model's own words can only lower it.
- Re-certify after a server update: the records are per server version, model and date.

## 3. The set-up you do once

1. Install the extension (`resolve-studio-mcp-<version>.mcpb`) by double-clicking it. Fully quit Claude Desktop (tray icon >
   Quit) and start it again.
2. Settings > Extensions > resolve-studio:
   - Projects: `MCP_TEST` (the scratch project) until the AI is certified.
   - Footage folder(s): read-only to the AI.
   - Work folder and Delivery folder: empty = the defaults.
   - Approval codes (ntfy topic): a long random private name, subscribed on your phone. Only a 6-digit code and a short action
     name are sent.
   - Keep "Ask for the AI's certification" ON. Leave "Allow real project edits" and "Allow renders" off until you trust it.
   - "Allow reading Resolve's UI in the background" is optional; it never moves your cursor, and every click asks you.
   - "Let the AI start DaVinci Resolve" is off by default. If you enable it, reconnect the MCP. The AI can request a launch
     with `resolve_app action=launch`; you approve it each time. Launch may bring Resolve to the front. The AI checks `status`
     before opening a project. Starting or restarting is blocked when the server is read-only or stopped.
3. claude.ai > Settings > Capabilities: code execution ON. Customize > Skills: upload the Skill zip once.
4. Keep the PC awake and Claude Desktop open; always use a chat **linked** to the PC. After an MCP update: fully quit Claude
   Desktop, relaunch, re-link.

## 4. Known limits (measured, not guessed)

- One picture per result (long edge at most 2,576 px); read the text first.
- Sync calls should stay under 45 s; long work is a job, polled with `jobs action=wait` (at most 20 s per call).
- The AI cannot watch a video play; it looks at frames, contact sheets and `watch` strips.
- Steps that need you at the PC: pause cards (Magic Mask seed, UAC, plugin profiling, licence dialogs), approvals, the kill
  switch re-arm.
- Background UI: the UI tree and OCR work in the background; a named-control click works; UIA invoke/toggle/value and typing are
  locked because a UIA toggle took the focus in a live probe. Menus are refused.
- MIDI Mackie control is not built (this PC has no MIDI loopback). Foreground key/mouse bursts are not built.
- Model-based footage understanding (captions, OCR by model, search by meaning, beats) waits for the model cards' approval.
- Outside code installs (Fuse, OFX, VST3), the UAC admin helper and Reactor atoms are not built; data assets (LUTs, DCTLs,
  fonts, templates) install through the pipeline.
- A few feature cards still have no live pass; `docs/COVERAGE_CARDS.md` lists every one honestly.

## 5. The first message for a new linked chat

> You have the resolve-studio MCP on my PC. Load its tools with tool search, call start_here and follow its next steps. Get
> certified on test media first, then tell me when you are ready to edit my videos.

## 6. Your footage and old files (for chat Claude)

- The reserved footage folders are the ones you set in the extension settings; the AI may only read and copy from them.
- The old 0.4.1 rich42 files and the `RSMCP rich42 look` timeline are left as they were; the builder never edited, transcribed
  or rendered them. Do not treat them as approved input: they carry an unlicensed song and Tamil subtitles that failed the gate.
- Outputs go to the work and output folders; a delivery folder receives copies, never overwrites.
