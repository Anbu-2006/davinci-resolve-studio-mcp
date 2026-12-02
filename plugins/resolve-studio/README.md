# Resolve Studio plugin for Claude Code
Adds the resolve-studio MCP server and 15 skills for DaVinci Resolve Studio: shorts, podcasts, long videos, motion graphics, music videos,
ads, tutorials, color, sound, captions, delivery, rights, edit plans and review.

You need DaVinci Resolve Studio 21 (not the free edition) and uv (https://docs.astral.sh/uv/). In Resolve, set
Preferences > System > General > External scripting using to Local. Then, in Claude Code:

    /plugin marketplace add Anbu-2006/davinci-resolve-studio-mcp
    /plugin install resolve-studio@resolve-studio-tools

The first start takes about 20 seconds and needs internet once: `launch.py` installs the server into the plugin's data folder. It uses
Python 3.10 to 3.12 from python.org if it is installed, otherwise the one from uv.

Claude can only change the projects you name during installation. Do not also add the same server with `claude mcp add`.
