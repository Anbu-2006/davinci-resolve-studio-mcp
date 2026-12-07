# Things only you can do (batched)

The builder keeps working on everything that does not depend on these. Tick an item (`[x]`) or write your notes under it, then tell
the builder "continue". Newest items at the bottom of each section.

## Commands only you can type
- [ ] `/mcp` - turn off for this project: claude-artifacts, claude.ai Claude Docs, claude.ai Canva, claude.ai GoDaddy (from /doctor).
- [ ] `/mcp` - check that `resolve-studio` shows "Connected" and note the tool count (it was registered before 0.5.0; nothing to add).
- [x] ~~`/usage` at each phase~~ - not needed (you said: do not ask, just continue).

## Resolve
- [ ] **Open DaVinci Resolve Studio with the project MCP_TEST** when it suits you (the builder must not start it: its window would
      jump in front of yours). Leave it open; the builder runs the Resolve probes of 0.3 in the background and writes the results to
      docs/PROBE_0.5.0.md. Write "open" here.

## Phase 0 probes that need you
- [ ] **Paint stroke (0.3):** in Resolve, project MCP_TEST, open the Fusion page on the timeline the builder names here
      (an RSMCP_ comp, filled in when it exists), select the Paint node, draw ONE short stroke anywhere in the viewer, save
      (Ctrl+S). Write "done" here.
- [ ] **Fairlight preset (0.3):** on the Fairlight page of MCP_TEST, put a Limiter on the main bus (ceiling -1 dBTP), save it
      as a Fairlight preset named `RSMCP_limiter`. Write "done" here.
- [ ] **Chat probes a-g (0.3).** Needs the dev extension with the new setting, so do it together with the Phase 2 chat smoke test
      (the builder will build that .mcpb and fill in the install steps here). Then, in the Claude desktop app: Settings >
      Extensions > resolve-studio > turn on "Allow the test tools". In a DESKTOP chat and again in a cloud chat LINKED to your PC,
      paste each prompt below and copy the answer under it:
      a) "Use the resolve-studio tool slow_echo with seconds=20, then 30, 40, 55, 65, 90 and 250, each once with progress=true and
         once with progress=false. For each say: did an answer come, after how many seconds, and what text came back if it failed."
      b) "Use diag_payload kind=text with size 80000, then 1048576, then 3145728, and quote end_marker each time. Then
         diag_payload kind=images with size 1, 2 and 4: how many pictures arrived each time, and which codes can you read?"
      c) "Use diag_payload kind=resource_link, then kind=embedded_resource. What did you receive besides the text?"
      d) (MCP Apps panel: the builder adds the test tool later and writes the prompt here.)
      e) "Use activate_toolset with toolset color. Then list the resolve-studio tools you can see: are color tools there now?"
      f) "Quote the marker word in the resolve-studio server instructions, if you can see any instructions." (the builder adds
         the marker before the test)
      g) Note where Claude's own "Allow" prompts appeared during these tests: on the PC, on the phone, or both.
      Afterwards turn "Allow the test tools" off again.
- [x] ~~mcp 2.x and the desktop app~~ - not needed: the build stays on mcp 1.x (docs/adr/0001-mcp-sdk.md).

## Phase 2 (one sitting, about 30 minutes)
- [ ] **Install the dev extension and run the chat smoke test:** follow docs/CHAT_SMOKE.md (install
      `dist/resolve-studio-mcp-0.5.0-dev.mcpb`, fully quit and restart Claude Desktop, re-link the cloud chat, 6 prompts in a
      desktop chat AND in a linked cloud chat). Do the chat probes a-g above in the same sitting ("Allow the test tools" on, then off).
      Paste the answers into docs/CHAT_SMOKE.md or here.

## Phase W (one sitting at the PC, then one from the phone; about 30 minutes)
- [ ] **Install the new dev extension:** the builder rebuilds `dist/resolve-studio-mcp-0.5.0-dev.mcpb` at the end of Phase W
      (the date in docs/CHAT_SMOKE.md tells you it is the new one). Double-click it, fully quit Claude Desktop (tray icon > Quit),
      start it again, re-link the cloud chat to the PC.
- [ ] **Settings** (Claude Desktop > Settings > Extensions > resolve-studio):
      - Footage folders: the folder(s) with your camera files (they stay read-only for the AI).
      - Work folder and Delivery folder: leave empty for the defaults (~/Documents/RSMCP_work and ~/Documents/RSMCP_out/delivery),
        or pick your own.
      - Approval code topic (ntfy): a long random name, for example `rsmcp-` followed by 24 random letters and digits. Keep it
        private: anyone who knows it can read the codes. Install the free **ntfy** app on your phone and subscribe to that topic.
      - Leave "Allow renders" and "Allow real project edits" OFF for the first test.
- [ ] **Phone test:** in a cloud chat LINKED to the PC (on your phone), paste:
      a) "Use resolve-studio workbench_status and tell me what it needs from me."
      b) "Use resolve-studio files_change to make the folder scratch:phone_test (dry run first, then do it)."
      c) "Use resolve-studio deliver action=reveal on scratch:phone_test." -> it answers WAITING_APPROVAL; a code arrives in ntfy.
         Type the code into the chat. Then say "repeat the same call". Explorer opens on the PC.
      d) The same as c), but approve in the window on the PC instead of the code.
      Write here what happened for each (worked / what went wrong).

## Reviews (type these in Claude Code when you have time; I fix what they find)
- [ ] Phase 2: `/diff`, then `/code-review high`
- [ ] Phase 2: `/security-review` (if it fails with "ambiguous argument": `/code-review max` and ask for a security focus)
- [ ] Phase W: `/security-review` (focus: paths.py and files_change W.1, mediarecipes.py W.3, packages.py W.4, approvals.py W.7,
      helpers.py W.8)
- [ ] Phase W: `/code-review high`
