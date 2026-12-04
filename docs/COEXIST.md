# Next to other Resolve servers

Several MCP servers can talk to DaVinci Resolve: this one (`resolve-studio`), Blackmagic's own server (`ResolveMCP.exe`, from the
`DaVinciResolve.mcpb` extension), samuelgursky's `davinci-resolve-mcp`, and Fusion servers such as open-fusion-mcp. They can all be
installed at the same time. This page says how to keep them from getting in each other's way.

## The rules

1. **They share one Resolve.** All of them use the same scripting connection of the one Resolve that is open. Resolve does one call at a
   time, so a slow call of one server makes the others wait.
2. **One key per server.** In the settings of your AI app, each server needs its own name (key). This server is `resolve-studio`.
   Two servers are often both called `davinci-resolve`: rename one of them, for example to `davinci-resolve-native`.
3. **Only one writer.** Only this server changes your projects. The others may read (status, frames, the API file), but they should not
   change a timeline, a clip or a composition while this server works on it.
4. **What the others are good for.**
   - Blackmagic's server: making LUTs and DCTLs, installing Extras packages, and the list of what is new in Resolve.
   - `davinci-resolve-mcp`: work on `.drp` and `.drx` files that are **not** open in Resolve (offline files). Never on the project that is open.
   - open-fusion-mcp: optional for Fusion, but never at the same time as this server.
5. **Block run_script_unsafe.** Blackmagic's server has a tool that runs any Python with full rights on your computer. Deny it:
   - Claude Code: add `"mcp__<its key>__run_script_unsafe"` to `permissions.deny` in `.claude/settings.json`.
   - Claude Desktop: Settings > Extensions > the Resolve extension > set `run_script_unsafe` to Blocked.
6. **Prefer project settings.** Register Resolve servers for the folder where you edit (`.mcp.json`, or `claude mcp add --scope project`),
   not for every folder.
7. **Register this server once.** The Claude Desktop extension or the plugin, or a manual entry: not two of them. Two copies fight over Resolve.

## Check it

```
resolve-studio-mcp-setup doctor
```

The doctor reads (never changes) the settings of Claude Desktop and Claude Code and reports:

| Check | What it means |
|---|---|
| Other Resolve servers | Which other Resolve servers are set up, and where |
| Key clashes | Two different servers with the same key in one app |
| This server registered once | `resolve-studio` set up twice in one app (extension and manual, or plugin and manual) |
| run_script_unsafe | Whether Blackmagic's unsafe tool may run without asking |
| Project scope | This server is set for all folders; a project entry is better |

Values in `env` blocks are never read out: they can hold keys.

## If another program changes something

This server compares what it is about to change with what it saw before:

- **Dry run, then the real run.** The token of a dry run remembers the timeline (clips, positions, markers) and every Fusion composition
  the dry run used. If another server or a person changed any of them, the real run is refused with `PLAN_MISMATCH`. Make a new dry run.
- **Work sessions.** Before each step the copy of the timeline and its compositions are compared with the state after the last step.
  A change from outside ends the session (`PLAN_MISMATCH`, then `SESSION_ENDED` for the next steps).

Reading is never refused: other servers may look at Resolve at any time.

## Tested

On 2026-12-04 with Resolve Studio 21.2.0.6 and Blackmagic's `ResolveMCP.exe` running at the same time (6 of 6 checks):
- A work session placed a title and animated it while Blackmagic's server read the status, a thumbnail grid and a frame of the same
  timeline. Nothing clashed; both steps were verified (about 1.5 s for the first).
- Blackmagic's server then added a marker to the session's copy (with its `run_script`). The next step of the session was refused with
  `PLAN_MISMATCH`, the step after that with `SESSION_ENDED`, and `end_work_session` still gave the summary.
- Note: Blackmagic's `get_image` uses the playhead when no timecode is given, and refuses when the playhead is behind the end of the
  timeline. Give it a timecode.
