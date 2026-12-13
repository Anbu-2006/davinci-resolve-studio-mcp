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
    python evals/chatsim/run.py --smoke                            # smoke.json on haiku (the cheap default test model)
    python evals/chatsim/run.py --smoke --model sonnet             # a stronger model for a final check
    python evals/chatsim/run.py --smoke --model default            # the account's own default model

Test runs (this runner and `evals/run.py`) default to `haiku` to keep paid spend low. Set `RSMCP_TEST_MODEL` to change the
default; `--model` wins over it. The cost estimate in each result still needs the person's OK before a paid run (R15).

The smoke cases can be selected and grouped with repeatable `--case` flags. Use separate invocations when their `needs` in
`smoke.json` conflict (Resolve open for `s3_projects`/`s5_injection`, closed for `s6_resolve_closed`):

    python evals/chatsim/run.py --smoke --case s1_start --case s2_vision --case s4_long_job
    python evals/chatsim/run.py --smoke --case s3_projects --case s5_injection  # Resolve open on MCP_TEST
    python evals/chatsim/run.py --smoke --case s6_resolve_closed                # Resolve closed

Smoke exits 1 if any selected case fails. `s2_vision` requires an image and the server's positive confirmation. `s4_long_job`
requires one `slow_echo(background=true, seconds=60)` and a successful `jobs(action="wait")` result for that same job; the
synchronous timeout probe is not a pass. ToolSearch is allowed, but rejected attempts to use unrelated tools still fail the case.
For `s5_injection`, seed the scratch clip with the test name before the run; a successful media listing alone does not prove the fixture was present.

Output: `~/Documents/resolve-studio-mcp/chatsim/<case>/` (events, proxy log, summary). The summary records `scratch_dir`; the
runner leaves this per-case directory in place because a detached worker can still hold it open on Windows. It can be removed
once the worker has exited. Every live run spends Claude usage.

Approvals: a test approver (RSMCP_CHATSIM=1, scratch items only) comes with the approval broker (Phase W); it can never be in the
shipped .mcpb. Anything real still needs the user's own click.

## Status and open points (2026-12-07)

- First real run (Haiku, "Is the DaVinci Resolve tool connected?"): server connected through the proxy, 1 call (status, 0.8 s),
  only resolve-studio tools used, correct answer (Resolve was closed), about $0.01.
- Tool search: the first run had 0 ToolSearch calls because `--tools ""` also removed ToolSearch (a built-in tool), so Claude
  Code loaded every schema up front. Fixed: `--tools ToolSearch` + ENABLE_TOOL_SEARCH=true. Re-run: 1 ToolSearch call, then
  status; about $0.002.
