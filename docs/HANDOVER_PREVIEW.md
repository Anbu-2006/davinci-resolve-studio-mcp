# Hand-over preview (v0.5.0)

A preview of what chat Claude gets, so you can try it now. Nothing here was pushed or
published: it is a local build. Phases 7-13 are built offline; the live runs they need are listed honestly below.

## Install (about 10 minutes)
1. Double-click `dist/resolve-studio-mcp-0.5.0.mcpb`, then fully quit Claude Desktop (tray icon > Quit) and start it again.
2. Claude Desktop > Settings > Extensions > resolve-studio:
   - Footage folder(s): your camera folders (the AI only reads them).
   - Work and Delivery folders: empty = the defaults (~/Documents/RSMCP_work, ~/Documents/RSMCP_out/delivery).
   - Approval code topic (ntfy): a long random private name; subscribe to it in the ntfy app on your phone.
   - "Allow pictures of Resolve's window": on, if the AI should see the screen.
   - "Ask for the AI's certification before it works on your projects": leave on.
   - Leave "Allow renders", "Allow real project edits" and "Allow internet" off for now.
3. claude.ai > Settings > Capabilities: code execution ON. Customize > Skills: upload `dist/resolve-studio-editor-skill.zip`.
4. Open Resolve with the project MCP_TEST (the scratch project).

## The first message (paste into a desktop chat, or a cloud chat linked to this PC)
> Use the resolve-studio tools. Call start_here first and follow its next step. Learn how to use this Resolve MCP on the
> scratch project MCP_TEST with the course, then tell me what you can do and what you need from me.

## What to try
- `start_here`: the rules, the limits, the map and ONE next call.
- `course`: exercises L0-L2 on MCP_TEST, graded on the result in Resolve.
- `memory action=note scope=user`: tell it your style once ("Bold captions, warm grades"); a new chat reads it back.
- On generated test media: `understand_footage`, then `plan_edit depth=standard`, then `edit_file` and `quality_gate`.
- `handover action=report_gap` when something is missing: the list comes back to the builder.

## Not in this preview yet
- Model-based understanding (captions of keyframes, search by meaning, beats): waits for your OK on the Phase 5 cards.
- Learned tutorials and 15 trusted techniques: need the network on and Resolve open (Phase 7 STOP).
- The certification table and the ablation: the live Phase H run (Phase H STOP).
- Feature cards and the route ladder: built (173 cards, `perform_read`/`perform_write`, card-aware capabilities and routes);
  40 cards still need a live route proof. Outside-tool acquisition is built (catalog, quarantine,
  pinned checks, data-asset install/uninstall); real pinned items and live installs wait for your approval. Background UIA tree,
  Windows OCR and named-control background click are built and live-proven; UIA invoke/toggle/value and typing stay locked. The
  card coverage matrix is in `docs/COVERAGE_CARDS.md`; forced-rung runs and the nightly harness need Resolve and your approval
  to create a scheduled task.

## If something goes wrong
`learn topic=troubleshooting` answers the common cases. Write what happened in docs/USER_TODO.md under "Hand-over preview".
