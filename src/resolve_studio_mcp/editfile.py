"""The edit file (v0.5.0 Phase 3): the whole edit as one readable YAML or JSON file.

The AI writes the file; the server checks it (validate), compares it with the live timeline (plan), makes it in Resolve (apply) and
reads a live timeline back into the same format (export). Each item has a stable id. After an apply, the server keeps which timeline
items belong to which id and a fingerprint of each item, so the next apply changes only the items whose lines changed.

Where the ids live: TimelineItem has no third-party metadata in Resolve's scripting API (only MediaPoolItem has it; R1: the .pyi),
so they are kept in a small file per timeline in the server's data folder, keyed by the items' unique ids (GetUniqueId).

Times: a number is frames; '12f' frames; '2s' or '81.5s' seconds; 'HH:MM:SS:FF' (or ';FF') a timecode, counted from the start of
the source (src) or of the timeline (at); 'c2', 'c2.end' or 'c2.start-4f' a place relative to another item. The file is compiled to
an edit plan (editplan.py), so the same tested builder makes it.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from . import cards, editplan
from .editplan import Problem

LICENCE = {  # the edit file's words -> the edit plan's licence types
    "own": "own", "client": "client", "cc0": "cc0", "cc_by": "cc-by", "cc-by": "cc-by", "cc_by_sa": "cc-by-sa", "cc-by-sa": "cc-by-sa",
    "cc_by_nc": "cc-by-nc", "cc-by-nc": "cc-by-nc", "pexels": "pexels", "pixabay": "pixabay", "royalty_free": "royalty-free",
    "royalty-free": "royalty-free", "unlicensed_private": "other", "other": "other",
}  # fmt: skip
PRIVATE_ONLY = {"unlicensed_private"}  # R27: private renders only, and a version without it
TRANSITIONS = {"dissolve": "Cross Dissolve", "cross_dissolve": "Cross Dissolve", "dip": "Dip To Color Dissolve", "whip": "Cross Dissolve",
               "wipe": "Edge Wipe", "push": "Push", "slide": "Slide", "smooth_cut": "Smooth Cut"}  # fmt: skip
SECONDS = {"clip": 0.6, "title": 2.5, "marker": 0.1, "grade": 1.5, "audio": 2.0, "timeline": 3.0, "remove": 0.3}
SYNC_LIMIT_S = 40.0  # R24/R35: above this an apply is split (scope=ids) or run as a job


@lru_cache(maxsize=1)
def schema() -> dict[str, Any]:
    return dict(json.loads(resources.files("resolve_studio_mcp.schemas").joinpath("edit_spec.v1.json").read_text(encoding="utf-8")))


def parse(text: str) -> dict[str, Any]:
    """YAML or JSON (JSON is YAML). Only plain data: safe_load never builds objects."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        raise ValueError(f"The edit file is not valid YAML or JSON{where}: {getattr(exc, 'problem', exc)}") from exc
    if not isinstance(data, dict):
        raise ValueError("The edit file must be a mapping (version, timeline, media, clips ...).")
    return data


# ------------------------------------------------------------------------------------ times
TC = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2})[:;](\d{2})$")
REF = re.compile(r"^([A-Za-z_][\w-]*?)(?:\.(start|end))?(?:([+-])(.+))?$")


def frames(value: Any, fps: float, anchors: dict[str, tuple[int, int]] | None = None) -> int:
    """One time as frames (see the module text)."""
    if isinstance(value, bool):
        raise ValueError(f"'{value}' is not a time.")
    if isinstance(value, int | float):
        return int(round(value))
    v = str(value).strip()
    if re.fullmatch(r"\d+", v):
        return int(v)
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)f", v):
        return int(round(float(m[1])))
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)s", v):
        return int(round(float(m[1]) * fps))
    if m := TC.match(v):
        base = round(fps)
        h, mi, s, f = (int(x) for x in m.groups())
        return ((h * 60 + mi) * 60 + s) * base + f
    if anchors is not None and (m := REF.match(v)) and m[1] in anchors:
        start, end = anchors[m[1]]
        at = end if m[2] == "end" else start
        if m[3]:
            off = frames(m[4], fps, anchors)
            at = at + off if m[3] == "+" else at - off
        return at
    raise ValueError(f"'{v}' is not a time: use frames (12 or '12f'), seconds ('2s'), a timecode ('00:00:12:10') or an item ('c2.end').")


def span(value: Any, fps: float) -> tuple[int, int]:
    if isinstance(value, list | tuple) and len(value) == 2:
        return frames(value[0], fps), frames(value[1], fps)
    parts = str(value).split("-")
    if len(parts) != 2:
        raise ValueError(f"'{value}' is not a range: write 'from-to', e.g. '00:00:12:10-00:00:14:20' or '81.5s-121.5s'.")
    return frames(parts[0], fps), frames(parts[1], fps)


def fingerprint(item: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(item, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------------------------ compile to an edit plan
@dataclass
class Compiled:
    plan: dict[str, Any]
    items: dict[str, dict[str, Any]] = field(default_factory=dict)  # id -> {kind, fp, record, length, plan part}
    problems: list[Problem] = field(default_factory=list)
    follow_up: list[dict[str, Any]] = field(default_factory=list)  # blocks made by other tools: the calls to make after apply


def lane(track: Any, names: dict[str, tuple[str, int]], default: tuple[str, int]) -> tuple[str, int]:
    if track is None:
        return default
    if isinstance(track, int):
        return ("video", track)
    t = str(track)
    if t in names:
        return names[t]
    if m := re.fullmatch(r"([VvAa])(\d+)", t):
        return ("video" if m[1].lower() == "v" else "audio", int(m[2]))
    raise ValueError(f"There is no track '{t}': name it under tracks, or write V1, V2, A1 ...")


def compile_spec(spec: dict[str, Any], base: Path | None = None) -> Compiled:
    """The edit file as an edit plan, the items with their fingerprints, and every problem with the place in the file."""
    t = spec.get("timeline") or {}
    fps = float(t.get("fps") or 25)
    plan: dict[str, Any] = {
        "meta": {"plan_version": "1.0", "goal": str(spec.get("goal") or t.get("name") or "edit file"), "video_type": spec.get("video_type", "other")},
        "target": {
            k: v
            for k, v in {
                "timeline_name": t.get("name"),
                "fps": fps,
                "width": t.get("width"),
                "height": t.get("height"),
                "start_timecode": t.get("start_timecode"),
            }.items()
            if v is not None
        },  # fmt: skip
        "sources": [],
        "clips": [],
        "titles": [],
        "markers": [],
    }
    out = Compiled(plan)
    if spec.get("commercial"):
        plan["meta"]["commercial"] = True
    names: dict[str, tuple[str, int]] = {}
    tracks = spec.get("tracks") or {}
    plan["tracks"] = []
    for kind in ("video", "audio"):
        for n, name in enumerate(tracks.get(kind) or [], start=1):
            names[str(name)] = (kind, n)
            plan["tracks"].append({"type": kind, "index": n, "name": str(name)})
    media_fps: dict[str, float] = {}
    for mid, m in (spec.get("media") or {}).items():
        m = m or {}
        src: dict[str, Any] = {"id": str(mid)}
        if m.get("mpi"):
            src["media_pool_uid"] = str(m["mpi"])
        elif m.get("path"):
            p = Path(str(m["path"])).expanduser()
            src["path"] = str(p if p.is_absolute() or base is None else (base / p))
        if m.get("fps"):
            src["fps"] = float(m["fps"])
        media_fps[str(mid)] = float(m.get("fps") or fps)
        lic = str(m.get("licence") or m.get("license") or "own")
        src["license"] = {"type": LICENCE.get(lic, "other"), **{k: m[k] for k in ("attribution", "source_url") if m.get(k)}}
        plan["sources"].append(src)
    anchors: dict[str, tuple[int, int]] = {}
    seen: set[str] = set()

    def bad(where: str, msg: str, fix: str = "") -> None:
        out.problems.append(Problem(where, msg, fix=fix))

    for n, c in enumerate(spec.get("clips") or []):
        where = f"clips[{n}]" + (f" ({c.get('id')})" if isinstance(c, dict) and c.get("id") else "")
        try:
            cid = str(c["id"])
            if cid in seen:
                bad(where, f"The id '{cid}' is used twice.")
                continue
            seen.add(cid)
            mfps = media_fps.get(str(c.get("media")), fps)
            src_in, src_out = span(c["src"], mfps)
            ttype, tindex = lane(c.get("track"), names, ("video", 1))
            if "after" in c:
                if str(c["after"]) not in anchors:
                    bad(where, f"'after: {c['after']}' must name an earlier item without errors.", "Correct that item first, or give 'at'.")
                    continue
                record = anchors[str(c["after"])][1]
            else:
                record = frames(c.get("at", 0), fps, anchors)
            part: dict[str, Any] = {"id": cid, "source": str(c.get("media")), "src_in": src_in, "src_out": src_out, "record": record,
                                    "track": {"type": ttype, "index": tindex}}  # fmt: skip
            speed = c.get("speed")
            if isinstance(speed, dict):
                ramp = cards.find("edit.speed")
                bad(
                    where,
                    "A speed ramp cannot be made by script (Resolve has no API for retime curves).",
                    f"Use a constant speed here. {ramp['hand_off_text']}",
                )
            elif speed not in (None, 1, 1.0):
                part["speed"] = float(speed)
            if ttype == "audio":
                part["media"] = "audio"
            elif c.get("audio") is False:
                part["media"] = "video"
            for edge in ("transition_in", "transition_out"):
                if c.get(edge):
                    tr = c[edge]
                    part[edge] = {"type": TRANSITIONS.get(str(tr.get("kind", "dissolve")), str(tr.get("kind"))),
                                  "duration": frames(tr.get("frames", tr.get("duration", 12)), fps)}  # fmt: skip
            if c.get("fades"):
                part["fades"] = {k: frames(v, fps) for k, v in c["fades"].items() if k in ("in", "out")}
            if c.get("transform"):
                part["transform"] = dict(c["transform"])
            if c.get("zoom"):
                part["reframe_keyframes"] = [{"frame": frames(k[0], fps), "zoom": float(k[1])} for k in c["zoom"].get("keys", [])]
            if c.get("effects"):
                part["effects"] = list(c["effects"])
            if c.get("reason"):
                part["reason"] = str(c["reason"])
            length = editplan.record_length(part, media_fps.get(part["source"]), fps)
            anchors[cid] = (record, record + length)
            plan["clips"].append(part)
            out.items[cid] = {"kind": "clip", "part": part, "fp": fingerprint(part), "record": record, "length": length, "track": [ttype, tindex]}
        except KeyError as exc:
            bad(where, f"'{exc.args[0]}' is missing or unknown.", "Every clip needs id, media and src; 'after' must name an earlier item.")
        except ValueError as exc:
            bad(where, str(exc))
    for n, x in enumerate(spec.get("titles") or []):
        where = f"titles[{n}]" + (f" ({x.get('id')})" if isinstance(x, dict) and x.get("id") else "")
        try:
            tid = str(x["id"])
            if tid in seen:
                bad(where, f"The id '{tid}' is used twice.")
                continue
            seen.add(tid)
            start = frames(x.get("at", 0), fps, anchors)
            dur = frames(x.get("dur", "2s"), fps, anchors)
            ttype, tindex = lane(x.get("track"), names, ("video", 2))
            if ttype != "video":
                bad(where, "A title must be on a video track.")
                continue
            part = {"id": tid, "template": str(x.get("template") or x.get("preset") or "title_card"), "text": str(x["text"]), "start": start,
                    "duration": max(1, dur), "track": tindex, **({"params": dict(x["params"])} if x.get("params") else {})}  # fmt: skip
            plan["titles"].append(part)
            anchors[tid] = (start, start + part["duration"])
            out.items[tid] = {
                "kind": "title",
                "part": part,
                "fp": fingerprint(part),
                "record": start,
                "length": part["duration"],
                "track": ["video", tindex],
            }
        except KeyError as exc:
            bad(where, f"'{exc.args[0]}' is missing.", "A title needs id and text.")
        except ValueError as exc:
            bad(where, str(exc))
    for n, m in enumerate(spec.get("markers") or []):
        try:
            at = frames(m.get("at", 0), fps, anchors)
            part = {"frame": at, "color": str(m.get("color", "Blue")), "name": str(m.get("name", "")), "note": str(m.get("note", ""))}
            mid = str(m.get("id") or f"marker@{at}")
            plan["markers"].append(part)
            out.items[mid] = {"kind": "marker", "fp": fingerprint(part), "record": at, "length": 1, "track": ["timeline", 0]}
        except ValueError as exc:
            bad(f"markers[{n}]", str(exc))
    grade = spec.get("grade") or {}
    if grade:
        g: dict[str, Any] = {"scope": "clip" if grade.get("clips") else "timeline"}
        if grade.get("clips"):
            g["clips"] = [str(x) for x in grade["clips"]]
        for k, to in (("lut", "lut"), ("cdl", "cdl"), ("drx", "drx_template")):
            if grade.get(k):
                g[to] = grade[k]
        plan["color"] = [g]
        out.items["grade"] = {"kind": "grade", "fp": fingerprint(g), "record": 0, "length": 0, "track": ["timeline", 0]}
        for k in ("look", "match_to", "stabilize"):
            if grade.get(k):
                out.follow_up.append({"block": f"grade.{k}", "tool": "apply_grade" if k != "stabilize" else "clip_effects", "value": grade[k]})
    au = spec.get("audio") or {}
    if au:
        a2: dict[str, Any] = {}
        master = au.get("master") or {}
        if master.get("lufs") is not None or au.get("target_lufs") is not None:
            a2["target_lufs"] = float(master.get("lufs", au.get("target_lufs")))
        if master.get("true_peak") is not None:
            a2["true_peak"] = float(master["true_peak"])
        voice = au.get("voice") or {}
        if voice.get("isolate") is not None or au.get("voice_isolation") is not None:
            a2["voice_isolation"] = int(voice.get("isolate", au.get("voice_isolation")))
        if au.get("fairlight_preset"):
            a2["fairlight_preset"] = str(au["fairlight_preset"])
        music = au.get("music") or {}
        if music.get("duck_under"):
            out.follow_up.append({"block": "audio.music.duck_under", "tool": "audio_premix", "value": music})
        if au.get("sfx"):
            out.follow_up.append({"block": "audio.sfx", "tool": "edit_audio", "value": au["sfx"]})
        if a2:
            plan["audio"] = a2
            out.items["audio"] = {"kind": "audio", "fp": fingerprint(a2), "record": 0, "length": 0, "track": ["timeline", 0]}
    cap = spec.get("captions") or {}
    if cap:
        out.follow_up.append({"block": "captions", "tool": "plan_parts", "args": {"action": "captions"}, "value": cap,
                              "note": "Captions go through the caption gate (check_guards) before they count."})  # fmt: skip
    for k in ("callouts", "broll", "beats"):
        if spec.get(k):
            out.follow_up.append({"block": k, "tool": "place_title" if k == "callouts" else "edit_plan", "value": spec[k]})
    return out


# ------------------------------------------------------------------------------------ checks
def licence_rule(spec: dict[str, Any], compiled: Compiled) -> list[Problem]:
    """R27: media marked unlicensed_private forces private renders, and a deliver variant without it must exist."""
    media = spec.get("media") or {}
    private = {mid for mid, m in media.items() if str((m or {}).get("licence") or (m or {}).get("license") or "") in PRIVATE_ONLY}
    if not private:
        return []
    used = [c for c in compiled.plan["clips"] if c["source"] in private]
    music_block = ((spec.get("audio") or {}).get("music") or {}).get("media")
    if not used and music_block not in private:
        return []
    names = {v: k for k, v in {str(n): (kind, i) for kind in ("video", "audio")
                               for i, n in enumerate((spec.get("tracks") or {}).get(kind) or [], 1)}.items()}  # fmt: skip
    lanes = {names.get((c["track"]["type"], c["track"]["index"]), f"{c['track']['type'][0].upper()}{c['track']['index']}") for c in used}
    if music_block in private:
        lanes.add("music")
    deliver = spec.get("deliver") or []
    out: list[Problem] = []
    if not deliver:
        out.append(Problem("deliver", f"{', '.join(sorted(private))} is unlicensed_private: say how it is delivered.",
                           fix="Add deliver variants: one with private: true, and one with mute: [the track with it]."))  # fmt: skip
        return out
    for n, d in enumerate(deliver):
        muted = {str(x) for x in d.get("mute") or []}
        if lanes <= muted:  # the version without it: may be public
            continue
        if not d.get("private"):
            out.append(Problem(f"deliver[{n}]", "This render uses unlicensed_private media, so it must be private.", fix="Add private: true."))
    if not any(lanes <= {str(x) for x in d.get("mute") or []} for d in deliver):
        out.append(Problem("deliver", f"A version without the unlicensed_private media is missing (mute: {sorted(lanes)}).",
                           fix=f"Add a deliver variant with mute: {sorted(lanes)}."))  # fmt: skip
    return out


def validate(spec: dict[str, Any], base: Path | None = None) -> tuple[Compiled, list[Problem]]:
    probs = [
        Problem("/".join(str(x) for x in e.absolute_path) or "file", e.message)
        for e in sorted(jsonschema.Draft202012Validator(schema()).iter_errors(spec), key=lambda e: [str(x) for x in e.absolute_path])
    ][:40]
    if probs:
        return Compiled({}), probs
    comp = compile_spec(spec, base)
    probs = list(comp.problems)
    if not probs:
        probs += [p for p in editplan.validate(comp.plan) if not (p.where.startswith("clips/") and "No reason" in p.message)]
    probs += licence_rule(spec, comp)
    safe = (spec.get("timeline") or {}).get("safe")
    t = spec.get("timeline") or {}
    if safe in ("reels", "shorts", "tiktok") and t.get("width") and t.get("height") and t["width"] > t["height"]:
        probs.append(Problem("timeline", f"A {safe} timeline must be vertical (e.g. 1080x1920).", fix="Swap width and height."))
    return comp, probs


# ------------------------------------------------------------------------------------ plan against what was applied before
def diff(comp: Compiled, before: dict[str, Any] | None, scope: str = "changed", ids: list[str] | None = None) -> list[dict[str, Any]]:
    """The operations: add, change (remove + add), remove, keep. before: the sidecar of the timeline (None: a new timeline)."""
    old = (before or {}).get("items", {})
    ops: list[dict[str, Any]] = []
    for iid, it in comp.items.items():
        if scope == "all" or iid not in old:
            op = "add"
        elif old[iid]["fp"] != it["fp"]:
            op = "change"
        else:
            op = "keep"
        if ids and iid not in ids and op != "keep":
            op = "skip"
        ops.append({"op": op, "id": iid, "kind": it["kind"]})
    for iid, it in old.items():
        if iid not in comp.items and scope != "all" and (not ids or iid in ids):
            ops.append({"op": "remove", "id": iid, "kind": it["kind"]})
    for o in ops:
        route, limit = editplan.ROUTES.get(o["kind"] if o["kind"] != "grade" else "lut", ("native", ""))
        o.update({
            "route": route if o["kind"] != "title" else "fusion",
            "background": True,  # script calls only: no keys, no clicks, no window in front
            "risk": "medium" if o["op"] in ("remove", "change") else "low",
            "seconds": 0 if o["op"] in ("keep", "skip") else round(SECONDS.get(o["kind"], 1.0) + (SECONDS["remove"] if o["op"] == "change" else 0), 1),
            "needs_approval": False,  # only the edit file's own timeline ('<name> AI vN') is changed
            **({"limit": limit} if limit and o["op"] in ("add", "change") else {}),
        })  # fmt: skip
    return ops


def sub_plan(comp: Compiled, wanted: set[str]) -> dict[str, Any]:
    """The part of the plan with only these ids (and the sources and tracks they need)."""
    p = comp.plan
    clips = [c for c in p["clips"] if c["id"] in wanted]
    used = {c["source"] for c in clips}
    out = {**p, "sources": [s for s in p["sources"] if s["id"] in used] or p["sources"][:0], "clips": clips,
           "titles": [t for t in p.get("titles", []) if t["id"] in wanted],
           "markers": [m for m in p.get("markers", []) if f"marker@{m['frame']}" in wanted]}  # fmt: skip
    if "grade" not in wanted:
        out.pop("color", None)
    if "audio" not in wanted:
        out.pop("audio", None)
    out.pop("captions", None)
    return out


def sidecar_path(data_dir: Path, timeline_uid: str) -> Path:
    safe = re.sub(r"[^\w.-]", "_", timeline_uid)[:80] or "unknown"
    return data_dir / "editfiles" / f"{safe}.json"


def read_sidecar(data_dir: Path, timeline_uid: str) -> dict[str, Any] | None:
    f = sidecar_path(data_dir, timeline_uid)
    return dict(json.loads(f.read_text(encoding="utf-8"))) if f.is_file() else None


def write_sidecar(data_dir: Path, timeline_uid: str, data: dict[str, Any]) -> None:
    f = sidecar_path(data_dir, timeline_uid)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def dump(spec: dict[str, Any], fmt: str = "yaml") -> str:
    if fmt == "json":
        return json.dumps(spec, ensure_ascii=False, indent=1)
    return str(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=140))
