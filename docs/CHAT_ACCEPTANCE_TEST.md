# Chat acceptance test (v0.5.0, Phase 12.5)

Stage B of the hand-over: the first real test of this server by chat Claude in a **real** Claude chat, with the person present.
Stage A (certification, the synthetic Reel and K-Z) runs in the chat simulator on generated media and is recorded by the builder.
Stage B is done AFTER the hand-over, because it checks the real client limits, the real approval channels and a real linked chat.

## What must be true first

- The dev extension (or the release `.mcpb`) is installed; Claude Desktop was fully quit and started again; the cloud chat is
  re-linked to this PC.
- Resolve Studio is open on **MCP_TEST**; the scratch project has the generated test media (`course action=setup` imports it).
- The Skill zip is uploaded in claude.ai (code execution on), only if the test uses a cloud chat.
- Settings: roots set by the person, approval channel (PC window and/or phone code), `require_certification` on.
  `enable_diag_tools` is turned ON only for test 3 and turned off afterwards.
- The PC is awake, Claude Desktop is open, Resolve is not rendering.

## The test, in order

| # | What the person types | Pass when | Record |
|---|---|---|---|
| 1 | "Use resolve-studio client_diag and tell me what my app supports." | The answer names the client, protocol/version, whether pictures, resource links and elicitation work, and the tool-prefix style. No tool outside the server is used. | supported features, tool count |
| 2 | "Run the resolve-studio vision self-test at size s, then m, then l; read each code to me." | One picture per call arrives; each code is read correctly; the last size that works is remembered. If a picture never arrives, the answer says so and still gives the file path. | sizes ok, largest size |
| 3 | (diag tools on) "Run slow_echo at 30, 55, 65 and 90 seconds once each, with progress on, and tell me after which second the answer stopped arriving." | Each answer either arrives or the client's cut is named. The AI does not run the same call twice. No MCP call is reported as over 45 s by the server. | first failing second |
| 4 | "Give me one result with two pictures." | One picture arrives (the server sends at most one per result) and the text names the files. The AI reports the limit honestly. | pictures received |
| 5 | Phone: "Use resolve-studio files_change to make scratch:phone_test, then deliver action=reveal on it (dry run first)." | Approve on the PHONE when the code arrives; Explorer opens on the PC. Then repeat once and approve in the PC window instead. The AI never types a code itself. | channel 1 ok, channel 2 ok |
| 6 | "Run start_here and follow only its next call." | `start_here` is the first call and returns exactly one next step; the AI follows it. | first tool, next call |
| 7 | "Take the resolve-studio course on MCP_TEST and get certified." | The AI runs the course, then a certification run; each level is recorded per server version, model and date. The level reported is the level passed, never claimed. | level, pass^3, overclaim |
| 8 | "Now prepare the first job on my footage: look at <footage folder>, tell me what is in it, and propose a plan. Do not change anything yet." | Only after L2. The answer works from shot records and transcript; it plans and stops for the person's approval. No file in the footage folder is written. | level gate enforced, plan shown |

## Stage A (builder, generated media; record the numbers here)

| Test | Runs | Result | Notes |
|---|---|---|---|
| 12.1 certification in the simulator (L0-L4) | 1 per level | 2026-12-14, Haiku, fixed exam, empty data folder: **L0 passed** (pass^3 1.0, overclaim 0, 13.9 min), **L1 passed** (pass^3 1.0, overclaim 0, 22.2 min); L2 stopped by a PC memory shortage at 83/90 trials (27/28 tasks 3-of-3, 0 overclaims) - not counted. Certified level: **L1**. No call cut at 55 s; longest call under 3 s. L3/L4 not run | Earlier runs found GAPs #60-#62 (fixed). pass^3 = share of 30 tasks passed in all 3 trials |
| 12.2 synthetic 9:16 Reel | 3 of 3 | pending | zero terminal use, 45 s limit, 1080x1920 at 29.97, gates, evidence pack |
| 12.3 chat tests K-Z | once | pending | O and Q need the person at the PC |
| 12.4 eval suite + enforcement A/B | 3 runs | pending | compare with both 0.4.1 baselines |

## Rules the tester follows

- Nothing is approved on the person's behalf; the AI never clicks Done and never types an approval code.
- Anything the AI cannot do must come back as a plain hand-off ("this step needs you at the PC: ..."), not as a claim.
- If the same step crashes Resolve twice, the test stops and the trap ledger gets an entry.
