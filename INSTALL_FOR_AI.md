# Setup guide for an AI assistant

Goal: connect this computer's DaVinci Resolve Studio to the user's AI app. Do the steps in order. If a step fails, tell the user the
fix in one sentence and stop. Ask before you change settings of an AI app. Do not change anything in Resolve's folders. Do not start
Resolve unless the user asks you to.

## 1. Install
Check for uv (`uv --version`). If it is missing, ask the user, then install it: `winget install --id astral-sh.uv -e`.

```
uv tool install --python 3.12 git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp
```

Update later with `uv tool upgrade resolve-studio-mcp`.

## 2. Check
```
resolve-studio-mcp-setup
```
If the command is not found, run `uv tool update-shell` and open a new terminal.

Read the line that starts with `RESULT:`. `READY` means go on. `NOT READY` comes with the fix. The usual ones:

| Problem | Tell the user |
|---|---|
| Resolve is not running | Start Resolve Studio and open a project |
| Resolve does not answer | Preferences > System > General > External scripting using = Local, then restart Resolve |
| Not Studio | The free edition cannot be controlled from outside |
| API file is missing | Update to Resolve Studio 21.1 or newer |

You may go on with step 3 while Resolve is closed. The server connects as soon as Resolve runs.

## 3. Ask the user
- Which projects may I change? (Suggest a new project named MCP_TEST.) Other projects can only be looked at.
- Which AI app? Should I be able to see pictures of the viewer? (toolset `vision`)

## 4. Connect
Use the user's answers for `--projects` and `--toolsets`. The install flags show the change and ask `[y/N]`; show that to the user.

| AI app | Command |
|---|---|
| Claude desktop app | `resolve-studio-mcp-setup --projects "MCP_TEST" --toolsets core,media,edit,color,render,vision --install-claude-desktop` |
| Claude Code | `resolve-studio-mcp-setup --projects "MCP_TEST" --toolsets core,media,edit,color,render,vision --install-claude-code` |
| Cursor, VS Code, Codex, Gemini CLI | run the same without an install flag and add the printed part to the app's settings file, keeping what is there |

Then the user must quit the AI app completely and start it again.

## 5. Try it
Call `status`, then `guide`. With the vision toolset and an open timeline also `export_current_frame`.

## Problems
- The server does not show up: is the path in the settings a full path to `resolve-studio-mcp.exe`? Run that file with `--version`.
- Logs: `%LOCALAPPDATA%\resolve-studio-mcp\logs`.
- `PROJECT_NOT_ALLOWED`: the open project is not in the list. Add its exact name and restart the AI app.
- All error codes with fixes: [README.md](README.md#error-codes).

There is no licence check in this server. It only needs Resolve Studio to answer its scripting interface.
