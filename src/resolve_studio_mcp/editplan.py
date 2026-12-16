"""Edit plans: check a plan, say how each step is done, build it as a new timeline, and compare the result with the plan.

Frames: a plan counts from 0 at the start of the timeline. Resolve counts from the timeline's start frame. Only `absolute` and
`relative` convert between the two.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema

from . import fusion_build
from .engine import Ctx
from .errors import ResolveError, need
from .handles import timelines, track_items, uid
from .toolsets.common import end_frame, insert_safely, pick, settings_write, timecode_of
from .toolsets.fusion_ops import set_title_text

NC = {"cc-by-nc"}
NEEDS_CREDIT = {"cc-by", "cc-by-sa", "cc-by-nc"}


@lru_cache(maxsize=1)
def schema() -> dict[str, Any]:
    return json.loads(resources.files("resolve_studio_mcp.schemas").joinpath("edit_plan.schema.json").read_text(encoding="utf-8"))


def absolute(start_frame: int, frame: int) -> int:
    """Plan frame -> Resolve frame."""
    return int(start_frame) + int(frame)


def relative(start_frame: int, frame: float) -> int:
    """Resolve frame -> plan frame."""
    return round(frame - start_frame)


@dataclass
class Problem:
    where: str
    message: str
    level: str = "error"
    fix: str = ""

    def to_dict(self) -> dict[str, str]:
        return pick(where=self.where, level=self.level, message=self.message, fix=self.fix or None)


def load(plan: dict[str, Any] | None, plan_file: str) -> dict[str, Any]:
    if plan:
        return plan
    need(plan_file, "BAD_ARGUMENTS", "Give plan or plan_file.")
    path = Path(plan_file).expanduser()
    need(path.is_file(), "NOT_FOUND", f"There is no file {path}.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ResolveError("BAD_ARGUMENTS", f"The plan file is not valid JSON: {exc}.") from exc
    return need(data if isinstance(data, dict) else None, "BAD_ARGUMENTS", "The plan file must hold one JSON object.")


def record_length(clip: dict[str, Any], source_fps: float | None, target_fps: float) -> int:
    """How many timeline frames a clip takes."""
    frames = clip["src_out"] - clip["src_in"]
    rate = target_fps / source_fps if source_fps else 1.0
    return max(1, round(frames * rate / float(clip.get("speed", 1.0))))


def lengths(plan: dict[str, Any], fps_of: dict[str, float] | None = None) -> dict[str, int]:
    known = {s["id"]: s.get("fps") for s in plan["sources"]}
    known.update(fps_of or {})
    return {c["id"]: record_length(c, known.get(c["source"]), float(plan["target"]["fps"])) for c in plan["clips"]}


def total_length(plan: dict[str, Any]) -> int:
    ends = [c["record"] + n for c, n in zip(plan["clips"], lengths(plan).values())]
    return max([*ends, *(t["start"] + t["duration"] for t in plan.get("titles", []))], default=0)


def validate(plan: dict[str, Any]) -> list[Problem]:
    """Everything that can be checked without Resolve."""
    out = [
        Problem("/".join(str(x) for x in e.absolute_path) or "plan", e.message)
        for e in sorted(jsonschema.Draft202012Validator(schema()).iter_errors(plan), key=lambda e: [str(x) for x in e.absolute_path])
    ]
    if out:
        return out[:40]
    sources = {s["id"]: s for s in plan["sources"]}
    for name, rows in (("sources", plan["sources"]), ("clips", plan["clips"])):
        ids = [r["id"] for r in rows]
        out += [Problem(name, f"The id '{i}' is used twice.") for i in sorted({i for i in ids if ids.count(i) > 1})]
    commercial = bool(plan["meta"].get("commercial"))
    for s in plan["sources"]:
        where = f"sources/{s['id']}"
        if "path" in s and not Path(s["path"]).expanduser().is_file():
            out.append(Problem(where, f"There is no file {s['path']}."))
        kind = s["license"]["type"]
        if kind in NC and commercial:
            out.append(Problem(where, "This licence does not allow commercial use.", fix="Use other material."))
        if kind in NEEDS_CREDIT and not s["license"].get("attribution"):
            out.append(Problem(where, "This licence needs an attribution text."))
        if kind not in ("own", "client") and not s["license"].get("source_url"):
            out.append(Problem(where, "Where this comes from (source_url) is missing.", "warning"))
    declared = {(t["type"], t["index"]) for t in plan.get("tracks", [])}
    length = lengths(plan)
    lanes: dict[tuple[str, int], list[tuple[int, int, str]]] = {}
    for c in plan["clips"]:
        where = f"clips/{c['id']}"
        s = sources.get(c["source"])
        if s is None:
            out.append(Problem(where, f"There is no source '{c['source']}'."))
            continue
        if c["src_out"] <= c["src_in"]:
            out.append(Problem(where, "src_out must be greater than src_in."))
            continue
        if s.get("duration_frames") and c["src_out"] > s["duration_frames"]:
            out.append(Problem(where, f"src_out {c['src_out']} is after the end of the source ({s['duration_frames']} frames)."))
        lane = (c["track"]["type"], c["track"]["index"])
        if declared and lane not in declared and lane[1] > 1:
            out.append(Problem(where, f"Track {lane[0]} {lane[1]} is not in the tracks list.", "warning"))
        lanes.setdefault(lane, []).append((c["record"], c["record"] + length[c["id"]], c["id"]))
        for edge, spare in (("transition_in", c["src_in"]), ("transition_out", (s.get("duration_frames") or 10**9) - c["src_out"])):
            if edge in c and spare < c[edge].get("duration", 24) / 2:
                out.append(
                    Problem(
                        where, f"{edge} needs spare media, but only {spare} frames are left.", "warning", "Shorten the transition or trim the clip."
                    )
                )
        if not c.get("reason"):
            out.append(Problem(where, "No reason is given for this clip.", "warning"))
        if c.get("reframe_keyframes"):
            out.append(Problem(where, "Reframing is done with a Transform tool inside the clip's Fusion composition.", "note"))
    for lane, spans in lanes.items():  # Resolve keeps the earlier clip and drops the later one without a word
        spans.sort()
        for (_, end, a), (start, _, b) in zip(spans, spans[1:]):
            if start < end:
                out.append(
                    Problem(
                        f"clips/{b}",
                        f"'{b}' overlaps '{a}' on {lane[0]} {lane[1]}; Resolve would drop it.",
                        fix="Move one of them, or use another track.",
                    )
                )
    total = max((e for spans in lanes.values() for _, e, _ in spans), default=0)
    for m in plan.get("markers", []):
        if m["frame"] >= max(total, 1):
            out.append(Problem("markers", f"The marker at {m['frame']} is after the end ({total}).", "warning"))
    cap = plan.get("captions", {})
    if cap.get("srt_path") and not Path(cap["srt_path"]).expanduser().is_file():
        out.append(Problem("captions", f"There is no file {cap['srt_path']}."))
    return out


ROUTES = {
    "timeline": ("native", ""),
    "track": ("native", ""),
    "import": ("native", ""),
    "clip": ("native", ""),
    "speed": ("native", "Constant speed only; speed ramps must be made by hand."),
    "fades": ("native", ""),
    "transform": ("native", "Keyframes set in the Inspector would win over these values."),
    "transition": ("native", "Needs spare media on both clips."),
    "effect": ("native", "The settings of ResolveFX and OFX effects cannot be changed by scripts."),
    "reframe": ("fusion", "A Transform tool between MediaIn and MediaOut."),
    "title": ("fusion", "Resolve chooses the track; the clip is moved afterwards. The length may have to be trimmed by hand."),
    "captions_native": ("native", "Needs Studio; runs as a job; the text cannot be edited by scripts."),
    "captions_srt": ("manual", "Placing a subtitle file by script crashes Resolve 21.x: drag it onto a subtitle track."),
    "captions_text": ("fusion", "One Text+ title per caption."),
    "captions_overlay": ("external", "Rendered as a transparent video and placed on a track above."),
    "voice_isolation": ("native", ""),
    "fairlight_preset": ("native", "The preset must have been saved in Resolve."),
    "loudness": ("native", "The level of each clip is set; check the whole mix with review."),
    "ducking": ("external", "Made with ffmpeg as a premixed file."),
    "lut": ("native", "The LUT must be in Resolve's LUT folder."),
    "cdl": ("native", ""),
    "drx": ("native", "Replaces the whole grade of the new clips."),
    "marker": ("native", ""),
    "deliverable": ("native", "Only after a person approved the review."),
}


def operations(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Every step in order, with the way it is done and what is known to be limited."""
    ops: list[dict[str, Any]] = []

    def add(kind: str, what: str, target: str = "") -> None:
        route, limit = ROUTES[kind]
        ops.append(pick(op=kind, what=what, target=target or None, route=route, limitation=limit or None))

    t = plan["target"]
    add("timeline", f"new timeline '{t['timeline_name']} AI v…' {t['width']}x{t['height']} at {t['fps']} fps")
    for tr in plan.get("tracks", []):
        add("track", f"{tr['type']} {tr['index']}" + (f" '{tr['name']}'" if tr.get("name") else ""))
    for s in plan["sources"]:
        if "path" in s:
            add("import", s["path"], s["id"])
    for c in plan["clips"]:
        add("clip", f"{c['source']} frames {c['src_in']}-{c['src_out']} at {c['record']} on {c['track']['type']} {c['track']['index']}", c["id"])
        if c.get("speed", 1.0) != 1.0:
            add("speed", f"{c['speed']}x", c["id"])
        if c.get("fades"):
            add("fades", json.dumps(c["fades"]), c["id"])
        if c.get("transform"):
            add("transform", json.dumps(c["transform"]), c["id"])
        if c.get("reframe_keyframes"):
            add("reframe", f"{len(c['reframe_keyframes'])} keyframes", c["id"])
        for e in c.get("effects", []):
            add("effect", f"{e['category']} {e['id']}", c["id"])
        for edge in ("transition_in", "transition_out"):
            if edge in c:
                add("transition", f"{c[edge]['type']} ({edge[11:]})", c["id"])
    for n, x in enumerate(plan.get("titles", [])):
        add("title", f"'{x['text'][:40]}' with {x['template']} at {x['start']}", x.get("id", f"title{n + 1}"))
    cap = plan.get("captions", {}).get("mode", "none")
    if cap != "none":
        add({"native_auto": "captions_native", "text_plus": "captions_text", "overlay": "captions_overlay"}[cap], "captions")
    if plan.get("captions", {}).get("srt_path") and cap != "overlay":
        add("captions_srt", plan["captions"]["srt_path"])
    au = plan.get("audio", {})
    for key, kind in (
        ("voice_isolation", "voice_isolation"),
        ("target_lufs", "loudness"),
        ("ducking", "ducking"),
        ("fairlight_preset", "fairlight_preset"),
    ):
        if au.get(key):
            add(kind, f"{key} {au[key]}")
    for g in plan.get("color", []):
        for key, kind in (("lut", "lut"), ("cdl", "cdl"), ("drx_template", "drx")):
            if g.get(key):
                add(kind, f"{g['scope']}: {g[key]}")
    if plan.get("markers"):
        add("marker", f"{len(plan['markers'])} markers")
    for d in plan.get("deliverables", []):
        add("deliverable", d["name"])
    return ops


@dataclass
class Built:
    timeline: Any
    steps: list[dict[str, Any]] = field(default_factory=list)
    placed: dict[str, list[Any]] = field(default_factory=dict)  # plan id -> the timeline items made for it (the edit file keeps them)

    def note(self, what: str, target: str, status: str, detail: Any = None) -> None:
        self.steps.append(pick(step=what, target=target or None, status=status, detail=detail))


def free_name(c: Ctx, base: str) -> str:
    have = {t.GetName() for t in timelines(c.project)}
    n = 1
    while f"{base} AI v{n}" in have:
        n += 1
    return f"{base} AI v{n}"


def clips_by_path(c: Ctx) -> dict[str, Any]:
    out = {}
    for f in c.all_folders():
        for x in f.GetClipList() or []:
            path = x.GetClipProperty("File Path")
            if path:
                out[str(path).replace("\\", "/").lower()] = x
    return out


def import_sources(c: Ctx, plan: dict[str, Any], b: Built) -> dict[str, Any]:
    """Media pool clips for every source; files already in the pool are used again."""
    have = clips_by_path(c)
    out: dict[str, Any] = {}
    for s in plan["sources"]:
        if "media_pool_uid" in s:
            out[s["id"]] = c.clip(s["media_pool_uid"])
            continue
        path = str(Path(s["path"]).expanduser())
        clip = have.get(path.replace("\\", "/").lower())
        if clip is None:
            got = c.api(c.storage, "MediaStorage.AddItemListToMediaPool", [{"media": path}]) or []
            need(got, "CALL_FAILED", f"Resolve did not import {path}.", "Check that Resolve can play this file.")
            clip = got[0]
            b.note("import", s["id"], "verified")
        out[s["id"]] = clip
    return out


def build(c: Ctx, plan: dict[str, Any]) -> Built:
    """Make the plan as a NEW timeline. Nothing existing is changed."""
    t = plan["target"]
    sources_problem = [p for p in validate(plan) if p.level == "error"]
    need(not sources_problem, "BAD_ARGUMENTS", "The plan has errors.", "Run edit_plan action=validate and correct them.")
    c.require_project()
    tl = need(c.api(c.pool, "MediaPool.CreateEmptyTimeline", free_name(c, t["timeline_name"])), "CALL_FAILED", "Resolve did not make the timeline.")
    c.open_timeline(tl)
    c.use_timeline(tl)
    b = Built(tl)
    fps = float(t["fps"])
    settings = {
        "useCustomSettings": "1",
        "timelineResolutionWidth": str(t["width"]),
        "timelineResolutionHeight": str(t["height"]),
        "timelineFrameRate": str(int(fps)) if fps.is_integer() else str(fps),
    }
    for key, res in settings_write(c, tl, "Timeline", settings, first="useCustomSettings").items():
        b.note("setting", key, res["status"])
    if t.get("start_timecode"):
        b.note("start timecode", "", c.put(tl, "Timeline.SetStartTimecode", t["start_timecode"])["status"])
    place(c, b, plan, tl)
    return b


def place(c: Ctx, b: Built, plan: dict[str, Any], tl: Any) -> None:
    """Put the plan's tracks, clips, titles, grade, audio and markers on a timeline (a new one, or an edit file's own timeline)."""
    want: dict[str, int] = {}
    for lane in (
        [(x["type"], x["index"]) for x in plan.get("tracks", [])]
        + [(x["track"]["type"], x["track"]["index"]) for x in plan["clips"]]
        + [("video", x.get("track", 1)) for x in plan.get("titles", [])]
    ):
        want[lane[0]] = max(want.get(lane[0], 0), lane[1])
    for kind, n in want.items():
        while int(c.api(tl, "Timeline.GetTrackCount", kind) or 0) < n:
            before = int(c.api(tl, "Timeline.GetTrackCount", kind) or 0)
            c.api(tl, "Timeline.AddTrack", kind, "stereo" if kind == "audio" else None)
            need(int(c.api(tl, "Timeline.GetTrackCount", kind) or 0) > before, "CALL_FAILED", f"Resolve did not add a {kind} track.")
    for x in plan.get("tracks", []):
        if x.get("name"):
            c.api(tl, "Timeline.SetTrackName", x["type"], x["index"], x["name"], allow_false=True)
    pool = import_sources(c, plan, b)
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    placed: dict[str, Any] = {}
    for clip in sorted(plan["clips"], key=lambda x: (x["track"]["type"] != "video", x["track"]["index"], x["record"])):
        info = {
            "mediaPoolItem": pool[clip["source"]],
            "startFrame": clip["src_in"],
            "endFrame": end_frame(clip["src_out"]),
            "trackIndex": clip["track"]["index"],
            "recordFrame": absolute(start, clip["record"]),
        }
        media = clip.get("media") or ("audio" if clip["track"]["type"] == "audio" else "both")
        if media != "both":
            info["mediaType"] = {"video": 1, "audio": 2}[media]
        got = [g for g in c.api(c.pool, "MediaPool.AppendToTimeline", [info]) or [] if g is not None]
        there = {uid(i): i for tt, n, i in track_items(tl) if tt == clip["track"]["type"] and n == clip["track"]["index"]}
        item = next((g for g in got if uid(g) in there), None)
        if item is None:
            b.note("clip", clip["id"], "silent_failure", "Resolve reported no error but the clip is not on the timeline.")
            continue
        placed[clip["id"]] = item
        b.placed[clip["id"]] = [g for g in got if g is not None]  # the video part and its linked audio part
        shape(c, b, clip, item)
    reasons(c, b, plan, tl)
    titles(c, b, plan, tl, start)
    color(c, b, plan, placed, tl)
    audio(c, b, plan, placed)
    for m in plan.get("markers", []):
        ok = c.api(
            tl,
            "Timeline.AddMarker",
            m["frame"],
            m.get("color", "Blue"),
            m.get("name", ""),
            m.get("note", ""),
            1,
            m.get("custom_data") or None,
            allow_false=True,
        )
        b.note("marker", str(m["frame"]), "verified" if ok else "mismatch", None if ok else "there is a marker at this frame already")
    cap = plan.get("captions", {})
    if cap.get("mode") == "native_auto":
        c.api(tl, "Timeline.CreateSubtitlesFromAudio")
        b.note("captions", "", "unverifiable", "Started in Resolve: ask async_jobs job=subtitles, then count them with get_timeline.")
    elif cap.get("mode") in ("text_plus", "overlay"):
        b.note(
            "captions", "", "unverifiable", "Not made here: plan_parts action=captions gives the titles for the plan; overlays are added as clips."
        )


def shape(c: Ctx, b: Built, clip: dict[str, Any], item: Any) -> None:
    """Everything that belongs to one placed clip. A failure is noted and the build goes on."""

    def step(what: str, fn: Any) -> None:
        try:
            b.note(what, clip["id"], fn())
        except ResolveError as exc:
            b.note(what, clip["id"], "mismatch", exc.message)

    if clip.get("speed", 1.0) != 1.0:
        step("speed", lambda: c.put(item, "TimelineItem.SetSpeed", {"Percentage": clip["speed"] * 100})["status"])
    if clip.get("fades"):
        step("fades", lambda: c.put(item, "TimelineItem.SetFades", pick(FadeIn=clip["fades"].get("in"), FadeOut=clip["fades"].get("out")))["status"])
    if clip.get("transform"):
        step("transform", lambda: c.put(item, "TimelineItem.SetProperties", c.consts(clip["transform"]))["status"])
    for e in clip.get("effects", []):
        step("effect", lambda e=e: "verified" if c.api(item, "TimelineItem.AddEffect", e["category"], e["id"]) else "silent_failure")
    from .toolsets.common import add_transition

    for edge, side in (("transition_in", "start"), ("transition_out", "end")):
        if edge in clip:
            tr = clip[edge]
            step(
                "transition",
                lambda tr=tr, side=side: (
                    "verified"
                    if add_transition(
                        c,
                        item,
                        "TimelineItem",
                        tr.get("category", "simple"),
                        type=tr["type"],
                        position=side,
                        alignment=tr.get("alignment", "center"),
                        duration=tr.get("duration"),
                    )
                    else "silent_failure"
                ),
            )
    if clip.get("reframe_keyframes"):
        from .toolsets.templates import zoom_comp

        step("reframe", lambda: zoom_comp(c, item, clip["reframe_keyframes"])["status"])


def reasons(c: Ctx, b: Built, plan: dict[str, Any], tl: Any) -> None:
    """Why each clip is there, as hidden data of a marker at its start."""
    taken = {m["frame"] for m in plan.get("markers", [])}
    for clip in plan["clips"]:
        if not clip.get("reason"):
            continue
        frame = clip["record"]
        while frame in taken:
            frame += 1
        taken.add(frame)
        data = json.dumps(pick(plan_clip=clip["id"], reason=clip["reason"], evidence=clip.get("evidence")), ensure_ascii=False)
        ok = c.api(tl, "Timeline.AddMarker", frame, "Sky", clip["id"], clip["reason"][:200], 1, data, allow_false=True)
        if not ok:
            b.note("reason", clip["id"], "mismatch", "The marker was not added.")


def titles(c: Ctx, b: Built, plan: dict[str, Any], tl: Any, start: int) -> None:
    for n, x in enumerate(plan.get("titles", [])):
        label = x.get("id", f"title{n + 1}")
        try:
            name = fusion_build.title_name(x["template"]) if x["template"] in fusion_build.TEMPLATES else x["template"]
            prior_end = int(c.api(tl, "Timeline.GetEndFrame"))
            item = insert_safely(c, tl, lambda name=name: c.api(tl, "Timeline.InsertFusionTitleIntoTimeline", name))
            if item is None:
                b.note("title", label, "mismatch", f"Resolve has no title named '{x['template']}'.")
                continue
            own = next((k for k in fusion_build.TEMPLATES if x["template"] in (k, fusion_build.title_name(k))), None)
            if own:
                from .toolsets.templates import fill

                main = next((tool for tool, source in fusion_build.TEMPLATES[own]().published if source == "StyledText"), None)
                text = {
                    k: v
                    for part in fill(c, item, {main: x["text"]} if main else {}, x.get("params", {})).values()
                    for k, v in (part.items() if "status" not in part else [("all", part)])
                }
            else:
                text = set_title_text(c, item, x["text"], x.get("params", {}))
            b.note("title text", label, "verified" if all(r["status"] == "verified" for r in text.values()) else "mismatch", text)
            length = int(c.api(item, "TimelineItem.GetDuration"))
            if length != x["duration"]:
                if c.supported(item, "TimelineItem", "SetEnd"):
                    # SetEnd can overwrite neighbors. Resize only the newly inserted tail title, with link updates off.
                    first = int(c.api(item, "TimelineItem.GetStart"))
                    need(first >= prior_end, "CALL_FAILED", "The new title is not at the end; it was not resized.")
                    c.api(item, "TimelineItem.SetEnd", absolute(first, x["duration"]), False, False, approved=True, allow_false=True)
                else:
                    spare = float(c.api(item, "TimelineItem.GetRightOffset") or 0)
                    c.api(item, "TimelineItem.SetRightOffset", spare + length - x["duration"], allow_false=True)
                now = int(c.api(item, "TimelineItem.GetDuration"))
                b.note("title length", label, "verified" if now == x["duration"] else "mismatch", {"wanted": x["duration"], "now": now})
            want = {"startFrame": absolute(start, x["start"]), "trackIndex": x.get("track", 1)}
            b.note("title position", label, c.put(item, "TimelineItem.SetPosition", want, getter_args=())["status"])
            b.placed[label] = [item]
        except ResolveError as exc:
            b.note("title", label, "mismatch", exc.message)


def color(c: Ctx, b: Built, plan: dict[str, Any], placed: dict[str, Any], tl: Any) -> None:
    for g in plan.get("color", []):
        if g["scope"] == "timeline" and g.get("cdl"):
            timeline_cdl(c, b, g["cdl"], placed)
        if g["scope"] == "timeline":
            graphs = [("timeline", c.api(tl, "Timeline.GetNodeGraph"), None)]
        else:
            graphs = [(i, c.api(placed[i], "TimelineItem.GetNodeGraph"), placed[i]) for i in g.get("clips") or list(placed) if i in placed]
        for label, graph, item in graphs:
            try:
                if g.get("drx_template"):
                    path = Path(g["drx_template"]).expanduser()
                    need(path.is_file(), "NOT_FOUND", f"There is no file {path}.")
                    ok = c.api(graph, "Graph.ApplyGradeFromDRX", str(path), 0, approved=True)  # only clips this build just made
                    b.note("grade file", label, "verified" if ok else "silent_failure")
                    graph = c.api(item, "TimelineItem.GetNodeGraph") if item is not None else c.api(tl, "Timeline.GetNodeGraph")
                if g.get("lut"):
                    b.note("lut", label, c.put(graph, "Graph.SetLUT", 1, g["lut"])["status"])
                if g.get("cdl") and item is not None:
                    from .toolsets.color import set_cdl

                    b.note("cdl", label, set_cdl(c, item, "TimelineItem", 1, g["cdl"])["status"])
            except ResolveError as exc:
                b.note("color", label, "mismatch", exc.message)


def timeline_cdl(c: Ctx, b: Built, cdl: dict[str, Any], placed: dict[str, Any]) -> None:
    """Resolve's timeline grade takes no CDL (only TimelineItem.SetCDL exists): the same numbers go on every video clip this build
    placed, each read back. Before this, a timeline CDL was skipped without a word (live, 2026-12-16: saturation 1.15 never
    reached the picture and nothing said so)."""
    from .toolsets.color import set_cdl

    video = [(i, it) for i, it in placed.items() if str((c.api(it, "TimelineItem.GetTrackTypeAndIndex") or ["video"])[0]) == "video"]
    if not video:
        b.note("cdl", "timeline", "unverifiable", "No video clips were placed, so the timeline CDL went nowhere.")
    for label, item in video:
        try:
            b.note("cdl", f"{label} (timeline CDL, per clip)", set_cdl(c, item, "TimelineItem", 1, cdl)["status"])
        except ResolveError as exc:
            b.note("cdl", f"{label} (timeline CDL, per clip)", "mismatch", exc.message)


def audio(c: Ctx, b: Built, plan: dict[str, Any], placed: dict[str, Any]) -> None:
    au = plan.get("audio", {})
    tl = b.timeline
    try:
        if au.get("voice_isolation"):
            for i in range(1, int(c.api(tl, "Timeline.GetTrackCount", "audio") or 0) + 1):
                b.note(
                    "voice isolation",
                    f"audio {i}",
                    c.put(tl, "Timeline.SetVoiceIsolationState", i, {"isEnabled": True, "amount": au["voice_isolation"]})["status"],
                )
        if au.get("target_lufs") is not None:
            items = [i for tt, _, i in track_items(tl) if tt == "audio"]
            if items:
                c.api(
                    tl,
                    "Timeline.NormalizeAudioLevel",
                    items,
                    pick(targetLoudness=float(au["target_lufs"]), targetLevel=au.get("true_peak")),
                    allow_false=True,
                )
                b.note("loudness", "", "unverifiable", "Measure the result with review action=checks.")
        if au.get("fairlight_preset"):
            ok = c.api(c.project, "Project.ApplyFairlightPresetToCurrentTimeline", au["fairlight_preset"], approved=True, allow_false=True)
            b.note("fairlight preset", au["fairlight_preset"], "verified" if ok else "mismatch")
    except ResolveError as exc:
        b.note("audio", "", "mismatch", exc.message)
    if au.get("ducking"):
        b.note("ducking", "", "unverifiable", "Not made here: use audio_premix and add the file to the plan as an audio clip.")


timecode = timecode_of


def compare(c: Ctx, plan: dict[str, Any], tl: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Differences between plan and timeline, and the counts."""
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    real = [(tt, n, relative(start, i.GetStart()), relative(start, i.GetEnd()), i.GetName()) for tt, n, i in track_items(tl)]
    length = lengths(plan)
    out: list[dict[str, Any]] = []
    used: set[int] = set()
    rate = {s["id"]: s.get("fps") for s in plan["sources"]}
    for clip in plan["clips"]:
        same = rate.get(clip["source"]) == plan["target"]["fps"] and clip.get("speed", 1.0) == 1.0
        slack = 0 if same else 1  # rounding between frame rates
        lane = (clip["track"]["type"], clip["track"]["index"])
        hit = next((k for k, r in enumerate(real) if k not in used and (r[0], r[1]) == lane and abs(r[2] - clip["record"]) <= slack), None)
        if hit is None:
            out.append({"clip": clip["id"], "problem": "not on the timeline at this place", "wanted": clip["record"]})
            continue
        used.add(hit)
        wanted, got = length[clip["id"]], real[hit][3] - real[hit][2]
        if abs(wanted - got) > slack:
            out.append({"clip": clip["id"], "problem": "other length", "wanted": wanted, "got": got})
    marks = {int(float(k)) for k in c.api(tl, "Timeline.GetMarkers") or {}}
    out += [{"marker": m["frame"], "problem": "missing"} for m in plan.get("markers", []) if m["frame"] not in marks]
    return out, {
        "clips_in_plan": len(plan["clips"]),
        "clips_found": len(used),
        "titles_in_plan": len(plan.get("titles", [])),
        "items_on_timeline": len(real),
    }


def explain(plan: dict[str, Any]) -> str:
    """The plan in words, for a person."""
    fps = float(plan["target"]["fps"])
    length = lengths(plan)
    lines = [
        f"# {plan['target']['timeline_name']}",
        "",
        plan["meta"]["goal"],
        "",
        f"{len(plan['clips'])} clips, {len(plan.get('titles', []))} titles, {total_length(plan) / fps:.1f} seconds, {plan['target']['width']}x{plan['target']['height']}.",
        "",
        "| At | Clip | Seconds | Track | Why |",
        "|---|---|---|---|---|",
    ]
    for c in sorted(plan["clips"], key=lambda x: (x["record"], x["track"]["index"])):
        lines.append(
            f"| {c['record'] / fps:.1f} s | {c['id']} ({c['source']}) | {length[c['id']] / fps:.1f} | {c['track']['type']} {c['track']['index']} | {c.get('reason', '')} |"
        )
    by_hand = sorted({f"{o['what']}: {o['limitation']}" for o in operations(plan) if o["route"] in ("manual", "external")})
    if by_hand:
        lines += ["", "Not made by the plan itself:", *[f"- {x}" for x in by_hand]]
    return "\n".join(lines)
