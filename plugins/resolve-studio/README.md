# Resolve Studio plugin for Claude Code
Adds the resolve-studio MCP server and a skill that teaches Claude how to work in DaVinci Resolve Studio safely.

You need DaVinci Resolve Studio 21 (not the free edition) and uv (https://docs.astral.sh/uv/). In Resolve, set
Preferences > System > General > External scripting using to Local. Then, in Claude Code:

    /plugin marketplace add Anbu-2006/davinci-resolve-studio-mcp
    /plugin install resolve-studio@resolve-studio-tools

Claude can only change the projects you name during installation. Do not also add the same server with `claude mcp add`.
