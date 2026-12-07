"""Third part of the live test: every way to work (scripts, files, Fusion, keys, menus, screen, jobs inside Resolve, outside programs),
with pictures before and after. Used by integration_test.py --screen. Needs the mouse and keys: leave the computer alone while it runs."""

from __future__ import annotations

import base64
import io
import time
from pathlib import Path
from typing import Any

SMALL = (320, 180)
PAGE = (  # loads nothing from the internet
    '<!doctype html><html><body style="margin:0;background:transparent"><div data-composition-id="root" data-width="1280" data-height="720" '
    'data-start="0" data-duration="3" style="position:relative;width:1280px;height:720px;overflow:hidden"><h1 class="clip" data-start="0" '
    'data-duration="3" data-track-index="0" style="color:#fff">Hi</h1></div><script>const c={duration:()=>3,seek(){},pause(){},play(){},'
    "time:()=>0,totalTime(){return 0},paused:()=>true};window.__timelines={root:c};</script></body></html>"
)


def ok(d: dict[str, Any]) -> bool:
    return d.get("verification") in (None, "verified", "unverifiable") and d.get("verify") in (None, "verified", "unverifiable")


async def routes(run: Any) -> None:
    from PIL import Image, ImageChops, ImageDraw, ImageStat

    clip_file, out, pairs = run.out / "rsmcp_test.mov", run.out, []
    res = await run.call("import_media", paths=[str(clip_file)])
    clip = res["imported"][0]["handle"]

    async def t(label: str, tool: str, check: Any = ok, /, **args: Any) -> dict[str, Any]:
        return await run.test(label, tool, check, **args)

    async def job(label: str, tool: str, check: Any, /, **args: Any) -> dict[str, Any]:
        d = await run.call(tool, **args)
        for _ in range(20):
            if not (d.get("job_id") and d.get("finished") is False):
                break
            d = await run.call(tool, job_id=d["job_id"], wait_seconds=45)
        run.add(label, tool, bool(d.get("ok")) and bool(check(d)), d)
        return d

    def note(label: str, tool: str, good: bool, why: Any = "") -> None:
        run.add(label, tool, good, {"error": {"message": str(why)}})

    async def fresh(frames: int = 96) -> tuple[str, str]:
        d = await run.call(
            "append_clips", new_timeline=f"RSMCP routes {time.strftime('%H%M%S')}", clips=[{"clip": clip, "in_frame": 0, "out_frame": frames}]
        )
        tl = d["timeline"]["handle"]
        run.timeline = tl
        made.append(tl)
        g = await run.call("get_timeline", timeline=tl)
        return tl, g["tracks"]["video"][0]["items"][0]["handle"]

    async def spans(kind: str = "video") -> list[tuple[int, int, int]]:
        g = await run.call("get_timeline", timeline=run.timeline)
        return sorted(
            (n + 1, i["start"] - g["start_frame"], i["end"] - g["start_frame"]) for n, k in enumerate(g["tracks"][kind]) for i in k["items"]
        )

    async def picture(frame: int = 30) -> Any:
        d = await run.call("export_frame", target=run.timeline, frame=frame)
        return Image.open(io.BytesIO(base64.b64decode(d["_images"][0].data))).convert("RGB")

    def differ(label: str, tool: str, a: Any, b: Any, low: float, high: float = 999) -> None:
        value = round(sum(ImageStat.Stat(ImageChops.difference(a, b.resize(a.size))).mean), 2)
        pairs.append((label, a, b, value))
        note(f"{label}: picture difference {value}", tool, low <= value <= high, f"wanted {low} to {high}")

    made: list[str] = []
    await t("open ways", "routes", lambda d: d["keys_and_menus"]["window_found"] and not d["temporary_keyboard_preset_left_over"])
    # ------------------------------------------------------------ scripts
    await fresh()
    await t("way: scripts - split", "perform", lambda d: d["via"] == "api" and ok(d), operation="split", frame=40)
    note("split: the two pieces meet", "perform", await spans() == [(1, 0, 40), (1, 40, 96)], await spans())
    snaps = await run.call("timeline_versions", action="list", timeline=run.timeline)
    await t("way: keys - undo back to the snapshot", "perform", ok, operation="undo", snapshot=snaps["snapshots"][0]["snapshot"])
    note("undo: one clip again", "perform", await spans() == [(1, 0, 96)], await spans())
    await t("way: scripts built from parts - insert", "timeline_edit", ok, action="insert", frame=40, clip=clip, in_frame=0, out_frame=10)
    note("insert: length", "timeline_edit", (await spans())[-1][2] == 106, await spans())
    await t("collect clips by rule", "gather_clips", lambda d: d["found"] >= 1, where={"Type": "Video + Audio"})
    # ------------------------------------------------------------ the next way takes over
    await fresh(24)
    await run.call("insert_element", kind="fusion_title", name="Text+", text="Cut me", timecode="01:00:00:00", timeline=run.timeline)
    await t(
        "way: scripts cannot cut a title, the razor key does",
        "perform",
        lambda d: d["via"] == "keyboard" and d["tried_before"][0]["via"] == "api",
        operation="split",
        frame=12,
    )
    # ------------------------------------------------------------ files
    _, item = await fresh()
    base = await picture()
    await t("way: file - build the grade files", "grade_library", lambda d: d["verify"] == "verified", action="build", item=item)
    await t("way: file - grade", "grade_library", ok, action="apply", name="black_white", item=item)
    differ("grade file black_white", "grade_library", base, await picture(), 2)
    await run.call("grade_library", action="apply", name="neutral", item=item, timeline=run.timeline)
    cdl = out / "half.cdl"
    cdl.write_text("<CC><SOPNode><Slope>0.5 0.5 0.5</Slope><Offset>0 0 0</Offset><Power>1 1 1</Power></SOPNode></CC>")
    await t("way: file - CDL", "file_apply", ok, path=str(cdl), item=item)
    differ("CDL file", "file_apply", base, await picture(), 20)
    await run.call("grade_library", action="apply", name="neutral", item=item, timeline=run.timeline)
    await t("log LUTs", "look_library", ok, action="install")
    await t("way: file - S-Log3 LUT", "set_grade", ok, item=item, lut="resolve-studio-mcp/looks/slog3_to_rec709.cube")
    differ("S-Log3 to Rec.709", "set_grade", base, await picture(), 5)
    await run.call("set_grade", item=item, lut="", timeline=run.timeline)
    # ------------------------------------------------------------ Fusion
    _, item = await fresh()
    await run.call("fusion_comps", action="add", item=item, timeline=run.timeline)
    macro = out / "m.setting"
    macro.write_text("{\n\tTools = ordered() {\n\t\tRSMCPBlur = Blur {\n\t\t\tInputs = { XBlurSize = Input { Value = 20, }, },\n\t\t},\n\t},\n}\n")
    await t("way: Fusion macro file", "file_apply", lambda d: d["added"] == ["RSMCPBlur"], path=str(macro), item=item)
    await run.call("edit_fusion", op="add_tool", item=item, tool_id="Transform", tool_name="Swing", timeline=run.timeline)
    await t(
        "way: Fusion expression",
        "fusion_call",
        lambda d: d["verify"] == "verified",
        method="SetExpression",
        tool_name="Swing",
        input_id="Angle",
        args=["sin(time/10)*20"],
        item=item,
    )
    await run.call("fusion_comps", action="add", item=item, timeline=run.timeline)
    await t(
        "way: Fusion script",
        "run_fusion_script",
        lambda d: "RSMCPScript" in d["tools"],
        item=item,
        code='comp:AddTool("Blur"):SetAttrs({TOOLS_Name = "RSMCPScript"})',
    )
    # ------------------------------------------------------------ a title file for Resolve's own list; removed again
    put = await run.call("install_fusion_template", path=str(macro), category="Titles")
    there = Path(put.get("installed") or "?")
    note(
        "template: the file is in Resolve's folder",
        "install_fusion_template",
        bool(put.get("ok")) and there.is_file() and there.read_text() == macro.read_text(),
        put,
    )
    if put.get("ok"):
        there.unlink()
    # ------------------------------------------------------------ brief and edit job: this client cannot ask a person
    wish = {
        "goal": "A live test film",
        "video_type": "other",
        "target_seconds": 4,
        "sources": [str(clip_file)],
        "deliverables": [{"name": "wide", "width": 1280, "height": 720, "fps": 24}],
    }
    film = await t("brief: create", "brief", lambda d: d["job"], action="create", name="live-test", brief=wish)
    no = await run.call("brief", action="approve", job=film.get("job", ""), user_said="yes")
    note("brief: the AI alone cannot approve", "brief", (no.get("error") or {}).get("code") == "CONFIRMATION_REQUIRED", no.get("error"))
    await t("edit job: status", "edit_job", lambda d: d["next"].startswith("brief action=approve"), action="status", job=film.get("job", ""))
    blocked = await run.call("edit_job", action="analyze", job=film.get("job", ""))
    note(
        "edit job: nothing happens without the approval",
        "edit_job",
        (blocked.get("error") or {}).get("code") == "CONFIRMATION_REQUIRED",
        blocked.get("error"),
    )
    # ------------------------------------------------------------ keys and menus
    _, item = await fresh()
    await run.call("playhead", timecode="01:00:02:00")
    await t("way: menu - razor", "menu", lambda d: d["verify"] == "verified", action="choose", path=["Timeline", "Razor"], page="edit")
    note("menu razor: cut", "menu", (1, 0, 48) in await spans(), await spans())
    await t("way: menu - undo", "menu", None, action="undo", times=1, page="edit")
    await run.call("playhead", timecode="01:00:01:00")
    await t("way: key - razor", "keyboard_command", None, action="press", command="editBladeRazor", page="edit")
    note("key razor: cut", "keyboard_command", (1, 0, 24) in await spans(), await spans())
    # ------------------------------------------------------------ jobs inside Resolve
    await t("install the script", "run_inside", ok, action="install")
    await t("way: signed job inside Resolve", "run_inside", lambda d: d["result"]["inside_resolve"], action="run", job="ping")
    await t("Fusion page action", "fusion_action", None, op="list", query="undo")
    # ------------------------------------------------------------ screen
    _, item = await fresh()
    await t("look at the window", "ui_look", lambda d: bool(d["_images"]), page="color")
    await t("find parts by name", "ui_locate", lambda d: d["found"] > 5, query="Button", page="edit")
    await t("way: screen - a key", "ui_screen", lambda d: d["timeline_changed"], action="key", text="Ctrl+B", page="edit")
    await t("way: screen - undo", "ui_screen", None, action="key", text="Ctrl+Z", page="edit")
    # ------------------------------------------------------------ outside programs
    size = {"width": 1280, "height": 720, "fps": 24, "duration": 3}
    tl, item = await fresh(72)
    base = await picture()
    title = {"kind": "title", "text": "Version one", **size}
    one = await job(
        "way: outside - title (pil)",
        "external_render",
        lambda d: d["verify"] == "verified" and d["transparent"],
        engine="pil",
        slot="live_title",
        spec=title,
    )
    card = (await run.call("import_media", paths=[one["file"]]))["imported"][0]["handle"]
    await run.call("manage_tracks", action="add", track_type="video", timeline=tl)
    start = (await run.call("get_timeline", timeline=tl))["start_frame"]
    await run.call(
        "append_clips", timeline=tl, clips=[{"clip": card, "track": 2, "record_frame": start, "media": "video", "in_frame": 0, "out_frame": 72}]
    )
    first = await picture()
    differ("title over the picture", "external_render", base, first, 1, 150)
    two = await job(
        "second version",
        "external_render",
        lambda d: d["version"] > one["version"],
        engine="pil",
        slot="live_title",
        spec={**title, "text": "Second version\nwith two lines"},
    )
    await t("way: outside - replace the version", "manage_media", None, action="replace", clips=[card], path=two["file"])
    time.sleep(1.5)
    differ("second version in the same place", "external_render", first, await picture(), 1)
    await job(
        "transparent lower third",
        "render_overlay",
        lambda d: d["verify"] == "verified",
        spec={"html": PAGE, "width": 1280, "height": 720, "fps": 24, "duration": 3},
        file_name="rsmcp_overlay",
    )
    for engine, spec in (("ffmpeg", {"source": "gradient"}), ("hyperframes", {"html": PAGE})):
        await job(
            f"way: outside - {engine}",
            "external_render",
            lambda d: d["verify"] == "verified",
            engine=engine,
            slot=f"live_{engine}",
            spec={**spec, **size},
        )
    for engine, name in (("blender", "cube.blend"), ("manim", "scene.py")):
        if (out / name).is_file():
            more = {"blend": str(out / name)} if engine == "blender" else {"script": str(out / name), "scene": "Demo"}
            await job(
                f"way: outside - {engine}",
                "external_render",
                lambda d: d["verify"] == "verified",
                engine=engine,
                slot=f"live_{engine}",
                spec={**more, **size, "duration": 1},
            )
    await job(
        "speed ramp (frames counted)",
        "retime_media",
        lambda d: d["verify"] == "verified",
        source=str(clip_file),
        parts=[{"start": 0, "end": 2, "speed": 2.0}, {"start": 2, "end": 3, "speed": 0.5}],
    )
    # ------------------------------------------------------------ render in place
    await run.call("set_grade", item=item, slope=[0.4, 0.4, 0.4], timeline=tl)
    graded = await picture(20)
    await job("render in place", "render_in_place", lambda d: d["verify"] == "verified", item=item, timeline=tl, wait_seconds=45)
    differ("render in place looks the same", "render_in_place", graded, await picture(20), 0, 3)

    # ------------------------------------------------------------ pictures for the report
    sheet = Image.new("RGB", (SMALL[0] * 2 + 10, (SMALL[1] + 24) * len(pairs)), "white")
    d = ImageDraw.Draw(sheet)
    for k, (label, a, b, value) in enumerate(pairs):
        y = k * (SMALL[1] + 24)
        d.text((4, y + 6), f"{label}: before and after, difference {value}", fill="black")
        sheet.paste(a.resize(SMALL), (0, y + 24))
        sheet.paste(b.resize(SMALL), (SMALL[0] + 10, y + 24))
    sheet.save(Path(out) / "live_routes.jpg", quality=80)
    run.pictures = [(label, value) for label, _, _, value in pairs]
    await run.call("open_page", page="edit")
    for tl in made:
        await run.call("manage_timeline", action="delete", timeline=tl)
    run.timeline = ""
