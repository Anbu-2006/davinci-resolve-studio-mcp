# Chat simulator (shipped copy)

This is the chat simulator's README, shipped with the plugin so that a person or an AI can see how to test the server the way a
Chat client uses it. The live copy lives in `evals/chatsim/README.md` in the repository; a test keeps the two texts equal.

Makes Claude Code behave like Claude in a CHAT (the desktop app, or a cloud chat linked to the PC), so the builder can test the
server the way chat Claude will use it. Two parts:

- `proxy.py` sits between Claude Code and the server: no server instructions, no resources or prompts, no alwaysLoad, the chat's
  client name and protocol (no elicitation, sampling or tasks), a cut at 55 s with the chat's error while the server keeps going,
  only the first picture of a result, a log of every call.
- `run.py` runs one plain message (or the smoke set) headless, from an empty folder, with only this server and no built-in tools,
  and writes events, the proxy log and a summary (first call, calls, longest call, cuts, pictures, tokens, minutes, foreign tools).

## Flags (checked with `claude --help`, Claude Code 2.1.337)

    claude -p "<message>" --output-format stream-json --verbose
           --strict-mcp-config --mcp-config <file with only the proxy>
           --tools ToolSearch               # the only built-in tool: tool search (as in a chat)
           --allowedTools mcp__resolve-studio ToolSearch
    environment: ENABLE_TOOL_SEARCH=true      # tools arrive deferred (names only)
           --no-session-persistence --max-turns 40 [--model haiku]

Tool search (deferred tools) stays on, as in a chat. `--bare` is never used. Known difference from a real chat: Claude Code still
loads the user's own `~/.claude/CLAUDE.md` (it holds browser preferences only); the empty folder keeps the repo's CLAUDE.md, .claude
and skills out.

## Use

    python evals/chatsim/run.py "Is Resolve connected?"          # one message
    python evals/chatsim/run.py --smoke                            # smoke.json, after every server change from Phase 2 on
    python evals/chatsim/run.py --smoke --model haiku              # cheap plumbing check

Output: `~/Documents/resolve-studio-mcp/chatsim/<case>/` (events, proxy log, summary). Every run spends Claude usage.

Approvals: a test approver (RSMCP_CHATSIM=1, scratch items only) comes with the approval broker (Phase W); it can never be in the
shipped .mcpb. Anything real still needs the user's own click.

## Status and open points (2026-12-07)

- First real run (Haiku, "Is the DaVinci Resolve tool connected?"): server connected through the proxy, 1 call (status, 0.8 s),
  only resolve-studio tools used, correct answer (Resolve was closed), about $0.01.
- Tool search: the first run had 0 ToolSearch calls because `--tools ""` also removed ToolSearch (a built-in tool), so Claude
  Code loaded every schema up front. Fixed: `--tools ToolSearch` + ENABLE_TOOL_SEARCH=true. Re-run: 1 ToolSearch call, then
  status; about $0.002.
