"""Check that a client on the NEW MCP SDK (mcp 2.x, protocol 2026-07-28) can use this server (docs/adr/0001-mcp-sdk.md).

uv run --isolated --no-project --python 3.12 --with "mcp==2.3.0" python scripts/sdk2_client_check.py <path to the repo venv python>
"""

import asyncio
import importlib.metadata as m
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST"}
    p = StdioServerParameters(command=sys.argv[1], args=["-m", "resolve_studio_mcp.server"], env=env)
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        init = await s.initialize()
        print("client mcp", m.version("mcp"), "| server protocol", getattr(init, "protocolVersion", getattr(init, "protocol_version", "?")))
        tools = await s.list_tools()
        print("tools listed:", len(tools.tools))
        res = await s.call_tool("status", {})
        print("status call isError:", getattr(res, "isError", getattr(res, "is_error", "?")), "| text starts:", res.content[0].text[:80])


asyncio.run(main())
