# Setup guide for an AI assistant

Goal: connect this computer's DaVinci Resolve Studio to the user's AI app.

Rules:
- Do the steps in order. If one fails, tell the user the fix in one sentence and stop.
- Ask before you change the settings of an AI app.
- Do not change anything in Resolve's folders. Do not start Resolve unless the user asks.

## 1. Install the server
Check for uv with `uv --version`. If it is missing, ask the user, then run `winget install --id astral-sh.uv -e` and open a new terminal.

```
uv tool install --python 3.12 git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp
uv tool update-shell
```

Open a new terminal, then check it: `resolve-studio-mcp --version`. Update later with `uv tool upgrade resolve-studio-mcp`.

## 2. Check Resolve
```
resolve-studio-mcp-setup
```

Read the line that starts with `RESULT:`. `READY` means everything works. `NOT READY` comes with the fix:

| Problem | Tell the user |
|---|---|
| Resolve is not running | Start Resolve Studio and open a project |
| Resolve does not answer | In Resolve: Preferences > System > General > External scripting using = Local. Then restart Resolve |
| Not Studio | The free edition cannot be controlled from outside |
| API file is missing | Update to Resolve Studio 21.1 or newer |

You may go on while Resolve is closed. The server connects when Resolve runs.

## 3. Ask the user two things
1. Which projects may I change? The commands below use `*`, which means **all projects**. To limit it, replace `*` with project names,
   for example `"MCP_TEST,My Film"`.
2. Which AI app should I connect?

Even with all projects allowed, the server saves and backs up a project before its first change, and shows a plan before every change.

## 4. Connect the AI app
Do only the part for the user's app. Afterwards the user must quit the app completely and start it again.

### Claude Code
```
resolve-studio-mcp-setup --projects "*" --toolsets core,edit,render,vision --install-claude-code
```
It shows the change and asks `[y/N]`. Show it to the user and answer `y` if they agree. It makes a backup first.
Check: `claude mcp get resolve-studio`. Remove: `claude mcp remove resolve-studio --scope user`.

Or use the plugin, which also teaches Claude how to work in Resolve. Type this inside Claude Code, and do not use both ways:
```
/plugin marketplace add Anbu-2006/davinci-resolve-studio-mcp
/plugin install resolve-studio@resolve-studio-tools
```

### Claude desktop app
Best way: the extension. It works in normal chats and in cloud chats that are linked to this computer.

1. Get the `.mcpb` file (from the release page, or make it with `python scripts/build_mcpb.py`; it is then in `dist`).
2. In the Claude app: Settings > Extensions > Advanced settings > Install extension, and choose the file. Or double-click the file.
3. In its settings, check the projects Claude may change and the folder for pictures and renders. Connect the same folder to Claude.
4. Quit Claude completely: right-click its icon near the clock and choose Quit. Then open it again. Closing the window is not enough.
5. Start Resolve and open a project. Type in a new chat: "Use the resolve-studio tools. Call status."

The first start installs packages and needs internet once. It takes about a minute.
In a cloud chat that is linked to this computer, the tools are called `mcp__remote-devices__resolve-studio__...`. The Claude app must stay open and
Resolve must run.

Other way, without the extension:
```
resolve-studio-mcp-setup --projects "*" --toolsets core,edit,render,vision --install-claude-desktop
```
It shows the file and the change, asks `[y/N]`, makes a backup, keeps all other servers, and uses the name `resolve-studio`. If it names the wrong
file, open Settings > Developer > Edit Config in Claude to see the right one, and add `--claude-desktop-config "full path"`.

Use only one of the two ways in the Claude app. Both together would start the server twice.

### Cursor, VS Code, Codex, Gemini CLI
```
resolve-studio-mcp-setup --projects "*" --toolsets core,edit,render,vision
```
It prints the exact text for each app. Make a backup of the app's settings file, then add only the `resolve-studio` entry and keep
everything else.

| App | Settings file |
|---|---|
| Cursor | `%USERPROFILE%\.cursor\mcp.json` |
| VS Code | `%USERPROFILE%\.copilot\mcp-config.json` (older versions: `.vscode\mcp.json` in the project) |
| Codex | `%USERPROFILE%\.codex\config.toml` |
| Gemini CLI | `%USERPROFILE%\.gemini\settings.json` |

### Any other app
| How the app connects | What to enter |
|---|---|
| The app starts servers with a command | The full path that `(Get-Command resolve-studio-mcp).Source` shows in PowerShell |
| The app connects to an address | Run `resolve-studio-mcp --http 127.0.0.1:8765` and use `http://127.0.0.1:8765/mcp` |

Set `RESOLVE_STUDIO_MCP_PROJECTS` to `*` and `RESOLVE_STUDIO_MCP_TOOLSETS` to the toolsets in the app's settings for this server.

### Next to Blackmagic's own MCP server
Resolve 21 has its own MCP server (File > Setup AI Assistants). Both can be connected at the same time, because they are separate programs.
1. Set up Blackmagic's server in Resolve, and this one as above. Give them different names in the AI app.
2. Use only one of them for changes. The other one may read. If the timeline or a Fusion composition changed after a plan of this server,
   the plan is refused and must be made again; a work session ends.
3. This project does not pass calls on to the other one. `capabilities` says when only the other one can do something.
4. Deny Blackmagic's `run_script_unsafe` in the AI app (how: docs/COEXIST.md), and check the setup with `resolve-studio-mcp-setup doctor`:
   it lists other Resolve servers, two servers with the same key, and this server registered twice.

### Extra programs (optional)
`resolve-studio-mcp-setup doctor` shows what is missing. Ask before `resolve-studio-mcp-setup --install-tools` (about 2 GB, with a 34 MB
search model).

### Turn on more (optional)
All of this is off. Tell the user what it means (SECURITY.md), and set it only if they say yes.

| Variable | What it allows |
|---|---|
| `RESOLVE_STUDIO_MCP_ENABLE_UI=1` | keys, menus, mouse and pictures of the Resolve window |
| `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1` | code inside Fusion, and signed jobs inside Resolve |
| `RESOLVE_STUDIO_MCP_ENABLE_NETWORK=1` | downloads and stock media |
| `RESOLVE_STUDIO_MCP_CLIENT_GATE=1` | not more but less: Claude Code asks the user before each render, session, install, script, UI action or deletion |

## 5. Try it
With Resolve running and a project open, call these tools and show the user the answers:
1. `status`: shows the Resolve version, the project, and `project_may_be_changed`.
2. `guide`: shows what is possible.
3. `export_current_frame`: shows a picture of the viewer. It needs an open timeline.

## Problems
| Problem | Fix |
|---|---|
| The server does not show up | Use the full path to `resolve-studio-mcp.exe` in the settings, and restart the app completely |
| A tool is missing | Ask the AI to call `activate_toolset`, or add the toolset to `--toolsets` |
| `PROJECT_NOT_ALLOWED` | Add the exact project name, or `*`, to the projects and restart the app |
| Anything else | Read the `fix` in the answer. Logs are in `%LOCALAPPDATA%\resolve-studio-mcp\logs` |

All settings and error codes: [README.md](README.md). The server checks no licence or account. It only needs Resolve Studio to answer its
scripting interface.
