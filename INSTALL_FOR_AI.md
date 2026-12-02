# Setup guide for an AI assistant

Goal: install resolve-studio-mcp on this computer and connect it to the user's AI app, only if DaVinci Resolve Studio is usable.
Do the steps in order. Stop at the first failure and tell the user the fix in one sentence. Do not edit anything in the Resolve
folders, do not start Resolve unless the user asks, and ask before changing the user's AI app settings.

1. **Python.** Check `python --version` (needs 64-bit 3.10 to 3.12). If it is 3.13 or newer or missing, use
   `uv` (`uv tool install --python 3.12 ...` in step 2) or ask the user to install Python 3.12.
2. **Install.** `pip install "git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp.git"`
   (or `uv tool install --python 3.12 "git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp.git"`).
3. **Check.** Run `resolve-studio-mcp-setup`. The last lines say `RESULT: READY ...` or `RESULT: NOT READY - <problem>` with a fix.
   It only reads files and asks the running Resolve for its version and project name. Nothing is changed or launched.
   Typical fixes:
   - Resolve not installed or not Studio: external scripting needs DaVinci Resolve **Studio** 21.x. Free Resolve cannot be controlled.
   - Not running: ask the user to start Resolve and open a project.
   - Scripting off: in Resolve, Preferences > System > General > *External scripting using* = **Local**, then restart Resolve.
4. **Connect.** Ask which projects the AI may change, then run the `claude mcp add ...` line the setup printed (or paste the JSON
   it printed into the user's AI app config), with `RESOLVE_STUDIO_MCP_PROJECTS` set to those project names.
   Restart the AI app.
5. **Try it.** Call the tool `status`. It should show the Resolve version and current project. Then `guide` with an empty topic.

The server does not check licences or accounts. It only needs Resolve to answer its scripting interface. If a call fails it
returns a code and a one-line fix; show that to the user.
