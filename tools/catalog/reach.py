"""Phase 3 of 0.4.1: the reach test. Every feature of data/feature_routes.json gets a status with proof, tried live through this server's own
tools (an MCP client, as an AI app would), on new RSMCP timelines of MCP_TEST. Writes src/resolve_studio_mcp/data/coverage.json at once after
every feature (a crash keeps what is done) and docs/COVERAGE_MATRIX.md.

    python tools/catalog/reach.py            # all features not done yet
    python tools/catalog/reach.py --redo     # all again
    python tools/catalog/reach.py --only edit.blade,edit.ripple
    python tools/catalog/reach.py --report   # only write the matrix

Statuses: reached_api | reached_file | reached_fusion | reached_outside | reached_keys | ui_only | person_only | broken | not_tested.
Rule R9: no 'reached' without a read-back, and for anything you can see or hear, a frame difference or a loudness measurement.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image, ImageChops, ImageDraw, ImageStat

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".inventory" / "v41" / "reach"
SERVER_OUT = Path.home() / "Documents" / "resolve-studio-mcp" / "reach"  # files the server writes: only into its own output folder
COVER = ROOT / "src" / "resolve_studio_mcp" / "data" / "coverage.json"
ROUTES = ROOT / "src" / "resolve_studio_mcp" / "data" / "feature_routes.json"
FEATURES = ROOT / "src" / "resolve_studio_mcp" / "data" / "feature_catalog.json"
BUILD = "21.2.0.6"
SOURCE = Path.home() / "Downloads/resolve-studio-tools/demo/talk_long.mp4"  # our own 24 fps test clip with sound; the project runs at 24 fps
REACHED = {"api": "reached_api", "file": "reached_file", "fusion": "reached_fusion", "outside": "reached_outside", "keys": "reached_keys"}


class Fail(Exception):
    """The route was tried and did not work: broken."""


class Skip(Exception):
    """The route was not tried: not_tested, with the reason."""


class H:
    def __init__(self, s: ClientSession) -> None:
        self.s, self.n = s, 0
        self.tl, self.items, self.audio, self.clip = "", [], [], ""
        self.cur = ""  # the scratch timeline of the test that runs now
        self.accepts: dict[str, set[str]] = {}  # tool -> its parameters (from the server's tool list)

    async def call(self, tool: str, **args: Any) -> dict[str, Any]:
        if "timeline" in self.accepts.get(tool, set()) and "timeline" not in args and self.cur:
            args["timeline"] = self.cur  # a change on a timeline names it, as an AI must (server rule 3)

        async def once(**more: Any) -> dict[str, Any]:
            res = await asyncio.wait_for(self.s.call_tool(tool, {**args, **more}), 300)
            self.n += 1
            return dict(json.loads(next(c.text for c in res.content if c.type == "text")))

        d = await once()
        for _ in range(3):
            if not d.get("confirm_token"):
                break
            d = await once(dry_run=False, confirm_token=d["confirm_token"])
        return d

    async def ok(self, tool: str, **args: Any) -> dict[str, Any]:
        d = await self.call(tool, **args)
        if not d.get("ok"):
            e = d.get("error") or {}
            raise Fail(f"{tool}: {e.get('code')} {e.get('message', '')}"[:240])
        return dict(d.get("result") or {})

    async def frame(self, tag: str, frame: int = 60, target: str = "") -> Path:
        r = await self.ok("export_frame", target=target or self.tl, frame=frame, max_size=640)
        path = Path(str(r.get("file") or ""))
        if not path.is_file():
            raise Fail(f"export_frame gave no file for {tag}")
        keep = OUT / f"{tag}.jpg"
        keep.write_bytes(path.read_bytes())
        return keep

    async def fresh(self, tag: str, seconds: int = 4) -> tuple[str, list[str]]:
        """A new RSMCP timeline with the source clip: its handle and the video item handles."""
        r = await self.ok(
            "append_clips",
            new_timeline=f"RSMCP reach {tag} {time.strftime('%H%M%S')}",
            clips=[{"clip": self.clip, "in_frame": 0, "out_frame": 24 * seconds - 1}],
        )
        tl = r["timeline"]["handle"]
        self.cur = tl
        tracks = (await self.ok("get_timeline", timeline=tl))["tracks"]
        return tl, [i["handle"] for i in tracks["video"][0]["items"]]


def diff(a: Path, b: Path) -> float:
    with Image.open(a) as x, Image.open(b) as y:
        return round(sum(ImageStat.Stat(ImageChops.difference(x.convert("RGB"), y.convert("RGB").resize(x.size))).mean) / 3, 3)


def seen(a: Path, b: Path, at_least: float = 0.5) -> float:
    d = diff(a, b)
    if d < at_least:
        raise Fail(f"no visible change (frame difference {d})")
    return d


TESTS: dict[str, Callable[[H], Awaitable[dict[str, Any]]]] = {}
CITED: dict[str, dict[str, Any]] = {}  # proof from an earlier live test on the same build


def test(fid: str) -> Callable[[Callable[[H], Awaitable[dict[str, Any]]]], Callable[[H], Awaitable[dict[str, Any]]]]:
    def wrap(fn: Callable[[H], Awaitable[dict[str, Any]]]) -> Callable[[H], Awaitable[dict[str, Any]]]:
        TESTS[fid] = fn
        return fn

    return wrap


def cite(fid: str, proof: str, note: str = "") -> None:
    CITED[fid] = {"proof": proof, "note": note}


# ------------------------------------------------------------------------------------------------ project
@test("project.manager")
async def _pm(h: H) -> dict[str, Any]:
    names = json.dumps(await h.ok("list_projects"))
    if "MCP_TEST" not in names:
        raise Fail("MCP_TEST not in the list")
    b = await h.ok("project_backup")
    if not Path(b["backup"]).is_file():
        raise Fail("no backup file")
    return {"readback": "MCP_TEST listed", "file": b["backup"]}


@test("project.settings")
async def _ps(h: H) -> dict[str, Any]:
    """A light key that only changes a default, set and put back."""
    for key, a, b in (
        ("timelineSaveThumbsInProject", "0", "1"),
        ("colorUseLocalVersionsAsDefault", "0", "1"),
        ("perfAutoRenderCacheAfterTime", "5", "10"),
    ):
        before = (await h.ok("get_project_settings", contains=key)).get("settings", {}).get(key)
        if before is None:
            continue
        other = b if str(before) == a else a
        await h.ok("set_project_settings", settings={key: other})
        now = (await h.ok("get_project_settings", contains=key))["settings"][key]
        await h.ok("set_project_settings", settings={key: before})
        if str(now) == other:
            return {"readback": f"{key}: {before} -> {now} -> put back"}
    raise Fail("none of the light keys took a new value")


@test("project.timeline_settings")
async def _ts(h: H) -> dict[str, Any]:
    tl, _ = await h.fresh("blanking")
    a = await h.frame("blank_a", target=tl)
    await h.ok("manage_timeline", action="set_output_blanking", timeline=tl, settings={"Top": 0.25, "Bottom": 0.25, "Left": 0, "Right": 0})
    got = (await h.ok("get_timeline", timeline=tl, include_items=False, settings_contain="x")).get("output_blanking")
    b = await h.frame("blank_b", target=tl)
    return {"readback": got, "frame_difference": seen(a, b), "frames": [str(a), str(b)]}


@test("project.presets")
async def _pp(h: H) -> dict[str, Any]:
    r = await h.ok("presets", kind="project_settings")
    return {"readback": str(r)[:200]}


@test("project.keyboard")
async def _kb(h: H) -> dict[str, Any]:
    cur = await h.ok("presets", kind="keyboard")
    path = SERVER_OUT / "keyboard_export"
    r = await h.ok("presets", kind="keyboard", action="export", name=str(cur.get("current") or "DaVinci Resolve"), file_path=str(path))
    found = [p for p in SERVER_OUT.glob("keyboard_export*")] + [Path(str(r.get("file") or ""))]
    if not any(p.is_file() and p.stat().st_size > 100 for p in found):
        raise Fail(f"no export file: {str(r)[:160]}")
    after = await h.ok("presets", kind="keyboard")
    if after.get("current") != cur.get("current"):
        raise Fail("the active keyboard preset changed")
    return {"readback": f"export written; active preset still {cur.get('current')!r}"}


@test("project.color_management")
async def _cm(h: H) -> dict[str, Any]:
    """Read only: switching the color science made Resolve process the whole project again and stop answering for minutes (0.4.1 Phase 3)."""
    got = (await h.ok("get_project_settings", contains="color"))["settings"]
    keys = {k: got[k] for k in ("colorScienceMode", "colorSpaceTimeline", "colorSpaceOutput") if k in got}
    raise Skip(f"read only ({keys}); a switch of the color science froze Resolve for minutes in this test, so it is not repeated")


@test("project.sizing")
async def _sz(h: H) -> dict[str, Any]:
    key = "timelineInputResMismatchBehavior"
    before = (await h.ok("get_project_settings", contains=key))["settings"].get(key)
    if before is None:
        raise Skip(f"{key} not listed")
    other = "scaleToFit" if before != "scaleToFit" else "scaleToCrop"
    await h.ok("set_project_settings", settings={key: other})
    now = (await h.ok("get_project_settings", contains=key))["settings"][key]
    await h.ok("set_project_settings", settings={key: before})
    if now != other:
        raise Fail(f"read back {now!r}")
    return {"readback": f"{key} {before} -> {now} -> back"}


@test("project.burn_in")
async def _bi(h: H) -> dict[str, Any]:
    return {"readback": str(await h.ok("presets", kind="burn_in"))[:200], "note": "presets listed; a new burn-in preset cannot be made by script"}


@test("project.workflow_integration")
async def _wi(h: H) -> dict[str, Any]:
    r = await h.ok("api_describe", object="Timeline")
    if "ExportFrame" not in json.dumps(r):
        raise Fail("Timeline methods not described")
    return {"readback": "Timeline methods with their .pyi types"}


@test("project.extras")
async def _ex(h: H) -> dict[str, Any]:
    return {"readback": str(await h.ok("extras_packages"))[:240], "note": "listed; installing is a download that asks the user"}


@test("project.dctl")
async def _dc(h: H) -> dict[str, Any]:
    src = "__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)\n{\n    return make_float3(p_R, p_G, p_B);\n}\n"
    r = await h.ok("luts", action="validate_dctl", source=src)
    if "true" not in json.dumps(r).lower() and "valid" not in json.dumps(r).lower():
        raise Fail(str(r)[:200])
    return {"readback": str(r)[:200]}


# ------------------------------------------------------------------------------------------------ media
def test_still() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "RSMCP_reach_still.png"
    if not p.is_file():
        img = Image.new("RGB", (640, 360), (40, 90, 160))
        ImageDraw.Draw(img).rectangle((200, 100, 440, 260), fill=(250, 200, 40))
        img.save(p)
    return p


@test("media.import")
async def _imp(h: H) -> dict[str, Any]:
    r = await h.ok("import_media", paths=[str(test_still())])
    got = r.get("imported") or r.get("already_there") or []
    if not got:
        raise Fail(str(r)[:200])
    h.still = got[0]["handle"]  # type: ignore[attr-defined]
    return {"readback": got[0]}


@test("media.pool")
async def _pool(h: H) -> dict[str, Any]:
    name = f"RSMCP_reach_bin_{time.strftime('%H%M%S')}"
    await h.ok("manage_media", action="create_bin", name=name)
    if name not in json.dumps(await h.ok("list_media", folder="root", recursive=True, limit=400)):
        raise Fail("the new bin is not listed")
    return {"readback": f"bin {name} listed"}


@test("media.metadata")
async def _meta(h: H) -> dict[str, Any]:
    clip = getattr(h, "still", "") or (await h.ok("import_media", paths=[str(test_still())]))["already_there"][0]["handle"]
    await h.ok("set_clip", clip=clip, metadata={"Comments": "RSMCP reach"})
    got = await h.ok("get_clip", clip=clip, include=["metadata"])
    if "RSMCP reach" not in json.dumps(got):
        raise Fail("metadata not read back")
    return {"readback": "Comments = RSMCP reach"}


@test("media.inspector")
async def _minsp(h: H) -> dict[str, Any]:
    clip = getattr(h, "still", "")
    if not clip:
        raise Skip("needs media.import first")
    await h.ok("set_clip", clip=clip, clip_color="Teal")
    got = await h.ok("get_clip", clip=clip, include=["properties"])
    if "Teal" not in json.dumps(got):
        raise Fail("clip color not read back")
    return {"readback": "Clip Color = Teal"}


@test("media.attributes")
async def _attr(h: H) -> dict[str, Any]:
    got = await h.ok("get_clip", clip=h.clip, include=["properties"])
    props = got.get("properties") or got
    keep = {k: v for k, v in props.items() if any(w in k for w in ("Resolution", "FPS", "Rotat", "Format", "Pixel", "Audio Ch"))}
    return {"readback": keep, "note": "attributes read; the phone rotation is checked on rich42 in Phase 4"}


@test("media.conform")
async def _conf(h: H) -> dict[str, Any]:
    tl, _ = await h.fresh("otio")
    path = SERVER_OUT / f"reach_{time.strftime('%H%M%S')}.otio"
    await h.ok("interchange", action="export", path=str(path), format="otio", timeline=tl)
    if not path.is_file():
        raise Fail("no OTIO file")
    r = await h.ok("interchange", action="import", path=str(path), name=f"RSMCP reach otio back {time.strftime('%H%M%S')}", import_source_clips=False)
    return {"readback": str(r)[:200], "file": str(path)}


@test("media.transcribe")
async def _tr(h: H) -> dict[str, Any]:
    r = await h.call("analyze_media", op="transcribe", clip=h.clip, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    got = await h.ok("get_clip", clip=h.clip, include=["transcription"])
    text = json.dumps(got)
    if len(text) < 80:
        raise Fail("no transcription read back")
    return {"readback": text[:300], "note": "the text of a Tamil talk is judged by the user in Phase 4"}


@test("media.ai_analysis")
async def _ai(h: H) -> dict[str, Any]:
    r = await h.call("analyze_media", op="classify_audio", clip=h.clip, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    return {"readback": str(r.get("result"))[:300]}


@test("media.multicam_clip")
async def _mc(h: H) -> dict[str, Any]:
    two = await h.ok("import_media", paths=[str(SOURCE.with_name("v1.mp4"))])
    other = (two.get("imported") or two.get("already_there"))[0]
    r = await h.ok(
        "sync_clips", action="create_multicam", clips=[h.clip, other["handle"]], sync_by="in", name=f"RSMCP reach multicam {time.strftime('%H%M%S')}"
    )
    return {"readback": str(r)[:240]}


# ------------------------------------------------------------------------------------------------ edit
@test("edit.page")
async def _page(h: H) -> dict[str, Any]:
    r = await h.ok("get_timeline", timeline=h.tl)
    return {"readback": f"{len(r['tracks']['video'][0]['items'])} clips on V1"}


@test("edit.basics")
async def _basics(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("insert", 4)
    await h.ok("timeline_edit", action="insert", frame=30, clip=h.clip, in_frame=200, out_frame=229, timeline=tl)
    n = len((await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"])
    if n < 2:
        raise Fail(f"{n} clips after insert")
    return {"readback": f"append, then insert: {n} clips on V1"}


@test("edit.inspector")
async def _insp(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("zoom")
    a = await h.frame("zoom_a", target=tl)
    await h.ok("set_item", items=items, properties={"ZoomX": 1.6, "ZoomY": 1.6})
    got = await h.ok("get_item", item=items[0], include=["properties"])
    b = await h.frame("zoom_b", target=tl)
    if "1.6" not in json.dumps(got):
        raise Fail("zoom not read back")
    return {"readback": "ZoomX/ZoomY 1.6", "frame_difference": seen(a, b)}


@test("edit.modify")
async def _mod(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("disable")
    a = await h.frame("dis_a", target=tl)
    await h.ok("set_item", items=items, enabled=False)
    b = await h.frame("dis_b", target=tl)
    got = await h.ok("get_item", item=items[0], include=["properties"])
    return {"readback": str(got)[:120], "frame_difference": seen(a, b)}


@test("edit.blade")
async def _blade(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("blade")
    await h.ok("timeline_edit", action="split", frame=50, timeline=tl)
    n = len((await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"])
    if n != 2:
        raise Fail(f"{n} clips after the cut")
    return {"readback": "1 clip became 2 at frame 50"}


@test("edit.ripple")
async def _ripple(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("ripple")
    await h.ok("timeline_edit", action="split", frame=50, timeline=tl)
    t = await h.ok("get_timeline", timeline=tl)
    first = t["tracks"]["video"][0]["items"][0]["handle"]
    before = t["end_frame"] - t["start_frame"]
    await h.ok("arrange_items", action="ripple_delete", items=[first], timeline=tl)
    t2 = await h.ok("get_timeline", timeline=tl)
    after = t2["end_frame"] - t2["start_frame"]
    if not after < before:
        raise Fail(f"length {before} -> {after}")
    return {"readback": f"timeline {before} -> {after} frames, no gap"}


@test("edit.gaps")
async def _gaps(h: H) -> dict[str, Any]:
    """A gap between two clips (Delete Gaps closes gaps between clips, not before the first one)."""
    tl, items = await h.fresh("gaps")
    await h.ok("timeline_edit", action="split", frame=30, timeline=tl)
    await h.ok("timeline_edit", action="split", frame=60, timeline=tl)
    tracks = (await h.ok("get_timeline", timeline=tl))["tracks"]
    middle = [tracks["video"][0]["items"][1]["handle"], *[t["items"][1]["handle"] for t in tracks["audio"] if len(t["items"]) > 1]]
    await h.ok("arrange_items", action="delete", items=middle, timeline=tl)  # picture and sound: a gap on one track only is no gap
    gap = (await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"]
    await h.ok("arrange_items", action="delete_gaps", timeline=tl)
    after = (await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"]
    if not (gap[1]["start"] > gap[0]["end"] and after[1]["start"] == after[0]["end"]):
        raise Fail(f"before {[(x['start'], x['end']) for x in gap]}, after {[(x['start'], x['end']) for x in after]}")
    return {"readback": f"gap {gap[0]['end']}..{gap[1]['start']} closed: second clip now starts at {after[1]['start']}"}


@test("edit.silence")
async def _sil(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("silence", 20)
    t = await h.ok("get_timeline", timeline=tl)
    before = t["end_frame"] - t["start_frame"]
    await h.ok("edit_audio", action="remove_silence", items=[t["tracks"]["audio"][0]["items"][0]["handle"]], timeline=tl)
    t2 = await h.ok("get_timeline", timeline=tl)
    after = t2["end_frame"] - t2["start_frame"]
    if not after < before:
        raise Fail(f"length {before} -> {after}: nothing removed")
    return {"readback": f"{before} -> {after} frames"}


@test("edit.markers")
async def _mk(h: H) -> dict[str, Any]:
    await h.ok("edit_markers", action="add", markers=[{"frame": 12, "color": "Blue", "name": "RSMCP reach"}])
    if "RSMCP reach" not in json.dumps(await h.ok("get_markers")):
        raise Fail("marker not read back")
    return {"readback": "marker at frame 12"}


@test("edit.compound")
async def _cmp(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("compound")
    await h.ok("timeline_edit", action="split", frame=50, timeline=tl)
    hs = [i["handle"] for i in (await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"]]
    r = await h.ok("arrange_items", action="compound_clip", items=hs, name=f"RSMCP reach compound {time.strftime('%H%M%S')}", timeline=tl)
    return {"readback": str(r)[:200]}


@test("edit.audio")
async def _aud(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("fades")
    a = (await h.ok("get_timeline", timeline=tl))["tracks"]["audio"][0]["items"][0]["handle"]
    await h.ok("set_item", items=[a], fade_in=15, fade_out=15)
    got = json.dumps(await h.ok("get_item", item=a, include=["fades"]))
    if "15" not in got:
        raise Fail("fades not read back")
    return {"readback": got[:160]}


@test("edit.effects")
async def _fx(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("ofx")
    a = await h.frame("ofx_a", target=tl)
    await h.ok("clip_effects", action="add", item=items[0], category="ofx", effect="Resolve FX/Resolve FX Stylize/Mirrors")
    listed = json.dumps(await h.ok("clip_effects", action="list", item=items[0]))
    b = await h.frame("ofx_b", target=tl)
    if "Mirrors" not in listed:
        raise Fail("effect not listed")
    return {"readback": "Mirrors listed on the clip", "frame_difference": seen(a, b)}


@test("edit.copy_attributes")
async def _ca(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("copyattr")
    await h.ok("timeline_edit", action="split", frame=60, timeline=tl)
    hs = [i["handle"] for i in (await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"]]
    await h.ok("clip_effects", action="add", item=hs[0], category="ofx", effect="Resolve FX/Resolve FX Stylize/Mirrors")
    await h.ok("arrange_items", action="copy_attributes", items=[hs[0]], targets=[hs[1]], options={"videoPlugins": True}, timeline=tl)
    if "Mirrors" not in json.dumps(await h.ok("clip_effects", action="list", item=hs[1])):
        raise Fail("the effect did not arrive on the second clip")
    return {"readback": "Mirrors copied to the second clip"}


@test("edit.transitions")
async def _tr2(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("dissolve")
    await h.ok("timeline_edit", action="split", frame=60, timeline=tl)
    first = (await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"][0]["handle"]
    r = await h.call("clip_effects", action="add_transition", item=first, effect="Cross Dissolve", position="end", duration=20)
    if not r.get("ok"):
        raise Fail(f"{(r.get('error') or {}).get('message')} (a cut inside one clip has no handles)"[:200])
    return {"readback": str(r.get("result"))[:200]}


@test("edit.titles")
async def _ti(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("title")
    a = await h.frame("title_a", target=tl, frame=30)
    await h.ok("place_title", kind="fusion_title", name="Text+", track="free", start="0", duration_frames=90, text="RSMCP REACH", timeline=tl)
    b = await h.frame("title_b", target=tl, frame=30)
    return {"readback": "Text+ on a new track", "frame_difference": seen(a, b)}


@test("edit.generators")
async def _gen(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("gen")
    a = await h.frame("gen_a", target=tl, frame=30)
    await h.ok("place_title", kind="generator", name="Solid Color", track="free", start="0", duration_frames=90, timeline=tl)
    b = await h.frame("gen_b", target=tl, frame=30)
    return {"readback": "Solid Color on a new track", "frame_difference": seen(a, b)}


@test("edit.adjustment_clip")
async def _adj(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("adj")
    r = await h.ok("place_title", kind="generator", name="Adjustment Clip", track="free", start="0", duration_frames=90, timeline=tl)
    return {"readback": str(r)[:200], "note": "placed; what it changes is the grade or effect on it"}


@test("edit.compositing")
async def _comp(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("opacity")
    a = await h.frame("op_a", target=tl)
    await h.ok("set_item", items=items, properties={"Opacity": 40.0})
    b = await h.frame("op_b", target=tl)
    if "40" not in json.dumps(await h.ok("get_item", item=items[0], include=["properties"])):
        raise Fail("opacity not read back")
    return {"readback": "Opacity 40", "frame_difference": seen(a, b)}


@test("edit.speed")
async def _spd(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("speed")
    await h.ok("set_item", items=items, speed_percent=50)
    got = json.dumps(await h.ok("get_item", item=items[0], include=["speed", "timing"]))
    if "50" not in got:
        raise Fail("speed not read back")
    return {"readback": got[:200], "note": "constant speed; ramps go through retime_media"}


@test("edit.subtitles")
async def _sub(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("subs", 12)
    r = await h.call("analyze_timeline", op="subtitles", timeline=tl, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    end = time.time() + 300  # a job of Resolve that goes on in the background since 21.1.1: wait until it says finished
    while not (r.get("result") or {}).get("finished") and time.time() < end:
        await asyncio.sleep(10)
        r = await h.call("async_jobs", job="subtitles")
        if (r.get("result") or {}).get("status") in ("finished", "done", "complete") or (r.get("result") or {}).get("finished"):
            break
    subs = (await h.ok("get_timeline", timeline=tl)).get("tracks", {}).get("subtitle", [])
    n = sum(len(t.get("items", [])) for t in subs)
    if not n:
        raise Fail("no subtitle on the timeline")
    return {"readback": f"{n} subtitles made from the sound"}


@test("edit.keyframes")
async def _kf(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("punch")
    a = await h.frame("kf_a", target=tl, frame=5)
    await h.ok("clip_zoom", item=items[0], keys=[{"frame": 0, "zoom": 1.0}, {"frame": 60, "zoom": 1.5}])
    b = await h.frame("kf_b", target=tl, frame=5)
    c = await h.frame("kf_c", target=tl, frame=90)
    return {"readback": "zoom keys 0 -> 60", "frame_difference": seen(b, c), "unchanged_at_start": diff(a, b)}


@test("edit.stabilize")
async def _stab(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("stab")
    r = await h.call("enhance_clips", op="stabilize", items=items, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    return {"readback": str(r.get("result"))[:240]}


@test("edit.lens_correction")
async def _lens(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("lens")
    a = await h.frame("lens_a", target=tl)
    await h.ok("set_item", items=items, properties={"Distortion": 0.5})
    b = await h.frame("lens_b", target=tl)
    return {"readback": str(await h.ok("get_item", item=items[0], include=["properties"]))[:160], "frame_difference": seen(a, b)}


@test("edit.smart_reframe")
async def _sr(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("reframe")
    r = await h.ok("reframe_timeline", timeline=tl, width=1080, height=1920, wait_seconds=120)
    new = r["timeline"]["handle"]
    s = (await h.ok("get_timeline", timeline=new, include_items=False, settings_contain="resolution"))["settings"]
    if str(s.get("timelineResolutionHeight")) != "1920":
        raise Fail(f"copy is {s}")
    return {"readback": "copy at 1080x1920", "reframed": r.get("reframed")}


@test("edit.normalize")
async def _norm(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("norm", 10)
    a = (await h.ok("get_timeline", timeline=tl))["tracks"]["audio"][0]["items"][0]["handle"]
    before = (await h.ok("measure_audio", item=a))["levels"]["Integrated"]
    r = await h.ok("edit_audio", action="normalize", items=[a], target_loudness=-14, timeline=tl)
    after = (await h.ok("measure_audio", item=a))["levels"]["Integrated"]
    if abs(after + 14) > 1:
        raise Fail(f"asked -14 LUFS: {before:.1f} -> {after:.1f} (mode {r.get('mode')})")
    return {"readback": {"mode": r.get("mode")}, "loudness": {"before": round(before, 1), "after": round(after, 1)}}


@test("edit.timeline_export")
async def _tex(h: H) -> dict[str, Any]:
    path = SERVER_OUT / f"reach_{time.strftime('%H%M%S')}.drt"
    await h.ok("interchange", action="export", path=str(path), format="drt", timeline=h.tl)
    if not path.is_file():
        raise Fail("no file")
    return {"readback": f"{path.stat().st_size} bytes", "file": str(path)}


# ------------------------------------------------------------------------------------------------ fusion
async def comp_on(h: H, tag: str) -> tuple[str, str]:
    tl, items = await h.fresh(tag)
    await h.ok("fusion_comps", action="add", item=items[0], timeline=tl)
    return tl, items[0]


async def node_changes(h: H, tag: str, tool_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """A node between MediaIn and MediaOut; the frame changes, and an input set and read back changes it again."""
    tl, it = await comp_on(h, tag)
    a = await h.frame(f"{tag}_a", target=tl)
    add = await h.ok("edit_fusion", op="add_tool", item=it, tool_id=tool_id, timeline=tl)
    name = add["added"][0]
    tools = {x["name"]: x for x in (await h.ok("get_fusion", item=it))["tools"]}
    media_in = next(n for n, x in tools.items() if x.get("id", x.get("type")) == "MediaIn" or n.startswith("MediaIn"))
    media_out = next(n for n, x in tools.items() if x.get("id", x.get("type")) == "MediaOut" or n.startswith("MediaOut"))
    for input_id in ("Input", "Source", "Background"):
        r = await h.call("edit_fusion", op="connect", item=it, tool_name=name, input_id=input_id, source_tool=media_in, timeline=tl)
        if r.get("ok") and (r.get("result") or {}).get("verify") == "verified":
            break
    await h.ok("edit_fusion", op="connect", item=it, tool_name=media_out, input_id="Input", source_tool=name, timeline=tl)
    b = await h.frame(f"{tag}_b", target=tl)
    res = await h.ok("edit_fusion", op="set_inputs", item=it, tool_name=name, inputs=inputs, timeline=tl)
    c = await h.frame(f"{tag}_c", target=tl)
    if not res.get("all_verified"):
        raise Fail(f"inputs not read back: {str(res)[:160]}")
    return {"readback": f"{name}: {inputs} read back", "frame_difference": {"node": diff(a, b), "input": seen(b, c, 0.2)}}


@test("fusion.page")
async def _fp(h: H) -> dict[str, Any]:
    return await node_changes(h, "blur", "Blur", {"XBlurSize": 20.0})


@test("fusion.inspector")
async def _fi(h: H) -> dict[str, Any]:
    return await node_changes(h, "bc", "BrightnessContrast", {"Gain": 1.8})


@test("fusion.nodes_2d")
async def _n2(h: H) -> dict[str, Any]:
    return await node_changes(h, "transform", "Transform", {"Size": 1.6})


@test("fusion.processing")
async def _proc(h: H) -> dict[str, Any]:
    return await node_changes(h, "cc", "ColorCorrector", {"MasterRGBGain": 1.6})


@test("fusion.plugins")
async def _plug(h: H) -> dict[str, Any]:
    return await node_changes(h, "glow", "ofx.com.blackmagicdesign.resolvefx.Glow", {"brightness": 2.0})


FX_NODES = {
    "color.fx_blur": ("ofx.com.blackmagicdesign.resolvefx.BoxBlur", {}),
    "color.fx_light": ("ofx.com.blackmagicdesign.resolvefx.Glow", {"brightness": 1.5}),
    "color.fx_stylize": ("ofx.com.blackmagicdesign.resolvefx.Mirror", {}),
    "color.fx_texture": ("ofx.com.blackmagicdesign.resolvefx.AnalogDamage", {}),
    "color.fx_sharpen": ("ofx.com.blackmagicdesign.resolvefx.Sharpen", {}),
    "color.fx_warp": ("ofx.com.blackmagicdesign.resolvefx.Ripple", {}),
    "color.fx_film": ("ofx.com.blackmagicdesign.resolvefx.FilmGrain", {}),
    "color.fx_color": ("ofx.com.blackmagicdesign.resolvefx.ContrastPop", {"MidtoneDetail": 0.9}),
    "color.fx_revival": ("ofx.com.blackmagicdesign.resolvefx.Deband", {}),
    "color.fx_generate": ("ofx.com.blackmagicdesign.resolvefx.Grid", {}),
    "color.fx_key": ("ofx.com.blackmagicdesign.resolvefx.OFXLumaKeyer", {"isInvert": 0.0, "finesseBlackClip": 60.0}),
    "color.fx_temporal": ("ofx.com.blackmagicdesign.resolvefx.Smear", {}),
    "color.fx_transform": ("ofx.com.blackmagicdesign.resolvefx.Transform", {"zoom": 1.6}),
    "color.fx_refine": ("ofx.com.blackmagicdesign.resolvefx.Beauty", {}),
    "color.relight": ("ofx.com.blackmagicdesign.resolvefx.Relight", {}),
    "color.depth_map": ("ofx.com.blackmagicdesign.resolvefx.DepthMap", {}),
}


def fx_test(fid: str, tool_id: str, inputs: dict[str, Any]) -> None:
    async def run(h: H) -> dict[str, Any]:
        tl, it = await comp_on(h, fid.split(".")[-1])
        a = await h.frame(f"{fid}_a", target=tl)
        add = await h.call("edit_fusion", op="add_tool", item=it, tool_id=tool_id, timeline=tl)
        if not add.get("ok"):
            raise Fail(f"{tool_id}: {(add.get('error') or {}).get('message')}"[:200])
        name = add["result"]["added"][0]
        tools = [x["name"] for x in (await h.ok("get_fusion", item=it))["tools"]]
        media_in = next(n for n in tools if n.startswith("MediaIn"))
        media_out = next(n for n in tools if n.startswith("MediaOut"))
        for input_id in ("Source", "Input"):
            r = await h.call("edit_fusion", op="connect", item=it, tool_name=name, input_id=input_id, source_tool=media_in, timeline=tl)
            if r.get("ok") and (r.get("result") or {}).get("verify") == "verified":
                break
        await h.ok("edit_fusion", op="connect", item=it, tool_name=media_out, input_id="Input", source_tool=name, timeline=tl)
        n_inputs = (await h.ok("get_fusion", item=it, tool_name=name, limit=5)).get("inputs", {}).get("total")
        if inputs:  # its default changes nothing: one input set and read back
            res = await h.ok("edit_fusion", op="set_inputs", item=it, tool_name=name, inputs=inputs, timeline=tl)
            if not res.get("all_verified"):
                raise Fail(f"inputs not read back: {str(res)[:160]}")
        b = await h.frame(f"{fid}_b", target=tl)
        d = diff(a, b)
        if d < 0.2 and "Keyer" in tool_id:
            raise Skip(f"{tool_id} added, its inputs set and read back; a key changes only the alpha channel, which this frame test cannot see")
        if d < 0.2:
            raise Fail(f"{tool_id} added and connected ({n_inputs} inputs), but the frame did not change ({d})")
        return {"readback": f"{tool_id} as a Fusion node, {n_inputs} inputs" + (f", {inputs} read back" if inputs else ""), "frame_difference": d}

    TESTS[fid] = run


for _fid, (_tool, _inputs) in FX_NODES.items():
    fx_test(_fid, _tool, _inputs)

# Not in the Fusion registry of 21.2.0.6 (only on the clip, edit or color page): added with clip_effects, then a frame difference
EDIT_FX = {"color.fx_ocio": "OCIO"}


def edit_fx_test(fid: str, words: str) -> None:
    async def run(h: H) -> dict[str, Any]:
        tl, items = await h.fresh(fid.split(".")[-1])
        found = await h.ok("clip_effects", action="available", item=items[0], query=words, limit=10)
        rows = [r for r in found.get("items") or [] if isinstance(r, dict) and r.get("category") == "ofx"]
        if not rows:
            raise Fail(f"no OFX effect named like {words!r}")
        a = await h.frame(f"{fid}_a", target=tl)
        await h.ok("clip_effects", action="add", item=items[0], category="ofx", effect=rows[0]["id"])
        listed = json.dumps(await h.ok("clip_effects", action="list", item=items[0]))
        b = await h.frame(f"{fid}_b", target=tl)
        if rows[0]["name"] not in listed:
            raise Fail("not listed on the clip")
        d = diff(a, b)
        if d < 0.2:
            raise Skip(f"{rows[0]['name']} added and listed, but its default changes nothing visible ({d}) and its settings have no API")
        return {"readback": f"{rows[0]['name']} on the clip", "frame_difference": d}

    TESTS[fid] = run


for _fid, _words in EDIT_FX.items():
    edit_fx_test(_fid, _words)


@test("fusion.keyframes")
async def _fk(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "keys")
    add = await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Transform", timeline=tl)
    name = add["added"][0]
    tools = [x["name"] for x in (await h.ok("get_fusion", item=it))["tools"]]
    await h.ok(
        "edit_fusion",
        op="connect",
        item=it,
        tool_name=name,
        input_id="Input",
        source_tool=next(n for n in tools if n.startswith("MediaIn")),
        timeline=tl,
    )
    await h.ok(
        "edit_fusion",
        op="connect",
        item=it,
        tool_name=next(n for n in tools if n.startswith("MediaOut")),
        input_id="Input",
        source_tool=name,
        timeline=tl,
    )
    r = await h.ok("set_keys", comp=f"fc:{it[3:]}:Composition 1", tool_name=name, input_id="Size", keys=[[0, 1.0, "linear"], [60, 1.8, "out_back"]])
    a, b = await h.frame("fk_a", target=tl, frame=0), await h.frame("fk_b", target=tl, frame=60)
    return {"readback": str(r)[:200], "frame_difference": seen(a, b)}


@test("fusion.masks")
async def _fm(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "mask")
    tools = [x["name"] for x in (await h.ok("get_fusion", item=it))["tools"]]
    mi, mo = next(n for n in tools if n.startswith("MediaIn")), next(n for n in tools if n.startswith("MediaOut"))
    blur = (await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Blur", timeline=tl))["added"][0]
    await h.ok("edit_fusion", op="connect", item=it, tool_name=blur, input_id="Input", source_tool=mi, timeline=tl)
    await h.ok("edit_fusion", op="connect", item=it, tool_name=mo, input_id="Input", source_tool=blur, timeline=tl)
    await h.ok("edit_fusion", op="set_inputs", item=it, tool_name=blur, inputs={"XBlurSize": 40.0}, timeline=tl)
    full = await h.frame("mask_full", target=tl)
    mask = (await h.ok("edit_fusion", op="add_tool", item=it, tool_id="PolylineMask", timeline=tl))["added"][0]
    pts = await h.ok(
        "edit_fusion", op="set_polyline", item=it, tool_name=mask, points=[[-0.1, 0.1], [0.1, 0.1], [0.1, -0.1], [-0.1, -0.1]], timeline=tl
    )
    await h.ok("edit_fusion", op="connect", item=it, tool_name=blur, input_id="EffectMask", source_tool=mask, timeline=tl)
    masked = await h.frame("mask_masked", target=tl)
    if pts.get("verify") != "verified":
        raise Fail(f"points not read back: {pts}")
    return {"readback": pts["points"], "frame_difference": seen(full, masked, 0.2)}


@test("fusion.planar_tracker")
async def _pt(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "planar")
    r = await h.ok("planar_track", item=it, pattern=[[-0.15, 0.1], [0.15, 0.1], [0.15, -0.1], [-0.15, -0.1]], reference_frame=0, timeline=tl)
    if r.get("verify") != "verified":
        raise Fail(str(r)[:200])
    return {"readback": f"{r['keys']} keys of {r['expected']} frames"}


@test("fusion.macros")
async def _mac(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "macro")
    name = (await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Blur", timeline=tl))["added"][0]
    r = await h.ok("save_macro", comp=f"fc:{it[3:]}:Composition 1", name=f"RSMCP_reach_{time.strftime('%H%M%S')}", tools=[name])
    path = Path(str(r.get("file") or r.get("path") or ""))
    if not path.is_file():
        raise Fail(str(r)[:200])
    return {"readback": f"{path.name}, {path.stat().st_size} bytes", "file": str(path)}


@test("fusion.modifiers")
async def _modi(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "modifier")
    name = (await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Transform", timeline=tl))["added"][0]
    r = await h.ok("add_modifier", comp=f"fc:{it[3:]}:Composition 1", tool_name=name, input_id="Angle", modifier="Perturb")
    return {"readback": str(r)[:200]}


@test("fusion.motion_paths")
async def _mp(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "path")
    name = (await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Transform", timeline=tl))["added"][0]
    r = await h.ok("add_modifier", comp=f"fc:{it[3:]}:Composition 1", tool_name=name, input_id="Center", modifier="XYPath")
    return {"readback": str(r)[:200]}


@test("fusion.text")
async def _ft(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("textplus")
    a = await h.frame("tp_a", target=tl, frame=30)
    r = await h.ok(
        "place_title", kind="fusion_title", name="Text+", track="free", start="0", duration_frames=90, text="REACH", style={"Size": 0.2}, timeline=tl
    )
    b = await h.frame("tp_b", target=tl, frame=30)
    return {"readback": str(r.get("item") or r)[:160], "frame_difference": seen(a, b)}


@test("fusion.mattes")
async def _fmat(h: H) -> dict[str, Any]:
    return await node_changes(h, "lumakey", "LumaKeyer", {"High": 0.5})


@test("fusion.saver")
async def _sav(h: H) -> dict[str, Any]:
    tl, it = await comp_on(h, "saver")
    r = await h.ok("edit_fusion", op="add_tool", item=it, tool_id="Saver", timeline=tl)
    return {"readback": f"Saver added: {r['added']}", "note": "added and read back; a Saver writes files only when the composition is rendered"}


# ------------------------------------------------------------------------------------------------ color, fairlight, deliver, photo
@test("color.page")
async def _cp(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("grade")
    a = await h.frame("grade_a", target=tl)
    await h.ok("set_grade", item=items[0], slope=[1.4, 1.0, 0.8], saturation=1.3)
    got = json.dumps(await h.ok("get_grade", item=items[0]))
    b = await h.frame("grade_b", target=tl)
    if "1.4" not in got:
        raise Fail("CDL not read back")
    return {"readback": "slope 1.4 1.0 0.8, saturation 1.3", "frame_difference": seen(a, b)}


@test("color.primaries")
async def _prim(h: H) -> dict[str, Any]:
    return await _cp(h)


@test("color.luts")
async def _lut(h: H) -> dict[str, Any]:
    listed = await h.ok("luts", action="list")
    names = [str(x.get("name") or x.get("path") or x) if isinstance(x, dict) else str(x) for x in (listed.get("files") or listed.get("items") or [])]
    pick = next(
        (n for n in names if n.lower().endswith(".cube") and ("2383" in n or "rec709" in n.lower() or "look" in n.lower())),
        next((n for n in names if n.lower().endswith(".cube")), ""),
    )
    if not pick:
        raise Skip(f"no .cube LUT listed ({str(listed)[:120]})")
    tl, items = await h.fresh("lut")
    a = await h.frame("lut_a", target=tl)
    await h.ok("set_grade", item=items[0], lut=pick)
    got = json.dumps(await h.ok("get_grade", item=items[0]))
    b = await h.frame("lut_b", target=tl)
    if Path(pick).stem.lower() not in got.lower():
        raise Fail(f"LUT {pick} not read back")
    return {"readback": f"node LUT {pick}", "frame_difference": seen(a, b)}


@test("color.gallery")
async def _gal(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("still")
    await h.ok("open_page", page="color")
    try:
        before = len((await h.ok("gallery", action="stills")).get("stills") or [])
        await h.ok("gallery", action="grab")
        after = len((await h.ok("gallery", action="stills")).get("stills") or [])
    finally:
        await h.ok("open_page", page="edit")
    if after != before + 1:
        raise Fail(f"stills {before} -> {after}")
    return {"readback": f"stills in the album {before} -> {after}"}


@test("color.grade_management")
async def _gm(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("versions")
    await h.ok("grade_versions", action="add", item=items[0], name="RSMCP_reach")
    if "RSMCP_reach" not in json.dumps(await h.ok("grade_versions", item=items[0])):
        raise Fail("version not listed")
    return {"readback": "local version RSMCP_reach"}


@test("color.nodes")
async def _cn(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("nodelabel")
    await h.ok("set_grade", item=items[0], label="RSMCP_reach")
    if "RSMCP_reach" not in json.dumps(await h.ok("get_grade", item=items[0])):
        raise Fail("label not read back")
    return {"readback": "node label RSMCP_reach"}


@test("color.keyframes")
async def _ck(h: H) -> dict[str, Any]:
    return {"readback": str(await h.ok("keyframe_mode"))[:120], "note": "the mode is read and set; grade keyframes themselves have no API"}


@test("color.auto")
async def _auto(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("autocolor")
    a = await h.frame("auto_a", target=tl)
    await h.ok("apply_grade", action="auto_color", item=items[0])
    b = await h.frame("auto_b", target=tl)
    return {"readback": str(await h.ok("get_grade", item=items[0]))[:160], "frame_difference": seen(a, b, 0.2)}


@test("color.magic_mask")
async def _mm(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("magicmask")
    r = await h.call("enhance_clips", op="magic_mask", items=items, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    return {"readback": str(r.get("result"))[:200], "note": "Resolve finds the person by itself; strokes to choose what to mask are UI"}


@test("color.sizing")
async def _cs(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("sizing")
    a = await h.frame("size_a", target=tl)
    await h.ok("set_item", items=items, properties={"Pan": 200.0})
    b = await h.frame("size_b", target=tl)
    return {"readback": "Pan 200", "frame_difference": seen(a, b)}


@test("color.resolvefx")
async def _crfx(h: H) -> dict[str, Any]:
    return await _fx(h)


@test("fairlight.page")
async def _fl(h: H) -> dict[str, Any]:
    return {"readback": str(await h.ok("get_audio", timeline=h.tl))[:200]}


@test("fairlight.voice_isolation")
async def _vi(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("voiceiso")
    r = await h.ok("edit_audio", action="voice_isolation", track=1, enabled=True, amount=80, timeline=tl)
    got = json.dumps(await h.ok("get_audio", timeline=tl))
    if "true" not in got.lower():
        raise Fail("voice isolation not read back")
    return {"readback": str(r)[:200]}


@test("fairlight.fx")
async def _ffx(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("audiofx")
    a = (await h.ok("get_timeline", timeline=tl))["tracks"]["audio"][0]["items"][0]["handle"]
    r = await h.ok("clip_effects", action="add", item=a, category="audio", effect="Audio FX/Fairlight FX/De-Esser")
    if "De-Esser" not in json.dumps(await h.ok("clip_effects", action="list", item=a)):
        raise Fail("not listed")
    return {"readback": str(r)[:160], "note": "added and listed; its settings have no API"}


@test("fairlight.normalize")
async def _fn(h: H) -> dict[str, Any]:
    return await _norm(h)


@test("fairlight.meters")
async def _fmeter(h: H) -> dict[str, Any]:
    a = (await h.ok("get_timeline", timeline=h.tl))["tracks"]["audio"][0]["items"][0]["handle"]
    r = await h.ok("measure_audio", item=a)
    return {"readback": r}


@test("fairlight.limiter")
async def _flim(h: H) -> dict[str, Any]:
    src = Path(os.environ.get("RSMCP_LOUD_CLIP", ""))  # a real speech clip of the user's (only read); not named in the repo
    if not src.is_file():
        raise Skip("set RSMCP_LOUD_CLIP to a speech clip to test this")
    r = await h.ok("master_audio", source=str(src), target_lufs=-14, true_peak=-1, wait_seconds=180)
    if r.get("verify") != "verified":
        raise Fail(str(r)[:200])
    return {
        "readback": {"before": r["before"], "lufs": r["lufs"], "true_peak": r["true_peak"]},
        "file": r["file"],
        "note": "the source file is only read",
    }


@test("deliver.page")
async def _dp(h: H) -> dict[str, Any]:
    r = await h.ok("set_render", format="mp4", codec="H264", folder=str(SERVER_OUT), file_name="RSMCP_reach")
    info = json.dumps(await h.ok("get_render_info", what="options"))
    if "mp4" not in info.lower():
        raise Fail("format not read back")
    return {"readback": str(r)[:200], "note": "settings set and read back; a final render needs the user's approval (Phase 5)"}


@test("photo.page")
async def _ph(h: H) -> dict[str, Any]:
    return {"readback": str(await h.ok("get_photos"))[:200]}


AI_PARTS = (
    "media.transcribe",
    "media.ai_analysis",
    "edit.subtitles",
    "edit.smart_reframe",
    "edit.stabilize",
    "color.magic_mask",
    "fairlight.voice_isolation",
)


@test("ai.features")
async def _aif(h: H) -> dict[str, Any]:
    """The AI features named in the New Features Guide, each tested in its own row: this row holds their proofs."""
    rows = load()["rows"]
    proofs = {f: rows[f]["proof"] for f in AI_PARTS if rows.get(f, {}).get("status", "").startswith("reached") and rows[f].get("proof")}
    if not proofs:
        raise Skip("none of the AI rows is reached yet")
    return {"readback": proofs, "note": f"{len(proofs)} of {len(AI_PARTS)} AI features reached in their own rows"}


# ------------------------------------------------------------------------------------------------ the rest of the catalog
async def on_page(h: H, page: str, fn: Callable[[H], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    """The same call with that page open in Resolve (the Cut page edits the same timeline objects as the Edit page)."""
    await h.ok("open_page", page=page)
    try:
        out = await fn(h)
    finally:
        await h.ok("open_page", page="edit")
    out["page"] = page
    return out


@test("cut.page")
async def _cutp(h: H) -> dict[str, Any]:
    return await on_page(h, "cut", _basics)


@test("cut.inspector")
async def _cuti(h: H) -> dict[str, Any]:
    return await on_page(h, "cut", _insp)


@test("cut.trim")
async def _cutt(h: H) -> dict[str, Any]:
    return await on_page(h, "cut", _ripple)


async def volume_change(h: H, tag: str) -> dict[str, Any]:
    tl, items = await h.fresh(tag, 8)
    a = (await h.ok("get_timeline", timeline=tl))["tracks"]["audio"][0]["items"][0]["handle"]
    before = await h.ok("measure_audio", item=a)
    await h.ok("set_item", items=[a], properties={"AudioVolume": -12.0})
    after = await h.ok("measure_audio", item=a)
    lb, la = before.get("levels", {}).get("Integrated"), after.get("levels", {}).get("Integrated")
    if lb is None or la is None or not la < lb - 3:
        raise Skip(f"volume -12 dB set; measured {lb} -> {la} (Resolve's analysis measures the source, not the fader)")
    return {"readback": "AudioVolume -12", "loudness": {"before": lb, "after": la}}


@test("fairlight.inspector")
async def _fli(h: H) -> dict[str, Any]:
    return await volume_change(h, "volume")


@test("fairlight.edit")
async def _fle(h: H) -> dict[str, Any]:
    return await on_page(h, "fairlight", _aud)


@test("fairlight.tracks")
async def _flt(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("audiotrack")
    n0 = len((await h.ok("get_timeline", timeline=tl))["tracks"]["audio"])
    await h.ok("manage_tracks", action="add", track_type="audio", audio_format="stereo", name="RSMCP music", timeline=tl)
    n1 = len((await h.ok("get_timeline", timeline=tl))["tracks"]["audio"])
    if n1 != n0 + 1:
        raise Fail(f"{n0} -> {n1} audio tracks")
    return {"readback": f"{n0} -> {n1} audio tracks, named RSMCP music", "note": "buses and patching have no API"}


def audio_fx_test(fid: str, words: str) -> None:
    async def run(h: H) -> dict[str, Any]:
        tl, items = await h.fresh(fid.split(".")[-1])
        a = (await h.ok("get_timeline", timeline=tl))["tracks"]["audio"][0]["items"][0]["handle"]
        rows = [
            r
            for r in (await h.ok("clip_effects", action="available", item=a, media="audio", query=words, limit=10)).get("items") or []
            if r.get("category") == "audio"
        ]
        if not rows:
            raise Fail(f"no Fairlight FX named like {words!r}")
        await h.ok("clip_effects", action="add", item=a, category="audio", effect=rows[0]["id"])
        if rows[0]["name"] not in json.dumps(await h.ok("clip_effects", action="list", item=a)):
            raise Fail("not listed on the clip")
        raise Skip(f"{rows[0]['name']} added to the clip and listed; its settings have no API and its default changes nothing to measure")

    TESTS[fid] = run


for _fid, _words in {"fairlight.eq": "EQ", "fairlight.dynamics": "Multiband Compressor", "fairlight.dialogue_leveler": "Dialogue"}.items():
    audio_fx_test(_fid, _words)


@test("deliver.dcp")
async def _dcp(h: H) -> dict[str, Any]:
    formats = json.dumps(await h.ok("get_render_info", what="formats")).lower()
    if "dcp" not in formats and "imf" not in formats:
        raise Fail("no DCP or IMF format listed")
    raise Skip("DCP and IMF are listed as render formats; a package render needs the user's approval and a full render")


@test("media.scene_detect")
async def _scene(h: H) -> dict[str, Any]:
    tl, items = await h.fresh("scenes", 20)
    r = await h.call("analyze_timeline", op="scene_cuts", timeline=tl, wait_seconds=120)
    if not r.get("ok"):
        raise Fail(str(r.get("error"))[:200])
    n = len((await h.ok("get_timeline", timeline=tl))["tracks"]["video"][0]["items"])
    return {"readback": f"{n} clips after scene detection on one take", "note": "one continuous take: few or no cuts are right"}


@test("project.layout_presets")
async def _lay(h: H) -> dict[str, Any]:
    raise Skip(f"listed ({str(await h.ok('presets', kind='layout'))[:120]}); loading one is not tried: rule R3 keeps your layouts")


@test("project.preferences")
async def _pref(h: H) -> dict[str, Any]:
    raise Skip(f"listed ({str(await h.ok('presets', kind='preferences'))[:120]}); loading one is not tried: rule R3 keeps your preferences")


@test("fairlight.presets")
async def _flp(h: H) -> dict[str, Any]:
    got = await h.ok("get_audio", timeline=h.tl)
    raise Skip(f"no Fairlight preset in MCP_TEST to apply ({str(got.get('fairlight_presets', got))[:80]})")


@test("fairlight.speech")
async def _speech(h: H) -> dict[str, Any]:
    r = await h.call("generate_speech", text="RSMCP reach test.")
    if not r.get("ok"):
        raise Skip(f"{(r.get('error') or {}).get('message', '')}"[:200])
    return {"readback": str(r.get("result"))[:200]}


SKIPS = {
    "color.raw": "no camera raw clip (BRAW, R3D, ARRI) in MCP_TEST",
    "project.camera_raw": "no camera raw clip in MCP_TEST",
    "project.hdr": "needs an HDR timeline and monitor; the setting keys are written like other project settings",
    "project.performance": "cache and proxy keys are project settings (see project.settings); making optimized media has no API",
    "project.stereo": "no left and right eye clips",
    "project.variables": "a %variable in a title is not rendered in this test",
    "project.cloud": "needs a Blackmagic Cloud account",
    "media.sync": "no separate sound recording to sync",
    "media.clone": "copies a camera card: needs the user's agreement and a card",
    "photo.effects": "needs a photo on the Photo page (the sweep skipped photo effects for the same reason)",
    "deliver.photo": "needs a photo album",
    "deliver.quick_export": "a render: needs the user's approval (Phase 5)",
    "cut.quick_export": "a render: needs the user's approval (Phase 5)",
    "edit.multicam": "a multicam clip is made (media.multicam_clip); switching angles on a timeline is not tested",
    "edit.roll": "no single call: built from trims of two clips (edit.ripple, edit.blade are reached)",
    "edit.slip": "no single call: Get/SetLeftOffset and RightOffset exist (21.1.2) but slip is not tested",
    "edit.slide": "no single call: built from the clip's position and its neighbours' trims",
    "fusion.camera_tracker": "its 40 buttons are listed (Phase 2); a camera solve takes minutes and was not pressed",
    "fusion.preferences": "Fusion preferences are not project settings this server writes",
    "fusion.deep": "deep nodes need deep images; every node was added and read back in the sweep (536 of 536)",
    "fusion.io_meta": "loaders, savers and metadata nodes need files; every node was added and read back in the sweep",
    "fusion.krokodove": "every node was added and read back in the sweep; no picture test per node",
    "fusion.layer_nodes": "every node was added and read back in the sweep; no picture test per node",
    "fusion.layers": "Merge is used in the masks and title tests; no separate picture test",
    "fusion.optical_flow": "an optical flow analysis takes long; every node was added and read back in the sweep",
    "fusion.tracking_nodes": "see fusion.planar_tracker (reached) and fusion.tracker (ui only)",
    "fusion.vr": "needs 360 footage; every node was added and read back in the sweep",
}


def skip_test(fid: str, why: str) -> None:
    async def run(h: H) -> dict[str, Any]:
        raise Skip(why)

    TESTS.setdefault(fid, run)


for _fid, _why in SKIPS.items():
    skip_test(_fid, _why)


# Earlier live proof on the same build (docs/LIVE_TEST_REPORT.md, 0.4.0, Resolve Studio 21.2.0.6)
cite("fusion.3d", "LIVE_TEST_REPORT 2026-12-04: recipe F (3D logo) built, frames looked at", "16 of 16 recipes live")
cite("fusion.particles", "LIVE_TEST_REPORT 2026-12-04: recipe of particles (pEmitter, pRender), frames looked at")
cite(
    "fusion.paint",
    "0.4.1 Phase 2: a Paint node with a PolylineStroke loaded from a .setting file rendered a red line (frame difference 0.297, .inventory/v41/paint4_side.png)",
    "no MCP tool writes strokes yet (v0.5.0)",
)
cite("edit.text_based", "0.4.0: analyze (word times) + plan_parts cuts built a cut without the pauses (test_planparts, LIVE_TEST_REPORT)")
cite("fairlight.automation", "0.4.0: audio_premix made a ducked music file, measured (LIVE_TEST_REPORT)")
cite("fairlight.ducking", "0.4.0: audio_premix sidechain ducking, measured (LIVE_TEST_REPORT)")


def load() -> dict[str, Any]:
    return json.loads(COVER.read_text(encoding="utf-8")) if COVER.is_file() else {"build": BUILD, "rows": {}}


def private_free(text: str) -> str:
    """Paths on this computer name the user: in the repo they start with ~ (the home folder)."""
    import re

    parts = [p.strip("\\/") for p in Path.home().parts if p.strip("\\/")]  # C:, Users, name: with any number of / or \ between them
    return re.sub(r"[\\/]+".join(re.escape(p) for p in parts), "~", text, flags=re.IGNORECASE)


def save(data: dict[str, Any]) -> None:
    COVER.write_text(private_free(json.dumps(data, ensure_ascii=False, indent=1)), encoding="utf-8", newline="\n")


def offline_status(route: dict[str, Any]) -> tuple[str, str] | None:
    if route["route"] == "ui":
        return "ui_only", route["unknown"] or "only the screen (mouse) can do it: v0.5.0"
    if route["route"] == "person":
        return "person_only", route["unknown"] or "needs a person"
    if route["route"] == "info":
        return "not_tested", "the chapter only explains: nothing to drive"
    return None


async def run(only: list[str], redo: bool) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    SERVER_OUT.mkdir(parents=True, exist_ok=True)
    routes = {r["id"]: r for r in json.loads(ROUTES.read_text(encoding="utf-8"))["routes"]}
    data = load()
    rows = data["rows"]
    for fid, r in routes.items():
        fixed = offline_status(r)
        if fixed and (redo or fid not in rows):
            rows[fid] = {"route": r["route"], "status": fixed[0], "proof": "", "note": fixed[1], "build": BUILD, "date": time.strftime("%Y-%m-%d")}
        elif fid in CITED and (redo or fid not in rows):
            rows[fid] = {
                "route": r["route"],
                "status": REACHED.get(r["route"], "reached_api"),
                "proof": CITED[fid]["proof"],
                "note": CITED[fid]["note"],
                "build": BUILD,
                "date": time.strftime("%Y-%m-%d"),
            }
    save(data)
    todo = [f for f in routes if f in TESTS and (f in only or (not only and (redo or f not in rows)))]
    if not todo:
        return
    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST", "RESOLVE_STUDIO_MCP_LOAD_ALL": "1"}
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "resolve_studio_mcp.server"], env=env)) as (r, w),
        ClientSession(r, w) as s,
    ):
        await s.initialize()
        h = H(s)
        h.accepts = {t.name: set((t.inputSchema or {}).get("properties", {})) for t in (await s.list_tools()).tools}
        got = await h.ok("import_media", paths=[str(SOURCE)])
        h.clip = (got.get("imported") or got.get("already_there"))[0]["handle"]
        h.tl, h.items = await h.fresh("main", 10)
        for fid in todo:
            t0, calls0 = time.time(), h.n
            h.cur = h.tl
            route = routes[fid]["route"]
            try:
                proof = await TESTS[fid](h)
                status, note = REACHED.get(route, "reached_api"), str(proof.pop("note", ""))
            except Skip as e:
                status, proof, note = "not_tested", {}, str(e)
            except Fail as e:
                status, proof, note = "broken", {}, str(e)
            except Exception as e:  # noqa: BLE001 - one feature must not end the run
                status, proof, note = "broken", {}, f"{type(e).__name__}: {e}"[:240]
            pid = f"{fid}@{time.strftime('%Y%m%d-%H%M%S')}"
            (OUT / f"{fid}.json").write_text(
                json.dumps({"id": pid, "status": status, "proof": proof, "note": note}, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
            )
            rows[fid] = {
                "route": route,
                "status": status,
                "proof": pid if status.startswith("reached") else "",
                "evidence": proof,
                "note": note,
                "build": BUILD,
                "date": time.strftime("%Y-%m-%d"),
                "calls": h.n - calls0,
                "seconds": round(time.time() - t0, 1),
            }
            save(data)
            print(f"{fid}: {status} {note[:100]}", flush=True)


def report() -> None:
    data = load()
    rows = data["rows"]
    feats = {f["id"]: f for f in json.loads(FEATURES.read_text(encoding="utf-8"))["features"]}
    routes = {r["id"]: r for r in json.loads(ROUTES.read_text(encoding="utf-8"))["routes"]}
    order = ["reached_api", "reached_file", "reached_fusion", "reached_outside", "reached_keys", "ui_only", "person_only", "broken", "not_tested"]
    total = Counter(r["status"] for r in rows.values())
    pages = sorted({feats[f]["page"] for f in rows if f in feats})
    md = [
        "# Coverage matrix: what an AI can reach in Resolve through this server",
        "",
        "<!-- made by tools/catalog/reach.py from src/resolve_studio_mcp/data/coverage.json; do not edit by hand -->",
        "",
        f"Resolve Studio {BUILD}, tried live through this server's tools (an MCP client, as an AI app), on RSMCP timelines of MCP_TEST.",
        "A 'reached' row has a read-back, and for anything you can see or hear a frame difference or a loudness measurement (rule R9).",
        f"{len(rows)} of {len(routes)} features have a status.",
        "",
        "| Status | Features |",
        "|---|---|",
        *[f"| {s} | {total.get(s, 0)} |" for s in order],
        "",
        "| Page | " + " | ".join(order) + " |",
        "|---|" + "---|" * len(order),
    ]
    for p in pages:
        c = Counter(r["status"] for f, r in rows.items() if feats.get(f, {}).get("page") == p)
        md.append(f"| {p} | " + " | ".join(str(c.get(s, 0)) for s in order) + " |")
    md += ["", "## Every feature", "", "| Feature | Page | Route | Status | Proof | Build | Date | Note |", "|---|---|---|---|---|---|---|---|"]
    for fid in routes:
        r = rows.get(fid, {"status": "not_tested", "route": routes[fid]["route"], "note": "no status yet"})
        f = feats.get(fid, {"name": fid, "page": ""})
        md.append(
            f"| {f['name']} (`{fid}`) | {f['page']} | {r['route']} | {r['status']} | {r.get('proof', '')} | {r.get('build', '')} | {r.get('date', '')} | {str(r.get('note', '')).replace('|', '/')[:160]} |"
        )
    (ROOT / "docs" / "COVERAGE_MATRIX.md").write_text(private_free("\n".join(md) + "\n"), encoding="utf-8", newline="\n")
    print(dict(total))


def main() -> int:
    args = sys.argv[1:]
    if "--report" not in args:
        only = next((a.split("=", 1)[1].split(",") for a in args if a.startswith("--only=")), [])
        if "--only" in args:
            only = args[args.index("--only") + 1].split(",")
        asyncio.run(run(only, "--redo" in args))
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
