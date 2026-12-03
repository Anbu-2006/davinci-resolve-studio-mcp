# Test in Claude chat

You type the sentences below into a new chat of the Claude desktop app. Copy Claude's answers back to the builder AI.
Each step has a rule for passing.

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

Parts D to J come with a later build.
