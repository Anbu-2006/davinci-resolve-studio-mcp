"""Part A of docs/CHAT_ACCEPTANCE_TEST.md without a person: starts the server exactly as the Claude desktop app does (the entry in its settings
file) and runs the checks. What only a person in the chat can see (does the AI read the picture, how long does the chat wait) is not covered.

    python scripts/live_chat.py
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import time
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

from resolve_studio_mcp import setup_cli


async def main() -> int:
    path = setup_cli.claude_desktop_config()
    entry = json.loads(path.read_text(encoding="utf-8-sig"))["mcpServers"][setup_cli.NAME]
    rows: list[tuple[str, bool, str]] = []
    t0 = time.monotonic()
    server = StdioServerParameters(command=entry["command"], args=entry["args"], env={**os.environ, **entry["env"]})
    async with stdio_client(server) as (r, w), ClientSession(r, w) as s:
        info = await s.initialize()
        rows.append(
            (
                "start",
                True,
                f"{info.serverInfo.name} {info.serverInfo.version} in {time.monotonic() - t0:.1f} s, {len((await s.list_tools()).tools)} tools, instructions {len(info.instructions or '')} characters",
            )
        )

        async def call(tool: str, **args: Any) -> tuple[Any, dict[str, Any]]:
            res = await s.call_tool(tool, args)
            return res, json.loads(next(c.text for c in res.content if c.type == "text"))

        _, d = await call("status")
        got = d["result"]
        rows.append(
            (
                "A1 status",
                bool(got["connected"]) and got["resolve"]["project"] == "MCP_TEST" and len(got["rules"]) == 5 and next(iter(got)) == "rules",
                f"{got.get('resolve')}",
            )
        )
        _, d = await call("client_diag")
        rows.append(("A2 client_diag", {"name", "protocol", "elicitation", "roots", "sampling"} <= set(d["result"]), json.dumps(d["result"])[:200]))
        for size, edge in (("s", 800), ("m", 1600), ("l", 2576)):
            res, d = await call("vision_selftest", size=size)
            pictures = [c for c in res.content if c.type == "image"]
            img = Image.open(io.BytesIO(base64.b64decode(pictures[0].data)))
            ok = len(pictures) == 1 and img.width == edge and res.structuredContent is None and os.path.isfile(d["result"]["file"])
            rows.append((f"B picture {size}", ok, f"{img.width} x {img.height}, {len(pictures[0].data) * 3 // 4 // 1024} KB, {d['result']['file']}"))
        _, d = await call("confirm_selftest", code="XXXXXX")
        rows.append(("B a guessed code is refused", not d["ok"], d["error"]["code"]))

        async def wait(seconds: int, progress: bool) -> None:
            t = time.monotonic()
            _, d = await call("slow_echo", seconds=seconds, progress=progress)
            rows.append(
                (f"C slow_echo {seconds} s{'' if progress else ' without signs of life'}", d["ok"], f"answer after {time.monotonic() - t:.0f} s")
            )

        await asyncio.gather(wait(30, True), wait(70, True), wait(130, True), wait(70, False))
    for name, ok, note in rows:
        print(f"| {name} | {'PASS' if ok else 'FAIL'} | {note} |")
    return sum(not ok for _, ok, _ in rows)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
