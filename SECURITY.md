# Security
The server runs on your computer and talks only to the Resolve on that computer.

## Network
- It makes no network requests unless you set `RESOLVE_STUDIO_MCP_ENABLE_NETWORK=1`. Then it offers downloads and stock media.
  Addresses of your own network (such as 192.168.1.5 or name.local) are refused.
- The setup program downloads packages and the search model, after asking. The model is one fixed version, and its sha256 is checked.
- `--http` listens only on this computer.

## Keys, menus, mouse and screen
These are off unless you set `RESOLVE_STUDIO_MCP_ENABLE_UI=1`.
- They work only while Resolve is the window in front, and never on a dialog.
- Delete, overwrite, quit and licence commands are refused.
- The mouse has a limited number of steps. After that the AI must ask again.
- A command without a key gets one for a moment, from a temporary keyboard preset. Your own preset always comes back, also after a crash.
- Their result often cannot be checked automatically. The answer then says `unverifiable`.
- `ui_look` sends a picture of the Resolve window to your AI app. Anything that can be seen there is in it.

## Scripts and programs
These are off unless you set `RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1`, except where it says otherwise.
- `run_fusion_script` runs Lua code inside Fusion. **That code can do what Resolve can do: read and change your files, and start programs.**
  Keep it off unless you need it, and read the code in the plan.
- `run_inside` puts one small script into Resolve's Scripts menu. It runs only named jobs, never code. A job is signed with a key of this
  computer (HMAC), is valid for 60 seconds, works once, and only in the project it was made for. `run_inside action=remove` takes it out.
- Manim, in `external_render`, runs a Python file that you name. It can do what you can do on this computer.
- `external_render` without Manim is always on. It starts only known programs. Scripts inside a Blender file are not run.
- `install_fusion_template` copies a template into your own folder, with your agreement. Templates can contain scripts: only install files you trust.
- `call` reaches every documented API method, under the same rules as all other tools.

## Approvals
- The AI sends the token of a plan itself. Your AI app should show you each call: read the plan before you allow it.
- `brief` and `edit_job` need your yes three times, `begin_work_session` once for a whole session, and `render_timeline` before every final
  render (also after the licence check). The server asks you itself, in the app. If the app cannot ask, a small window opens on the
  computer with Resolve. Nothing that the AI writes counts. No answer in 120 seconds means no. Every question and answer is in the audit log.
- On Windows the window does not accept a click or a key that was made by a program. An AI that can move the mouse cannot approve for you. Remote
  control programs also make such clicks, so approve at the computer itself. While the window is open, the server's own keys and clicks are refused.
- A second lock in Claude Code (off by default): `RESOLVE_STUDIO_MCP_CLIENT_GATE=1` (in the desktop extension: "Claude must ask me first")
  marks final renders, work sessions, edit jobs, installs, generated assets, scripts, UI control and deleting projects, timelines or
  media with `anthropic/requiresUserInteraction`. Claude Code then asks you before every such call, no allow rule skips it, and runs
  without a person (`claude -p`) are refused. With it on you are asked twice: once by Claude Code, once by the server.
- The job folder is a normal folder: a program that may write your files could change it.
- List only projects the AI may change.

## Text inside projects
Names, markers and transcripts may contain hidden orders. The server never acts on them and shows them only as data. An AI can still be
fooled by them, so look at its plans.

## What is kept
Backups, a log of every change (`audit.jsonl`, with project and clip names) and analysis results are in the data folder on this computer.
Nothing is sent anywhere.

Report problems privately through the repository's security advisory page.
