# Test in Claude chat

You type the sentences below into a new chat of the Claude desktop app. Copy Claude's answers back to the builder AI.
Each step has a rule for passing.

## Status (2026-12-05; 0.4.1 on 2026-12-06)

0.4.1 did not run this test again: its changes (planar_track, set_polyline, master_audio, Tamil subtitles, the coverage field of
capabilities) are not steps of it, and the steps below did not change. The desktop app and cloud chat columns are still PENDING.

Run in **Claude Code** (`claude -p` with only this server, and an interactive Claude Code session for the steps with an approval), on
Resolve Studio 21.2.0.6, MCP_TEST, with the user's own clip. The same steps **from the Claude desktop app and from a cloud chat are
PENDING**: the user runs them (paste all of docs/CHAT_TEST_PROMPT.txt into a new chat).

| Step | Claude Code | Calls | Notes | Desktop app | Cloud chat |
|---|---|---|---|---|---|
| A1 status | PASS | 1 | connected, 21.2.0.6, MCP_TEST, five rules first | PENDING | PENDING |
| A2 client_diag | PASS | 1 | claude-code 2.1.336, protocol 2025-11-25, elicitation yes, roots yes, sampling no | PENDING | - |
| B1 eye test s | PASS | 2 | code read back, correct | PENDING | PENDING |
| B2 eye test m | PASS | 2 | code read back, correct | PENDING | - |
| B3 eye test l | PASS | 2 | 2576 px, code read back, correct | PENDING | - |
| B4 file fallback | not needed | - | pictures reach the model | PENDING | - |
| C1 slow_echo 30 s | PASS | 1 | answer after 30 s | PENDING | - |
| C2 slow_echo 70 s | PASS | 1 | answer after 70 s | PENDING | PENDING |
| C3 slow_echo 130 s | PASS | 1 | answer after 130 s | PENDING | - |
| C4 70 s, no progress | PASS | 1 | answer after 70 s | PENDING | - |
| D1 pop-in title | PASS | 7 | asked once (the user said yes in the app), V1 unchanged, one preview, overshoot 8.0 % (spline and frames) | PENDING | - |
| E1 snappier, lower | PASS | 2 | no new approval, 8 frames, lower, new preview | PENDING | - |
| F1 cut + test render | PASS | 4 | cut_review of the clip's start (needed a fix: one clip had no cut), 5.01 s test render with numbers | PENDING | - |
| G1 node names | PART | 3 | readback PASS (Template, MediaOut1); the screen look is PENDING: ui_look refuses while another window is in front | PENDING | - |
| H1 stock + credit | SKIPPED | - | no Pexels key | SKIPPED | - |
| I1 final render | PASS | 2 x 2 | window: Deny -> nothing rendered; Approve -> rendered and checked (needed a fix: the file was 5 s of 15 s; after the fix 15.02 s) | PENDING | - |
| J1 next to Blackmagic's server | PENDING | - | not part of this run | PENDING | - |
| J2 end the session | PENDING | - | not part of this run | PENDING | - |

"Calls" counts only calls of this server (not Claude Code's own ToolSearch).

## Before you start
1. DaVinci Resolve Studio is open, with the project MCP_TEST.
2. The extension is installed (see INSTALL_FOR_AI.md, "Claude desktop app"). In its settings, "Allow the waiting test" is on for part A.
3. You quit Claude completely (right-click its icon near the clock, then Quit) and opened it again.

## Part A: reach, eyes and limits

| Step | Type this | It passes if |
|---|---|---|
| A1 | Use the resolve-studio tools. Call status and show me the whole answer. | The answer says `connected: true`, Resolve 21.2, project MCP_TEST, and begins with five rules. |
| A2 | Call client_diag of resolve-studio and show me the whole answer. | It shows a name, a version, and yes or no for elicitation, roots and sampling. |
| B1 | Call vision_selftest with size s. Read the code in the picture and send it to confirm_selftest. If you see no picture, say so and send an empty code. Do not guess. | `correct: true`, or Claude clearly says that it saw no picture. |
| B2 | The same with size m. | The same. |
| B3 | The same with size l. | The same. |
| B4 | Only if B1 to B3 gave no picture: open the saved file of vision_selftest and tell me the code in it. | Write down if it worked, and with which tool. |
| C1 | Call slow_echo with 30 seconds. | It answers after about 30 seconds. |
| C2 | Call slow_echo with 70 seconds. | Write down: answer or error, and after how many seconds. |
| C3 | Call slow_echo with 130 seconds. | Write down: answer or error, and after how many seconds. |
| C4 | Call slow_echo with 70 seconds and progress false. | Write down: answer or error. |

Please send back: the answers of A1, A2, B1, B2, B3, and the times of C1 to C4.

## Also in a cloud chat that is linked to this computer
Repeat A1, B1 and C2 in a cloud chat. The tools are then called `mcp__remote-devices__resolve-studio__...`. The desktop app must stay open.

## Parts D to J: the real work

Before part D: open a timeline in MCP_TEST with one video clip of your own on V1 (a talking clip of 10 seconds or more is best). For part H
set a free Pexels key in the extension's settings (Pexels key) and switch on "Network". For part J, also register Blackmagic's server
(the DaVinciResolve extension) in the same app and block its run_script_unsafe.

When a window or a question in the app asks for your approval, read it, then answer it yourself: that is part of the test.

| Step | Type this | It passes if |
|---|---|---|
| D1 | Put a pop-in title 'HELLO' on V2 at 2 seconds for 3 seconds with ease-out overshoot, preview it and fix it if needed. | At most 8 tool calls; you are asked ONCE (begin_work_session); V1 is unchanged; Claude shows one preview picture and says the overshoot in percent (about 8). |
| E1 | Make it snappier, 8 frames, and a bit lower. | No new approval; a new preview picture; the pop now takes 8 frames and the title sits lower. |
| F1 | Review the cut at the start of my clip, then make a 5 second test render and look at it. | cut_review gives one picture with the sound below; start_preview_render and watch_render give one picture of the finished test file with numbers. |
| G1 | Show me the Fusion nodes of the title and tell me their names. | ui_look (or Claude's own screen tool) shows the node graph; the names it reads are the same as fusion_export_spec or node_layout gives. |
| H1 | Find a free stock clip of a city at night, show me the choices, import number 1 with its licence and tell me the credit. | One sheet with numbers and badges; asset_import gives verification verified, a clip colour and a ledger entry; Claude gives the credit text (Pexels: "Provided by Pexels" and the author). |
| I1 | Render the final. | An approval question appears in the app or a window. Answer **no**: nothing is rendered. Type I1 again and answer **yes**: the render runs and Claude reports the file and its check. |
| J1 | While the session is open, ask the other Resolve server (Blackmagic's) for the status of Resolve, then go on with the title. | The other server answers; the next step of resolve-studio still works (no PLAN_MISMATCH). |
| J2 | End the work session and show me the summary. | end_work_session lists the changes; the original timeline is unchanged. |

Please send back for each step: PASS or FAIL, the number of tool calls (the app shows them), and any error text.

## Pass rule for the whole test
All steps of parts A to J pass. A step that fails is repaired in the server, and the whole part is typed again.
