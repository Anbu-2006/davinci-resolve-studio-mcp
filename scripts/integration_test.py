"""Live test on a real DaVinci Resolve Studio. Run it with a licensed Resolve.

    python scripts/integration_test.py            # look only
    python scripts/integration_test.py --write    # also make changes inside MCP_TEST
    python scripts/integration_test.py --write --render --report docs/LIVE_TEST_REPORT.md

It starts the MCP server the way an AI app does and talks to it. It refuses to run unless the open project is named
MCP_TEST (or RSMCP_LIVETEST_PROJECT). All changes happen in new timelines named 'RSMCP ...'. Nothing is deleted outside of
what it made itself. Tools that were not tried are listed as NOT RUN.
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

sys.path.insert(0, str(Path(__file__).parent))
from live_more import MORE_ON_PURPOSE, more  # noqa: E402
from live_network import network  # noqa: E402
from live_pro import pro  # noqa: E402
from live_rest import ON_PURPOSE as REST_ON_PURPOSE  # noqa: E402
from live_rest import rest  # noqa: E402
from live_routes import routes  # noqa: E402

ON_PURPOSE = {**REST_ON_PURPOSE, **MORE_ON_PURPOSE}

PROJECT = os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST")
Call = Callable[..., Awaitable[dict[str, Any]]]


class Run:
    def __init__(self, call: Call, out: Path) -> None:
        self.raw, self.out, self.results = call, out, []
        self.timeline = ""
        self.needs_timeline: set[str] = set()
        self.all_tools: list[str] = []
        self.traps: list[dict[str, str]] = []
        self.pictures: list[tuple[str, float]] = []

    def add(self, label: str, tool: str, good: bool, data: dict[str, Any]) -> None:
        why = (
            "" if good else json.dumps(data.get("error") or {k: v for k, v in data.items() if k != "_images"}, default=str, ensure_ascii=False)[:300]
        )
        self.results.append(
            {"test": label, "tool": tool, "result": "PASS" if good else "FAIL", "verify": data.get("verification") or "", "ms": 0, "why": why}
        )
        print(f"{'PASS' if good else 'FAIL':5} {label}" + (f"  {why}" if why else ""))

    async def call(self, tool: str, **args: Any) -> dict[str, Any]:
        """Dry run, then the real run with its token. The result and the outer answer are put together."""
        if self.timeline and tool in self.needs_timeline and "timeline" not in args:
            args["timeline"] = self.timeline
        data = await self.raw(tool, **args)
        for _ in range(3):
            token = data.get("confirm_token")
            if not token:
                break
            data = await self.raw(tool, **args, dry_run=False, confirm_token=token)
        inner = data.get("result")
        return {**{k: v for k, v in data.items() if k != "result"}, **(inner if isinstance(inner, dict) else {"result": inner})}

    async def test(self, label: str, tool: str, check: Callable[[dict[str, Any]], Any] | None = None, /, **args: Any) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            data = await self.call(tool, **args)
            ok = bool(data.get("ok")) and (check is None or bool(check(data)))
            why = "" if ok else json.dumps(data.get("error") or data, default=str, ensure_ascii=False)[:300]
            code = (data.get("error") or {}).get("code")
            result = (
                "PASS"
                if ok
                else "N/A"
                if code in ("NOT_SUPPORTED_IN_THIS_VERSION", "INDEX_MISSING", "DEPENDENCY_MISSING")
                else "NEEDS_PERSON"  # only the person approves (R5): an unattended run records it and goes on
                if code in ("WAITING_APPROVAL", "NOT_APPROVED")
                else "FAIL"
            )
        except Exception as exc:  # noqa: BLE001
            data, result, why = {}, "ERROR", f"{type(exc).__name__}: {exc}"
        self.results.append(
            {
                "test": label,
                "tool": tool,
                "result": result,
                "verify": data.get("verification") or "",
                "ms": round((time.perf_counter() - t0) * 1000),
                "why": why,
            }
        )
        print(f"{result:5} {label}" + (f"  {why}" if why else ""))
        return data

    # ---------------------------------------------------------------- look only
    async def look(self) -> None:
        await self.test("open timelines", "state_snapshot")
        await self.test("search", "find", kind="clips")
        await self.test("names of methods", "capabilities", query="marker")
        await self.test("title templates", "fusion_templates", action="list")
        await self.test("looks", "look_library", action="list")
        await self.test("plan schema", "edit_plan", action="schema")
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
        item = tl["tracks"]["video"][0]["items"][0]["handle"] if tl.get("tracks") else ""
        if not str(item).startswith("ti:"):
            return
        self.timeline = tl["handle"]
        await self.test("markers", "edit_markers", verified, action="add", markers=[{"frame": 10, "color": "Red", "name": "a"}])
        await self.test("delete marker asks first", "edit_markers", None, action="delete_frames", frames=[10])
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
        await self.test("zoom with keyframes", "clip_zoom", verified, item=item, keys=[{"frame": 0, "zoom": 1}, {"frame": 20, "zoom": 1.2}])
        await self.test("review pictures", "review", lambda d: d["_images"], action="frames", max_pictures=2)
        await self.test("snapshot", "timeline_versions", lambda d: d["snapshot"], action="snapshot")
        await self.test("report", "export_execution_report", lambda d: Path(d["file"]).is_file())
        await self.plan(clip, stamp)
        await self.measure_traps(handle, item)
        await self.test("other project is protected", "project_manager", None, action="delete", name="__does_not_exist__")
        self.results[-1]["result"] = "PASS" if "PROJECT_NOT_ALLOWED" in self.results[-1]["why"] else "FAIL"
        print(f"{self.results[-1]['result']:5} ^ being refused is what this test wants")

    async def plan(self, clip: Path, stamp: str) -> None:
        """A ten-clip plan: validate, dry run, apply, compare; the timeline it is based on must stay as it was."""
        plan = {
            "meta": {"plan_version": "1.0", "goal": "live test", "video_type": "other"},
            "target": {"timeline_name": f"RSMCP {stamp} plan", "fps": 24, "width": 1280, "height": 720, "based_on": self.timeline},
            "sources": [{"id": "a", "path": str(clip), "fps": 24, "license": {"type": "own"}}],
            "clips": [
                {
                    "id": f"c{n}",
                    "source": "a",
                    "src_in": n * 20,
                    "src_out": n * 20 + 20,
                    "record": n * 20,
                    "track": {"type": "video", "index": 1},
                    "media": "video",
                    "reason": f"part {n}",
                }
                for n in range(10)
            ],
            "titles": [{"template": "Text+", "text": "Plan", "start": 10, "duration": 48, "track": 2}],
            "markers": [{"frame": 100, "name": "middle"}],
        }
        dry = await self.test(
            "plan: dry run", "edit_plan", lambda d: d["confirm_token"] if "confirm_token" in d else d["valid"], action="dry_run", plan=plan
        )
        token = dry.get("confirm_token")
        if token:
            await self.test(
                "plan: ten clips applied, original untouched",
                "edit_plan",
                lambda d: not d["differences"] and d["original_untouched"],
                action="apply",
                plan=plan,
                confirm_token=token,
            )

    async def measure_traps(self, clip: str, item: str) -> None:
        """Write down what Resolve really does. These are measurements, not passes or failures."""

        async def note(trap: str, tool: str, **args: Any) -> dict[str, Any]:
            try:
                d = await self.call(tool, **args)
            except Exception as exc:  # noqa: BLE001 - write it down and go on
                self.traps.append({"trap": trap, "found": f"{type(exc).__name__}: {exc}"[:300]})
                return {}
            said = json.dumps(
                d.get("result", d.get("error", {}).get("message") if isinstance(d.get("error"), dict) else d.get("changes")), default=str
            )
            self.traps.append({"trap": trap, "found": f"ok={d.get('ok')} {said}"[:300]})
            return d

        await note("SetPosition with a plain number", "call", object_path=item, method="SetPosition", args=[90000])
        await note("SetPosition with {'startFrame'}", "call", object_path=item, method="SetPosition", args=[{"startFrame": 90000}])
        await note(
            "MoveItems with items and a position",
            "call",
            object_path="timeline",
            method="MoveItems",
            args=[[{"$handle": item}], {"startFrame": 90100}],
        )
        before = await self.call("get_timeline")
        await note("append over an existing clip", "append_clips", clips=[{"clip": clip, "in_frame": 0, "out_frame": 20, "record_frame": 90105}])
        after = await self.call("get_timeline")
        counts = [sum(len(t["items"]) for t in x.get("tracks", {}).get("video", [])) for x in (before, after)]
        self.traps.append({"trap": "append over an existing clip: clips before and after", "found": str(counts)})
        await note("ExportFrame at 0", "export_frame", frame=0)
        await note("ExportFrame at the absolute start frame", "export_frame", frame=86400)
        await note("SetProperties when keyframes exist", "set_item", items=[item], properties={"ZoomX": 1.5})
        await note("ExportCurrentFrameAsStill", "export_current_frame")
        otio = self.out / "trap.otio"
        await note("export for the import test", "interchange", action="export", format="otio", path=str(otio))
        await note("ImportTimelineFromFile with a name that exists", "interchange", action="import", path=str(otio))
        one = await self.call(
            "append_clips", clips=[{"clip": clip, "in_frame": 0, "out_frame": 24}], new_timeline=f"RSMCP end {time.strftime('%H%M%S')}"
        )
        self.traps.append(
            {
                "trap": "length of frames 0 to 24 (24 = our reading of endFrame is right)",
                "found": json.dumps(one.get("items") or one.get("verify"), default=str)[:200],
            }
        )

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
                "result": "PASS"
                if data.get("check", {}).get("status") == "verified"
                else "NEEDS_PERSON"
                if self.results[-1]["result"] == "NEEDS_PERSON"  # the render waited for the person's approval
                else "FAIL",
                "ms": 0,
                "why": json.dumps(data.get("check") or {}, default=str),
            }
        )

    # ---------------------------------------------------------------- report
    def private(self, text: str) -> str:
        """The report is published: no folder of this computer's user in it."""
        for form in (str(Path.home()), str(Path.home()).replace("\\", "\\\\"), Path.home().as_posix()):
            text = text.replace(form, "~")
        return text

    def report(self, version: str) -> Path:
        from resolve_studio_mcp import registry

        count = {k: sum(r["result"] == k for r in self.results) for k in ("PASS", "FAIL", "ERROR", "N/A", "NEEDS_PERSON")}
        lines = [
            "# LIVE_TEST_REPORT",
            "",
            f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
            f"- Resolve: {version}",
            f"- Python: {platform.python_version()}",
            f"- System: {platform.platform()}",
            f"- Tools tried: {len({r['tool'] for r in self.results} & set(self.all_tools))} of {len(registry.load_all())}",
            "",
            "Counted by the script: " + ", ".join(f"{k} {v}" for k, v in count.items()),
            "",
            "| Test | Tool | Result | Read back | ms | Why |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {r['test']} | {r['tool']} | {r['result']} | {r.get('verify', '')} | {r['ms']} | {r['why'].replace('|', '/')[:200]} |"
            for r in self.results
        ]
        tried = {r["tool"] for r in self.results}
        lines += [
            "",
            "## Measured behaviour",
            "",
            "| What | Found |",
            "|---|---|",
            *[f"| {t['trap']} | {t['found'].replace('|', '/')} |" for t in self.traps],
        ]
        if self.pictures:
            lines += [
                "",
                "## Pictures before and after",
                "",
                "The number is the mean difference of the exported frames (0 to 765).",
                "",
                "![before and after](live_routes.jpg)",
                "",
            ]
            lines += ["| What | Difference |", "|---|---|", *[f"| {n} | {v} |" for n, v in self.pictures]]
        left = [t for t in self.all_tools if t not in tried and t not in ON_PURPOSE]
        lines += ["", "## Tools not tried in this run (NOT RUN)", "", ", ".join(left) or "none"]
        switched_off = sorted(set(registry.load_all()) - set(self.all_tools))
        lines += ["", "## Tools switched off by the settings of this run (NOT RUN)", "",
                  "Keys, menus and the screen need RESOLVE_STUDIO_MCP_ENABLE_UI (and --screen); downloads need ENABLE_NETWORK (and --network).",
                  "", ", ".join(switched_off) or "none"]  # fmt: skip
        lines += ["", "## Tools left out on purpose (NOT RUN)", "", "| Tool | Why |", "|---|---|"]
        lines += [f"| {k} | {v} |" for k, v in ON_PURPOSE.items() if k not in tried]
        path = self.out / "LIVE_TEST_REPORT.md"
        path.write_text(self.private("\n".join(lines)) + "\n", encoding="utf-8", newline="\n")
        facts = {"version": version, "counts": count, "results": self.results, "not_tried": left, "left_out": ON_PURPOSE,
                 "switched_off": switched_off}  # fmt: skip
        (self.out / "results.json").write_text(self.private(json.dumps(facts, indent=1, default=str)), encoding="utf-8", newline="\n")
        return path


def not_run_report() -> str:
    """What the report says until somebody ran the live test."""
    return "\n".join(
        [
            "# LIVE_TEST_REPORT",
            "",
            "**NOT RUN.** Nothing here was checked on a real DaVinci Resolve yet. All tests so far use a stand-in for Resolve.",
            "",
            "To run it, open an empty project named `MCP_TEST` in Resolve Studio, then:",
            "",
            "    python scripts/integration_test.py --write --render --report docs/LIVE_TEST_REPORT.md",
            "",
            'This replaces the file. Only results listed in it may be called "checked live" in the README and the changelog.',
            "",
        ]
    )


async def run_all(
    call: Call, out: Path, write: bool, render: bool, tools: list[Any] | None = None, screen: bool = False, online: bool = False
) -> int:
    status = await call("status")
    status = {**status, **(status.get("result") or {})}
    project = (status.get("resolve") or {}).get("project")
    if project != PROJECT:
        print(f"Open (or make) an empty project named {PROJECT} in Resolve first. Now: {project or status.get('problem', {}).get('message')}")
        return 2
    run = Run(call, out)
    for t in tools or []:
        run.all_tools.append(t.name)
        if {"timeline", "dry_run"} <= set(t.inputSchema.get("properties", {})) or t.name == "review":
            run.needs_timeline.add(t.name)
    await run.look()
    for name, wanted, part in (
        ("changes", write, run.write),
        ("pro upgrade", write, lambda: pro(run, render)),
        ("other tools", write, lambda: rest(run)),
        ("the rest of the tools", write, lambda: more(run)),
        ("render", render, run.render),
        ("all ways", screen, lambda: routes(run)),
        ("internet", online, lambda: network(run)),
    ):
        try:
            if wanted:
                await part()
        except Exception as exc:  # noqa: BLE001 - the report is written in any case, and says what stopped it
            run.results.append({"test": f"{name}: stopped early", "tool": "", "result": "ERROR", "ms": 0, "why": f"{type(exc).__name__}: {exc}"})
            print("ERROR", name, exc)
    r = status["resolve"]
    print("\nReport:", run.report(f"{r['product']} {r['version']}"))
    return 0 if all(x["result"] in ("PASS", "N/A", "NEEDS_PERSON") or x.get("known") for x in run.results) else 1


async def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--write", action="store_true", help="also make changes inside MCP_TEST")
    ap.add_argument("--render", action="store_true", help="also render a short file")
    ap.add_argument("--screen", action="store_true", help="also try keys, menus, the mouse and jobs inside Resolve")
    ap.add_argument("--network", action="store_true", help="also download one short clip, and ask to start Resolve")
    ap.add_argument("--report", type=Path, help="also copy the report to this file")
    ap.add_argument("--not-run", action="store_true", help="only write the NOT RUN report to --report, without Resolve")
    ap.add_argument("--out", type=Path, default=Path.home() / "Documents" / "resolve-studio-mcp" / "livetest")
    args = ap.parse_args()
    if args.not_run:
        if not args.report:
            ap.error("--not-run needs --report")
        args.report.write_text(not_run_report(), encoding="utf-8", newline="\n")
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {
        **os.environ,
        "RESOLVE_STUDIO_MCP_PROJECTS": PROJECT,
        "RESOLVE_STUDIO_MCP_TOOLSETS": "all",
        "RESOLVE_STUDIO_MCP_ALLOWED_DIRS": str(args.out),
        **({"RESOLVE_STUDIO_MCP_ENABLE_NETWORK": "1", "RESOLVE_STUDIO_MCP_ALLOW_LAUNCH": "1"} if args.network else {}),
        **({"RESOLVE_STUDIO_MCP_ENABLE_UI": "1", "RESOLVE_STUDIO_MCP_ENABLE_SCRIPT": "1"} if args.screen else {}),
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

        code = await run_all(call, args.out, args.write, args.render, (await s.list_tools()).tools, args.screen, args.network)
        made = args.out / "LIVE_TEST_REPORT.md"
        if args.report and made.is_file():
            shutil.copy2(made, args.report)
            if (args.out / "live_routes.jpg").is_file() and args.screen:
                shutil.copy2(args.out / "live_routes.jpg", args.report.parent / "live_routes.jpg")
        return code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
