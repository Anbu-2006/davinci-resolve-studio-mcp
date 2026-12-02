"""Live test on a real DaVinci Resolve Studio. Run it with a licensed Resolve.

    python scripts/integration_test.py            # look only
    python scripts/integration_test.py --write    # also make changes inside MCP_TEST
    python scripts/integration_test.py --write --render

It starts the MCP server the way an AI app does and talks to it. It refuses to run unless the open project is named
MCP_TEST. All changes happen in new timelines named 'RSMCP ...'. Nothing is deleted outside of what it made itself.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

PROJECT = "MCP_TEST"
Call = Callable[..., Awaitable[dict[str, Any]]]


class Run:
    def __init__(self, call: Call, out: Path) -> None:
        self.call, self.out, self.results = call, out, []

    async def test(self, label: str, tool: str, check: Callable[[dict[str, Any]], Any] | None = None, /, **args: Any) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            data = await self.call(tool, **args)
            ok = bool(data.get("ok")) and (check is None or bool(check(data)))
            why = "" if ok else json.dumps(data.get("error") or data, default=str, ensure_ascii=False)[:300]
            result = "PASS" if ok else ("N/A" if data.get("error", {}).get("code") == "NOT_SUPPORTED_IN_THIS_VERSION" else "FAIL")
        except Exception as exc:  # noqa: BLE001
            data, result, why = {}, "ERROR", f"{type(exc).__name__}: {exc}"
        self.results.append({"test": label, "tool": tool, "result": result, "ms": round((time.perf_counter() - t0) * 1000), "why": why})
        print(f"{result:5} {label}" + (f"  {why}" if why else ""))
        return data

    # ---------------------------------------------------------------- look only
    async def look(self) -> None:
        await self.test("connected to Studio", "status", lambda d: d["connected"] and "Studio" in d["resolve"]["product"])
        await self.test("guide", "guide", topic="edit")
        await self.test("page", "get_page")
        await self.test("projects", "list_projects")
        await self.test("project settings", "get_project_settings", contains="timeline")
        await self.test("drives", "browse_storage")
        await self.test("media pool", "list_media")
        await self.test("timelines", "list_timelines")
        await self.test("render options", "get_render_info", what="options")
        await self.test("formats", "get_render_info", lambda d: d["formats"], what="formats")
        await self.test("effects list", "clip_effects", lambda d: d["items"], action="available", limit=3)
        await self.test("gallery", "gallery", action="list")
        await self.test("color groups", "color_groups")
        await self.test("photo albums", "get_photos")

    # ---------------------------------------------------------------- changes inside MCP_TEST
    def media(self) -> Path | None:
        clip = self.out / "rsmcp_test.mov"
        exe = shutil.which("ffmpeg")
        if not clip.is_file() and exe:
            subprocess.run(
                [
                    exe,
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=1280x720:rate=24:duration=10",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=10",
                    "-c:v",
                    "prores_ks",
                    "-c:a",
                    "pcm_s16le",
                    str(clip),
                ],
                check=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
            )
        return clip if clip.is_file() else None

    async def write(self) -> None:
        verified = lambda d: d["verify"] == "verified" or d["verify"]["status"] == "verified"  # noqa: E731
        stamp = time.strftime("%H%M%S")
        clip = self.media()
        if clip is None:
            print("ffmpeg was not found, so no test clip could be made: put a clip named rsmcp_test.mov into", self.out)
            return
        await self.test("backup", "project_backup", lambda d: Path(d["backup"]).is_file())
        await self.test("new bin", "manage_media", action="create_bin", name=f"RSMCP {stamp}", target="root")
        got = await self.test("import", "import_media", lambda d: d["count"] == 1, paths=[str(clip)], folder=f"RSMCP {stamp}")
        if not got.get("imported"):
            return
        handle = got["imported"][0]["handle"]
        await self.test(
            "clip metadata", "set_clip", lambda d: d["results"]["metadata"]["status"] == "verified", clip=handle, metadata={"Comments": "rsmcp"}
        )
        await self.test(
            "rough cut",
            "append_clips",
            verified,
            new_timeline=f"RSMCP {stamp}",
            clips=[{"clip": handle, "in_frame": 0, "out_frame": 48}, {"clip": handle, "in_frame": 96, "out_frame": 144}],
        )
        tl = await self.test("timeline", "get_timeline", lambda d: d["tracks"]["video"][0]["clips"] == 2)
        item = tl["tracks"]["video"][0]["items"][0]["handle"] if tl.get("tracks") else "current"
        await self.test("markers", "edit_markers", verified, action="add", markers=[{"frame": 10, "color": "Red", "name": "a"}])
        await self.test("delete marker asks first", "edit_markers", None, action="delete_frames", frames=[10], confirm=True)
        await self.test(
            "zoom",
            "set_item",
            lambda d: d["items"][0]["results"]["properties"]["status"] == "verified",
            items=[item],
            properties={"ZoomX": 1.2, "ZoomY": 1.2},
        )
        await self.test("speed", "set_item", lambda d: d["items"][0]["results"]["speed"]["status"] == "verified", items=[item], speed_percent=50)
        await self.test("CDL", "set_grade", lambda d: d["results"]["cdl"]["status"] == "verified", item=item, slope=[1.1, 1.0, 0.9], saturation=1.2)
        await self.test("node label", "set_grade", lambda d: d["results"]["label"]["status"] == "verified", item=item, label="RSMCP")
        await self.test("Fusion comp", "fusion_comps", lambda d: d["count_now"] == d["count_before"] + 1, action="add", item=item)
        await self.test("Fusion tool", "edit_fusion", lambda d: d["added"], op="add_tool", item=item, tool_id="TextPlus", new_name="RSMCPText")
        await self.test(
            "Fusion input",
            "edit_fusion",
            lambda d: d["all_verified"],
            op="set_inputs",
            item=item,
            tool_name="RSMCPText",
            inputs={"StyledText": "RSMCP", "Size": 0.1},
        )
        await self.test("effect", "clip_effects", verified, action="add", item=item, category="fusion", effect=await self.first_effect())
        await self.test(
            "title",
            "insert_element",
            lambda d: d["text"]["StyledText"]["status"] == "verified",
            kind="fusion_title",
            name="Text+",
            text="Hello",
            timecode="01:00:05:00",
        )
        await self.test("picture of the viewer", "export_current_frame", lambda d: d["_images"])
        await self.test("picture of a frame", "export_frame", lambda d: d["_images"], frame=12)
        await self.test("contact sheet", "contact_sheet", lambda d: d["_images"], frames=[0, 24, 48])
        await self.test("export OTIO", "interchange", lambda d: d["exists"], action="export", format="otio", path=str(self.out / f"t{stamp}.otio"))
        await self.test("vertical copy", "reframe_timeline", None, name=f"RSMCP {stamp} 9x16", smart_reframe=False)
        await self.test("other project is protected", "project_manager", None, action="delete", name="__does_not_exist__", confirm=True)
        self.results[-1]["result"] = "PASS" if "PROJECT_NOT_ALLOWED" in self.results[-1]["why"] else "FAIL"

    async def first_effect(self) -> str:
        data = await self.call("clip_effects", action="available", limit=500)
        return next((e["id"] for e in data.get("items", []) if e.get("category") == "fusion"), "")

    async def render(self) -> None:
        data = await self.test(
            "render", "render_timeline", None, format="mp4", codec="H264", file_name=f"rsmcp_{time.strftime('%H%M%S')}", wait_seconds=45
        )
        for _ in range(20):
            if data.get("finished") or not data.get("job_id"):
                break
            data = await self.test("render goes on", "render_timeline", None, job_id=data["job_id"], wait_seconds=45)
        self.results.append(
            {
                "test": "rendered file is there",
                "tool": "render_timeline",
                "result": "PASS" if data.get("check", {}).get("status") == "verified" else "FAIL",
                "ms": 0,
                "why": json.dumps(data.get("check") or {}, default=str),
            }
        )

    # ---------------------------------------------------------------- report
    def report(self, version: str) -> Path:
        count = {k: sum(r["result"] == k for r in self.results) for k in ("PASS", "FAIL", "ERROR", "N/A")}
        lines = [
            "# LIVE_TEST_REPORT",
            "",
            f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
            f"- Resolve: {version}",
            f"- System: {platform.platform()}",
            "",
            "Counted by the script: " + ", ".join(f"{k} {v}" for k, v in count.items()),
            "",
            "| Test | Tool | Result | ms | Why |",
            "|---|---|---|---|---|",
        ]
        lines += [f"| {r['test']} | {r['tool']} | {r['result']} | {r['ms']} | {r['why'].replace('|', '/')[:200]} |" for r in self.results]
        path = self.out / "LIVE_TEST_REPORT.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path


async def run_all(call: Call, out: Path, write: bool, render: bool) -> int:
    status = await call("status")
    project = (status.get("resolve") or {}).get("project")
    if project != PROJECT:
        print(f"Open (or make) an empty project named {PROJECT} in Resolve first. Now: {project or status.get('problem', {}).get('message')}")
        return 2
    run = Run(call, out)
    await run.look()
    if write:
        await run.write()
    if render:
        await run.render()
    r = status["resolve"]
    print("\nReport:", run.report(f"{r['product']} {r['version']}"))
    return 0 if all(x["result"] in ("PASS", "N/A") for x in run.results) else 1


async def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--write", action="store_true", help="also make changes inside MCP_TEST")
    ap.add_argument("--render", action="store_true", help="also render a short file")
    ap.add_argument("--out", type=Path, default=Path.home() / "Documents" / "resolve-studio-mcp" / "livetest")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {
        **os.environ,
        "RESOLVE_STUDIO_MCP_PROJECTS": PROJECT,
        "RESOLVE_STUDIO_MCP_TOOLSETS": "all",
        "RESOLVE_STUDIO_MCP_ALLOWED_DIRS": str(args.out),
    }
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "resolve_studio_mcp.server"], env=env)) as (r, w),
        ClientSession(r, w) as s,
    ):
        await s.initialize()

        async def call(tool: str, **kw: Any) -> dict[str, Any]:
            res = await s.call_tool(tool, kw)
            data = json.loads(next(c.text for c in res.content if c.type == "text"))
            data["_images"] = [c for c in res.content if c.type == "image"]
            return data

        return await run_all(call, args.out, args.write, args.render)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
