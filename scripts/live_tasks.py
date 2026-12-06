"""Thirty editing jobs in a real Resolve, each one checked by what can be seen or measured afterwards.

    python scripts/live_tasks.py --out D:/tmp/tasks [--speech talk.mp4] [--report docs/EVAL_TASKS.md] [--only 7,12]

No AI takes part: the jobs show that the tools do what is asked, not that a model picks them (tests/evals/tool_selection.py does that).
Works only in the project MCP_TEST. Test footage is made with ffmpeg.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

FPS, W, H = 24, 1280, 720
TASKS: list[tuple[str, str, Callable[[Any], Awaitable[None]]]] = []


def task(area: str, wish: str) -> Callable[[Any], Any]:
    def add(fn: Any) -> Any:
        TASKS.append((area, wish, fn))
        return fn

    return add


class Wrong(Exception):
    """The job was not done as asked."""


def want(good: Any, why: Any) -> None:
    if not good:
        raise Wrong(str(why)[:300])


def probe(path: str) -> dict[str, Any]:
    what = "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate"
    cmd = ["ffprobe", "-v", "error", "-show_entries", what, "-of", "json", path]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
    data: dict[str, Any] = json.loads(out.stdout)
    return data


def ffmpeg_says(path: str, *args: str) -> str:
    cmd = ["ffmpeg", "-i", path, *args, "-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL).stderr


def handle(d: dict[str, Any], key: str = "timeline") -> str:
    v = d.get(key)
    return str(v["handle"] if isinstance(v, dict) else v or "")


def rendered(d: dict[str, Any], folder: Path) -> str:
    """The file that a job made. A plain name is in the folder that was asked for."""
    path = Path(str(d.get("file") or (d.get("check") or {}).get("file") or (d.get("files") or ["?"])[0]))
    return str(path if path.is_absolute() else folder / path)


class Eval:
    def __init__(self, raw: Any, out: Path, speech: str) -> None:
        self.raw, self.out, self.speech = raw, out, speech
        self.calls = self.errors = 0
        self.tl = ""
        self.made: list[str] = []
        self.handles: dict[str, str] = {}
        self.last_picture: Any = None

    # ------------------------------------------------------------ talking to the server
    async def call(self, tool: str, **args: Any) -> dict[str, Any]:
        """Dry run, then the real run. Returns everything in one dict. A refusal is counted."""
        data = await self.raw(tool, **args)
        self.calls += 1
        for _ in range(3):
            token = data.get("confirm_token")
            if not token:
                break
            data = await self.raw(tool, **args, dry_run=False, confirm_token=token)
            self.calls += 1
        self.errors += not data.get("ok")
        inner = data.get("result")
        return {**{k: v for k, v in data.items() if k != "result"}, **(inner if isinstance(inner, dict) else {"result": inner})}

    async def do(self, tool: str, **args: Any) -> dict[str, Any]:
        d = await self.call(tool, **args)
        want(d.get("ok"), f"{tool}: {d.get('error')}")
        return d

    async def add_file(self, key: str, path: str) -> None:
        d = await self.do("import_media", paths=[path])
        self.handles[key] = (d["imported"] or d["already_there"])[0]["handle"]

    async def job(self, tool: str, **args: Any) -> dict[str, Any]:
        d = await self.do(tool, **args)
        for _ in range(12):
            if not (d.get("job_id") and d.get("finished") is False):
                break
            d = await self.do(tool, job_id=d["job_id"], wait_seconds=45, **({"action": args["action"]} if tool == "analyze" else {}))
        want(d.get("finished") is not False, f"{tool} did not finish")
        return d

    # ------------------------------------------------------------ the timeline of this job
    async def fresh(self, *parts: tuple[str, int, int]) -> list[str]:
        clips = [{"clip": self.handles[c], "in_frame": a, "out_frame": b} for c, a, b in parts]
        d = await self.do("append_clips", new_timeline=f"RSMCP job {time.strftime('%H%M%S')} {len(self.made)}", clips=clips)
        self.tl = handle(d)
        self.made.append(self.tl)
        return await self.items()

    async def raw_items(self, kind: str, tl: str = "") -> list[dict[str, Any]]:
        g = await self.do("get_timeline", timeline=tl or self.tl)
        s = g["start_frame"]
        return [{**i, "n": n + 1, "a": i["start"] - s, "b": i["end"] - s} for n, t in enumerate(g["tracks"].get(kind, [])) for i in t["items"]]

    async def items(self, kind: str = "video") -> list[str]:
        return [i["handle"] for i in sorted(await self.raw_items(kind), key=lambda i: (i["n"], i["a"]))]

    async def spans(self, kind: str = "video", tl: str = "") -> list[tuple[int, int, int]]:
        return sorted((i["n"], i["a"], i["b"]) for i in await self.raw_items(kind, tl))

    async def names(self) -> list[str]:
        return [i["name"] for i in sorted(await self.raw_items("video"), key=lambda i: (i["n"], i["a"]))]

    async def start(self) -> int:
        return int((await self.do("get_timeline", timeline=self.tl))["start_frame"])

    async def picture(self, frame: int = 30, tl: str = "") -> Any:
        from PIL import Image

        d = await self.do("export_frame", target=tl or self.tl, frame=frame)
        self.last_picture = Image.open(io.BytesIO(base64.b64decode(d["_images"][0].data))).convert("RGB")
        return self.last_picture


def differ(a: Any, b: Any) -> float:
    from PIL import ImageChops, ImageStat

    return sum(ImageStat.Stat(ImageChops.difference(a, b.resize(a.size))).mean) / 3


def bright(a: Any) -> float:
    from PIL import ImageStat

    return sum(ImageStat.Stat(a).mean) / 3


def detail(a: Any) -> float:
    from PIL import ImageFilter, ImageStat

    return float(ImageStat.Stat(a.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0])


def joined(spans: list[tuple[int, int, int]]) -> bool:
    return all(x[2] == y[1] for x, y in zip(spans, spans[1:], strict=False))


# ------------------------------------------------------------------------------------ assembly
@task("assembly", "Put three clips one after the other")
async def rough_cut(e: Eval) -> None:
    await e.fresh(("a", 0, 48), ("b", 24, 72), ("c", 0, 24))
    want(await e.spans() == [(1, 0, 48), (1, 48, 96), (1, 96, 120)], await e.spans())
    want([n[0] for n in await e.names()] == ["a", "b", "c"], await e.names())


@task("assembly", "Lay b-roll over the middle without touching the interview")
async def b_roll(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    before = [await e.picture(10), await e.picture(50)]
    await e.do("manage_tracks", timeline=e.tl, action="add", track_type="video")
    clip = {"clip": e.handles["b"], "track": 2, "record_frame": await e.start() + 36, "in_frame": 0, "out_frame": 24, "media": "video"}
    await e.do("append_clips", timeline=e.tl, clips=[clip])
    want(await e.spans() == [(1, 0, 96), (2, 36, 60)], await e.spans())
    want(differ(before[0], await e.picture(10)) < 1 and differ(before[1], await e.picture(50)) > 20, "the b-roll is not only in the middle")


@task("assembly", "Put a title on the beginning")
async def title(e: Eval) -> None:
    await e.fresh(("a", 0, 168))
    before, later = await e.picture(6), await e.picture(160)
    await e.do("manage_tracks", timeline=e.tl, action="add", track_type="video")
    await e.do("insert_element", timeline=e.tl, kind="fusion_title", name="Text+", text="HELLO WORLD", timecode="01:00:00:00", track=2)
    want([s for s in await e.spans() if s[0] == 1] == [(1, 0, 168)], "the clip below was moved or cut")
    change = differ(before, await e.picture(6))
    want(0.5 < change < 80, f"no title to see ({change:.1f})")
    want(differ(later, await e.picture(160)) < 1, "the title is also at the end")


@task("assembly", "Put music on its own track")
async def music(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    await e.do("manage_tracks", timeline=e.tl, action="add", track_type="audio", name="Music", audio_format="stereo")
    track = max(s[0] for s in await e.spans("audio")) + 1
    clip = {"clip": e.handles["beat"], "track": track, "record_frame": await e.start(), "media": "audio", "in_frame": 0, "out_frame": 96}
    await e.do("append_clips", timeline=e.tl, clips=[clip])
    want((track, 0, 96) in await e.spans("audio") and await e.spans() == [(1, 0, 96)], await e.spans("audio"))


@task("assembly", "Build a whole cut from one plan and leave the old timeline alone")
async def plan(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    old = e.tl
    on = {"type": "video", "index": 1}
    parts = [
        {"id": f"c{n}", "source": "a", "src_in": n * 30, "src_out": n * 30 + 20, "record": n * 20, "track": on, "media": "video", "reason": "part"}
        for n in range(4)
    ]
    p = {
        "meta": {"plan_version": "1.0", "goal": "job", "video_type": "other"},
        "target": {"timeline_name": f"RSMCP job plan {time.strftime('%H%M%S')}", "fps": FPS, "width": W, "height": H, "based_on": old},
        "sources": [{"id": "a", "path": str(e.out / "a.mov"), "fps": FPS, "license": {"type": "own"}}],
        "clips": parts,
        "markers": [{"frame": 30, "name": "middle"}],
    }
    d = await e.do("edit_plan", action="dry_run", plan=p)
    if d.get("confirm_token"):
        d = await e.do("edit_plan", action="apply", plan=p, confirm_token=d["confirm_token"])
    new = handle(d)
    e.made.append(new)
    want(await e.spans(tl=new) == [(1, n * 20, n * 20 + 20) for n in range(4)], await e.spans(tl=new))
    want(await e.spans(tl=old) == [(1, 0, 96)], "the old timeline changed")


# ------------------------------------------------------------------------------------ repair
@task("repair", "Delete the middle clip and close the hole")
async def ripple(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("b", 0, 24), ("c", 0, 48))
    await e.do("arrange_items", timeline=e.tl, action="ripple_delete", items=[clips[1]])
    want(await e.spans() == [(1, 0, 48), (1, 48, 96)] and [n[0] for n in await e.names()] == ["a", "c"], await e.spans())


@task("repair", "Close every gap")
async def gaps(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("b", 0, 24), ("c", 0, 48))
    await e.do("arrange_items", timeline=e.tl, action="delete", items=[clips[1]])
    if sound := [i["handle"] for i in await e.raw_items("audio") if i["a"] == 48]:
        await e.do("arrange_items", timeline=e.tl, action="delete", items=sound)
    want(not joined(await e.spans()), "there was no gap to close")
    await e.do("arrange_items", timeline=e.tl, action="delete_gaps")
    want(joined(await e.spans()) and len(await e.spans()) == 2, await e.spans())


@task("repair", "Cut half a second off the end of a clip and close up")
async def trim(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("b", 0, 48))
    await e.do("timeline_edit", timeline=e.tl, action="ripple_trim", item=clips[0], edge="end", by=12)
    want(await e.spans() == [(1, 0, 36), (1, 36, 84)], await e.spans())


@task("repair", "Split a clip, then take it back")
async def split_undo(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    await e.do("perform", timeline=e.tl, operation="split", frame=40)
    want(await e.spans() == [(1, 0, 40), (1, 40, 96)], await e.spans())
    snaps = await e.do("timeline_versions", action="list", timeline=e.tl)
    d = await e.do("timeline_versions", action="rollback", timeline=e.tl, snapshot=snaps["snapshots"][0]["snapshot"])
    tl = handle(d) or handle(d, "new_timeline") or e.tl
    if tl != e.tl:
        e.made.append(tl)
    want(await e.spans(tl=tl) == [(1, 0, 96)], await e.spans(tl=tl))


@task("repair", "Switch a clip off without deleting it")
async def disable(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("b", 0, 48))
    await e.do("set_item", timeline=e.tl, items=[clips[1]], enabled=False)
    want(len(await e.spans()) == 2 and bright(await e.picture(70)) < 3 and bright(await e.picture(20)) > 20, "it can still be seen")


@task("repair", "Find the pause in a recording")
async def pause(e: Eval) -> None:
    d = await e.job("analyze", action="silence", source=str(e.out / "pause.wav"), min_silence=0.5, wait_seconds=40)
    want([s for s in d.get("silence", []) if abs(s["from"] - 2) < 0.15 and abs(s["to"] - 4) < 0.15], d.get("silence"))


@task("repair", "Make a quiet clip as loud as it should be")
async def louder(e: Eval) -> None:
    await e.fresh(("quiet", 0, 120))
    sound = (await e.items("audio"))[0]
    await e.do("edit_audio", timeline=e.tl, action="normalize", items=[sound], target_level=-6.0)
    name = f"loud_{time.strftime('%H%M%S')}"
    d = await e.job("render_timeline", timeline=e.tl, format="mp4", codec="H264", folder=str(e.out), file_name=name, wait_seconds=45)
    peak = float(ffmpeg_says(rendered(d, e.out), "-af", "volumedetect").split("max_volume:")[1].split("dB")[0])
    before = float(ffmpeg_says(str(e.out / "quiet.mov"), "-af", "volumedetect").split("max_volume:")[1].split("dB")[0])
    want(abs(peak + 6) < 1.5, f"the loudest place of the render is {peak} dB, wanted -6; the source has {before} dB")


@task("repair", "Put another file in the place of a clip")
async def replace(e: Eval) -> None:
    copy = e.out / f"swap_{time.strftime('%H%M%S')}.mov"
    shutil.copy2(e.out / "a.mov", copy)
    await e.add_file("swap", str(copy))
    await e.fresh(("swap", 0, 96))
    before = await e.picture(30)
    await e.do("manage_media", action="replace", clips=[e.handles["swap"]], path=str(e.out / "b.mov"))
    await asyncio.sleep(1.5)
    want(await e.spans() == [(1, 0, 96)] and differ(before, await e.picture(30)) > 20, "the old picture is still there")


# ------------------------------------------------------------------------------------ sequencing
@task("sequencing", "Insert a shot in the middle and push the rest")
async def insert(e: Eval) -> None:
    await e.fresh(("a", 0, 48), ("b", 0, 48))
    await e.do("timeline_edit", timeline=e.tl, action="insert", frame=48, clip=e.handles["c"], in_frame=0, out_frame=24)
    want(await e.spans() == [(1, 0, 48), (1, 48, 72), (1, 72, 120)] and [n[0] for n in await e.names()] == ["a", "c", "b"], await e.spans())


@task("sequencing", "Overwrite one second without changing the length")
async def overwrite(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    await e.do("timeline_edit", timeline=e.tl, action="overwrite", frame=36, clip=e.handles["b"], in_frame=0, out_frame=24)
    want(await e.spans() == [(1, 0, 36), (1, 36, 60), (1, 60, 96)], await e.spans())


@task("sequencing", "Make a four-second shot fill exactly two seconds")
async def fit(e: Eval) -> None:
    await e.fresh(("a", 0, 48))
    await e.do(
        "timeline_edit", timeline=e.tl, action="fit_to_fill", frame=48, clip=e.handles["b"], in_frame=0, out_frame=96, length=48, media="video"
    )
    want(await e.spans() == [(1, 0, 48), (1, 48, 96)], await e.spans())


@task("sequencing", "Cut on the beat of the music")
async def beats(e: Eval) -> None:
    d = await e.job("analyze", action="beats", source=str(e.out / "beat.wav"), wait_seconds=40)
    rows = next((v for k, v in d.items() if isinstance(v, list) and len(v) > 4 and "beat" in k), [])
    times = [float(x["time"] if isinstance(x, dict) else x) for x in rows][:5]
    want(len(times) == 5, json.dumps(d, default=str))
    want(all(abs(t / 0.5 - round(t / 0.5)) * 0.5 < 0.06 for t in times), f"not on the clicks of the file: {times}")
    cuts = [round(t * FPS) for t in times]
    await e.fresh(*[("abc"[n % 3], 0, b - a) for n, (a, b) in enumerate(zip(cuts, cuts[1:], strict=False))])
    want([s[2] for s in await e.spans()] == [c - cuts[0] for c in cuts[1:]], await e.spans())


@task("sequencing", "Blend two shots into each other")
async def dissolve(e: Eval) -> None:
    clips = await e.fresh(("a", 48, 96), ("b", 48, 96))
    cut = [await e.picture(44), await e.picture(52)]
    await e.do("clip_effects", timeline=e.tl, action="add_transition", item=clips[0], effect="Cross Dissolve", position="end", duration=24)
    mixed = await e.picture(48)
    want(differ(mixed, cut[0]) > 5 and differ(mixed, cut[1]) > 5, f"no mix: {differ(mixed, cut[0]):.1f}, {differ(mixed, cut[1]):.1f}")


@task("sequencing", "Fade to black at the end")
async def fade(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 96))
    await e.do("set_item", timeline=e.tl, items=[clips[0]], fade_out=24)
    want(bright(await e.picture(94)) < 0.4 * bright(await e.picture(40)), "the end is not dark")


@task("sequencing", "Mark three places with notes")
async def markers(e: Eval) -> None:
    await e.fresh(("a", 0, 96))
    rows = [{"frame": f, "color": c, "name": n} for f, c, n in ((10, "Red", "one"), (40, "Blue", "two"), (80, "Green", "three"))]
    await e.do("edit_markers", timeline=e.tl, action="add", target="timeline", markers=rows)
    text = json.dumps(await e.do("get_markers", target="timeline"), default=str)
    want(all(f'"{n}"' in text for n in ("one", "two", "three")), text)


# ------------------------------------------------------------------------------------ repurpose
async def reframe(e: Eval, width: int, height: int) -> None:
    await e.fresh(("a", 0, 48))
    old = await e.picture(20)
    name = f"RSMCP job {width}x{height} {time.strftime('%H%M%S')}"
    new = handle(await e.do("reframe_timeline", timeline=e.tl, width=width, height=height, name=name, smart_reframe=False))
    e.made.append(new)
    want(differ(old, await e.picture(20)) < 1, "the wide one changed")
    p = await e.picture(20, new)
    want(abs(p.width / p.height - width / height) < 0.02, p.size)
    want(bright(p.crop((0, 0, p.width, p.height // 12))) > 5, "black bars at the top")


@task("repurpose", "Make a 9:16 copy for phones")
async def vertical(e: Eval) -> None:
    await reframe(e, 1080, 1920)


@task("repurpose", "Make a square copy")
async def square(e: Eval) -> None:
    await reframe(e, 1080, 1080)


@task("repurpose", "Speed ramp as a new file")
async def ramp(e: Eval) -> None:
    parts = [{"start": 0, "end": 2, "speed": 2.0}, {"start": 2, "end": 3, "speed": 0.5}]
    d = await e.job("retime_media", source=str(e.out / "a.mov"), parts=parts, wait_seconds=40)
    length = float(probe(rendered(d, e.out))["format"]["duration"])
    want(abs(length - 3.0) < 0.1, f"{length} seconds instead of 3")


@task("repurpose", "Slowly push in")
async def push_in(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 96))
    a, b = await e.picture(1), await e.picture(90)
    await e.do("clip_zoom", timeline=e.tl, item=clips[0], keys=[{"frame": 0, "zoom": 1.0}, {"frame": 95, "zoom": 1.5}])
    want(differ(a, await e.picture(1)) < 6 and differ(b, await e.picture(90)) > 8, "no zoom to see")


@task("repurpose", "Make subtitles from speech")
async def subtitles(e: Eval) -> None:
    want(e.speech, "no --speech file")
    await e.add_file("speech", e.speech)
    await e.fresh(("speech", 0, 480))
    await e.do("analyze_timeline", timeline=e.tl, op="subtitles", language="english", wait_seconds=120)
    rows: list[dict[str, Any]] = []
    for _ in range(12):
        if rows := await e.raw_items("subtitle"):
            break
        await asyncio.sleep(10)
    text = " ".join(i["name"] for i in rows)
    want(len(rows) >= 2 and len(text.split()) > 10, text)


@task("repurpose", "Send the cut to another program and read it back")
async def roundtrip(e: Eval) -> None:
    await e.fresh(("a", 0, 48), ("b", 24, 72))
    path = e.out / f"cut_{time.strftime('%H%M%S')}.otio"
    await e.do("interchange", timeline=e.tl, action="export", format="otio", path=str(path))
    new = handle(await e.do("interchange", action="import", path=str(path), name=f"RSMCP job back {time.strftime('%H%M%S')}"))
    e.made.append(new)
    want(await e.spans(tl=new) == await e.spans(), await e.spans(tl=new))


# ------------------------------------------------------------------------------------ Resolve
@task("Resolve", "Give three shots the same grade")
async def same_grade(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("a", 0, 48), ("a", 0, 48))
    plain = await e.picture(10)
    await e.do("set_grade", timeline=e.tl, item=clips[0], slope=[1.3, 1.0, 0.6], saturation=0.5)
    one = await e.picture(10)
    want(differ(plain, one) > 5, "the first grade changed nothing")
    await e.do("apply_grade", timeline=e.tl, action="copy", item=clips[0], targets=clips[1:], acknowledge_trap=True)
    want(differ(one, await e.picture(58)) < 1.5 and differ(one, await e.picture(106)) < 1.5, "the others look different")


@task("Resolve", "Match a dark shot to a bright one")
async def match(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48), ("dark", 0, 48))
    good, dark = bright(await e.picture(20)), bright(await e.picture(68))
    want(dark < 0.7 * good, "the dark clip is not dark")
    gain, now = 1.0, dark
    for _ in range(4):  # correct, look, correct again
        if abs(now - good) / good < 0.05:
            break
        gain = min(6.0, gain * good / now)
        await e.do("set_grade", timeline=e.tl, item=clips[1], slope=[round(gain, 3)] * 3)
        now = bright(await e.picture(68))
    want(abs(now - good) / good < 0.08, f"bright {good:.0f}, was {dark:.0f}, is {now:.0f}")


@task("Resolve", "Blur a shot with Fusion")
async def blur(e: Eval) -> None:
    clips = await e.fresh(("a", 0, 48))
    before = detail(await e.picture(20))
    await e.do("fusion_comps", timeline=e.tl, action="add", item=clips[0])
    await e.do("edit_fusion", timeline=e.tl, op="add_tool", item=clips[0], tool_id="Blur", tool_name="Soft")
    await e.do("edit_fusion", timeline=e.tl, op="connect", item=clips[0], tool_name="Soft", input_id="Input", source_tool="MediaIn1")
    await e.do("edit_fusion", timeline=e.tl, op="connect", item=clips[0], tool_name="MediaOut1", input_id="Input", source_tool="Soft")
    await e.do("edit_fusion", timeline=e.tl, op="set_inputs", item=clips[0], tool_name="Soft", inputs={"XBlurSize": 25})
    after = detail(await e.picture(20))
    want(after < 0.6 * before, f"detail {before:.1f} -> {after:.1f}")


@task("Resolve", "Deliver an H.264 file and check it")
async def deliver(e: Eval) -> None:
    await e.fresh(("a", 0, 48), ("b", 0, 48))
    name = f"job_{time.strftime('%H%M%S')}"
    d = await e.job("render_timeline", timeline=e.tl, format="mp4", codec="H264", folder=str(e.out), file_name=name, wait_seconds=45)
    path = rendered(d, e.out)
    p = probe(path)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    sound = any(s["codec_type"] == "audio" for s in p["streams"])
    want(v["codec_name"] == "h264" and abs(float(p["format"]["duration"]) - 4.0) < 0.15 and sound, p)
    want("black_start" not in ffmpeg_says(path, "-vf", "blackdetect=d=0.1", "-an"), "black frames in the file")


# ------------------------------------------------------------------------------------ footage and running
def footage(out: Path) -> dict[str, Path]:
    def make(name: str, *args: str) -> Path:
        path = out / name
        if not path.is_file():
            subprocess.run(["ffmpeg", "-y", "-v", "error", *args, str(path)], check=True, timeout=300, stdin=subprocess.DEVNULL)
        return path

    def movie(name: str, video: str, audio: str = "sine=frequency=440:duration=10") -> Path:
        return make(
            name, "-f", "lavfi", "-i", video, "-f", "lavfi", "-i", audio, "-c:v", "prores_ks", "-c:a", "pcm_s16le", "-ar", "48000", "-shortest"
        )

    size = f"size={W}x{H}:rate={FPS}:duration=10"
    click = "aevalsrc='0.8*sin(2*PI*1000*t)*lt(mod(t,0.5),0.03)':s=48000:d=10"
    hole = "aevalsrc='0.3*sin(2*PI*300*t)*(lt(t,2)+gt(t,4))':s=48000:d=6"
    return {
        "a": movie("a.mov", f"testsrc2={size}"),
        "b": movie("b.mov", f"smptehdbars={size}", "sine=frequency=660:duration=10"),
        "c": movie("c.mov", f"rgbtestsrc={size}", "sine=frequency=220:duration=10"),
        "dark": movie("dark.mov", f"testsrc2={size},format=rgb24,colorchannelmixer=rr=0.4:gg=0.4:bb=0.4"),
        "quiet": movie("quiet.mov", f"testsrc2={size}", "sine=frequency=440:duration=10,volume=0.3"),
        "beat": make("beat.wav", "-f", "lavfi", "-i", click, "-ac", "2"),
        "pause": make("pause.wav", "-f", "lavfi", "-i", hole, "-ac", "2"),
    }


async def run(e: Eval, only: set[int]) -> list[dict[str, Any]]:
    files = footage(e.out)
    hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in files.items()}
    for k, p in files.items():
        if k != "pause":
            await e.add_file(k, str(p))
    await e.fresh(("a", 0, 72), ("b", 0, 72))
    guard, guarded, picture = e.tl, await e.spans(), await e.picture(30)
    (e.out / "pictures").mkdir(exist_ok=True)
    rows = []
    for n, (area, wish, fn) in enumerate(TASKS, 1):
        if only and n not in only:
            continue
        e.calls = e.errors = 0
        e.last_picture = None
        t0, why, result = time.time(), "", "PASS"
        try:
            await fn(e)
        except Wrong as exc:
            result, why = "FAIL", str(exc)
        except Exception as exc:  # noqa: BLE001 - write it down and go on
            result, why = "ERROR", f"{type(exc).__name__}: {exc}"[:300]
        calls, errors, seconds = e.calls, e.errors, time.time() - t0
        if e.last_picture is not None:
            p = e.last_picture
            p.resize((320, round(320 * p.height / p.width))).save(e.out / "pictures" / f"{n:02}.png")
        # did it break something else?
        same = all(hashlib.sha256(files[k].read_bytes()).hexdigest() == h for k, h in hashes.items())
        safe = same and await e.spans(tl=guard) == guarded
        rows.append(
            {
                "n": n,
                "area": area,
                "wish": wish,
                "result": result,
                "safe": safe,
                "calls": calls,
                "errors": errors,
                "seconds": round(seconds, 1),
                "why": why,
            }
        )
        print(f"{result:5} {n:2} {wish}  ({calls} calls, {seconds:.0f} s){'' if safe else '  SOMETHING ELSE CHANGED'}  {why}", flush=True)
    if differ(picture, await e.picture(30, guard)) > 1:
        print("the guard timeline looks different")
        for r in rows:
            r["safe"] = False
    gone = 0
    for tl in e.made:  # only the timelines that this run made
        gone += bool((await e.call("manage_timeline", action="delete", timeline=tl)).get("ok"))
    print(f"{gone} of {len(e.made)} test timelines deleted")
    return rows


def report(rows: list[dict[str, Any]], version: str, home: str = str(Path.home())) -> str:
    lines = [
        "# Editing jobs in a real Resolve",
        "",
        f"Made by `scripts/live_tasks.py` on {time.strftime('%Y-%m-%d')}, Resolve {version}. No AI took part: the script asked for each job.",
        "",
        f"- Jobs done as asked: {sum(r['result'] == 'PASS' for r in rows)} of {len(rows)}",
        f"- Jobs that changed something else (another timeline or a source file): {sum(not r['safe'] for r in rows)}",
        f"- Calls: {sum(r['calls'] for r in rows)}, refused: {sum(r['errors'] for r in rows)}, seconds: {sum(r['seconds'] for r in rows):.0f}",
        "",
        "| # | Area | Job | Result | Nothing else changed | Calls | Refused | Seconds | Why |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        why = r["why"].replace("|", "/").replace("\n", " ")
        for form in (home, home.replace("\\", "\\\\"), Path(home).as_posix()):
            why = why.replace(form, "~")
        lines.append(
            f"| {r['n']} | {r['area']} | {r['wish']} | {r['result']} | {'yes' if r['safe'] else 'NO'} | {r['calls']} | {r['errors']} | {r['seconds']} | {why} |"
        )
    return "\n".join([*lines, ""])


async def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path.home() / "Documents" / "resolve-studio-mcp" / "jobs")
    ap.add_argument("--speech", default="", help="a video or sound file with English speech")
    ap.add_argument("--report", type=Path)
    ap.add_argument("--only", default="", help="numbers of jobs, with commas")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    dirs = os.pathsep.join(str(p) for p in (a.out, *([Path(a.speech).parent] if a.speech else [])))
    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST", "RESOLVE_STUDIO_MCP_TOOLSETS": "all", "RESOLVE_STUDIO_MCP_ALLOWED_DIRS": dirs}
    server = StdioServerParameters(command=sys.executable, args=["-m", "resolve_studio_mcp.server"], env=env)
    async with stdio_client(server) as (r, w), ClientSession(r, w) as s:
        await s.initialize()

        async def raw(tool: str, **kw: Any) -> dict[str, Any]:
            res = await s.call_tool(tool, kw)
            data = json.loads(next(c.text for c in res.content if c.type == "text"))
            data["_images"] = [c for c in res.content if c.type == "image"]
            return dict(data)

        state = (await raw("status"))["result"]
        if not state["connected"] or state["resolve"].get("project") != "MCP_TEST":
            print("Open the project MCP_TEST in DaVinci Resolve first.")
            return 2
        rows = await run(Eval(raw, a.out, a.speech), {int(x) for x in a.only.split(",") if x})
        if a.report:
            a.report.write_text(report(rows, str(state["resolve"].get("version", "?"))), encoding="utf-8", newline="\n")
        print(sum(r["result"] == "PASS" for r in rows), "of", len(rows))
        return 0 if all(r["result"] == "PASS" and r["safe"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
