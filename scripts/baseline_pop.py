"""How many calls does one pop-in title need, the way version 0.3.0 does it? Counts every call an AI has to make.

python scripts/baseline_pop.py            in a running Resolve, project MCP_TEST (makes a timeline RSMCP baseline)
python scripts/baseline_pop.py --fake     on the stand-in from the tests
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
JOB = "Put a pop-in title 'HELLO' on V2 at 2 s for 3 s, with ease-out overshoot, and look at it."


class Count:
    def __init__(self, call: Any) -> None:
        self.call, self.rows = call, []

    async def __call__(self, tool: str, note: str, **args: Any) -> dict[str, Any]:
        t0 = time.perf_counter()
        data = await self.call(tool, args)
        self.rows.append((tool, note, bool(data.get("ok")), round((time.perf_counter() - t0) * 1000)))
        return data

    async def change(self, tool: str, note: str, **args: Any) -> dict[str, Any]:
        """Two calls: the dry run and the real one."""
        plan = await self(tool, f"{note} (dry run)", **args)
        if not plan.get("confirm_token"):
            return plan
        return await self(tool, note, **args, dry_run=False, confirm_token=plan["confirm_token"])


def v1(data: dict[str, Any]) -> list[tuple[Any, ...]]:
    rows = (data.get("result") or {}).get("tracks", {}).get("video") or [{}]
    return [(i["name"], i["start"], i["end"]) for i in rows[0].get("items", [])]


async def job(c: Count, timeline: str, look: Any) -> dict[str, Any]:
    """The steps in the order that 0.3.0's own descriptions lead to. look(timeline) is a check from outside and is not counted."""
    before = v1(await look(timeline))
    await c("status", "is Resolve there")
    await c("state_snapshot", "handle of the timeline")
    await c("capabilities", "how to do it", query="pop in title with ease out overshoot")
    made = await c.change(
        "insert_element", "put the title on V2", kind="fusion_title", name="Text+", text="HELLO", timecode="01:00:02:00", track=2, timeline=timeline
    )
    item = ((made.get("result") or {}).get("item") or {}).get("handle", "current")
    await c.change("set_item", "make it 3 s long", items=[item], trim_end=48, timeline=timeline)
    await c("activate_toolset", "load the Fusion tools", toolset="fusion")
    seen = await c("get_fusion", "find the text tool", item=item)
    tools = [t["name"] for t in (seen.get("result") or {}).get("tools", []) if t["id"] == "TextPlus"]
    text = tools[0] if tools else "Template"
    keys = await c.change(
        "edit_fusion",
        "keys on Size",
        op="keyframes",
        item=item,
        tool_name=text,
        input_id="Size",
        keys={"0": 0.0, "8": 0.086, "12": 0.08},
        timeline=timeline,
    )
    for tc in ("01:00:02:02", "01:00:02:08", "01:00:02:20"):
        await c("export_frame", f"look at {tc}", target=timeline, timecode=tc)
    after = v1(await look(timeline))
    return {"item": made.get("result"), "keys": keys.get("result") or keys.get("error"), "v1_unchanged": before == after}


async def live() -> tuple[Count, dict[str, Any]]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST", "RESOLVE_STUDIO_MCP_TOOLSETS": "all"}
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "resolve_studio_mcp.server"], env=env)) as (r, w),
        ClientSession(r, w) as s,
    ):
        await s.initialize()

        async def call(tool: str, args: dict[str, Any]) -> dict[str, Any]:
            res = await s.call_tool(tool, args)
            return json.loads(next(c.text for c in res.content if c.type == "text"))

        async def do(tool: str, **args: Any) -> dict[str, Any]:
            d = await call(tool, args)
            return await call(tool, {**args, "dry_run": False, "confirm_token": d["confirm_token"]}) if d.get("confirm_token") else d

        media = (await call("list_media", {}))["result"]["clips"]
        clip = next(m["handle"] for m in media if m["name"] == "rsmcp_test.mov")
        name = f"RSMCP baseline {time.strftime('%H%M%S')}"
        tl = (await do("manage_timeline", action="create", name=name))["result"]
        tl = (tl.get("timeline") or tl)["handle"]
        print("append", (await do("append_clips", clips=[{"clip": clip}], timeline=tl)).get("ok"))
        print("track", (await do("manage_tracks", action="add", track_type="video", timeline=tl)).get("ok"))
        c = Count(call)
        return c, await job(c, tl, lambda t: call("get_timeline", {"timeline": t}))


async def fake() -> tuple[Count, dict[str, Any]]:
    sys.path.insert(0, str(ROOT))
    from resolve_studio_mcp import server
    from resolve_studio_mcp.config import TOOLSETS, Config
    from resolve_studio_mcp.engine import Runtime
    from resolve_studio_mcp.index import CapabilityIndex
    from tests.fake_resolve import App

    tmp, app = Path(tempfile.mkdtemp()), App()
    cfg = Config(projects=["MCP_TEST"], toolsets=TOOLSETS, output_dir=tmp / "out", data_dir=tmp / "data")
    s = server.build(cfg, Runtime(cfg, CapabilityIndex.load(tmp / "index"), lambda: app))
    app.project.current.AddTrack("video")

    async def call(tool: str, args: dict[str, Any]) -> dict[str, Any]:
        out = await s.call_tool(tool, args)
        return json.loads(next(x.text for x in out.content if x.type == "text"))

    c = Count(call)
    return c, await job(c, f"tl:{app.project.current.uid}", lambda t: call("get_timeline", {"timeline": t}))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    c, out = asyncio.run(fake() if ap.parse_args().fake else live())
    print(JOB)
    for n, (tool, note, ok, ms) in enumerate(c.rows, 1):
        print(f"{n:3} {'ok ' if ok else 'NO '} {tool:18} {note} ({ms} ms)")
    print(f"{len(c.rows)} calls, {sum(not r[2] for r in c.rows)} refused")
    print(json.dumps(out, default=str)[:1500])


if __name__ == "__main__":
    main()
