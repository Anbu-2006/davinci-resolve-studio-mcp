"""checks: the v0.5.0 guards on a live timeline: size, frame rate, rotation, black bars, uncut length and captions."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import guards
from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from .common import TimelineRef
from .edit import subtitle_lines
from .ingest import probe


def timeline_facts(c: Ctx, tl: Any) -> dict[str, Any]:
    """Size, frame rate and length of a timeline, and every video clip's file, zoom and the size Resolve reads for it."""
    s = c.api(tl, "Timeline.GetSettings") or {}
    fps = float(s.get("timelineFrameRate") or 24)
    start, end = float(c.api(tl, "Timeline.GetStartFrame") or 0), float(c.api(tl, "Timeline.GetEndFrame") or 0)
    clips: list[dict[str, Any]] = []
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "video", n) or []:
            mpi = c.api(it, "TimelineItem.GetMediaPoolItem")
            if mpi is None:  # titles, generators, compound clips: no file to judge
                continue
            path = str(c.api(mpi, "MediaPoolItem.GetClipProperty", "File Path") or "")
            size = str(c.api(mpi, "MediaPoolItem.GetClipProperty", "Resolution") or "")
            w, _, h = size.partition("x")
            clips.append(
                {
                    "name": str(c.api(it, "TimelineItem.GetName") or ""),
                    "path": path,
                    "zoom": float((c.api(it, "TimelineItem.GetProperties") or {}).get("ZoomX") or 1.0),
                    "resolve_width": int(w) if w.isdigit() else None,
                    "resolve_height": int(h) if h.isdigit() else None,
                    "seconds": (float(c.api(it, "TimelineItem.GetEnd")) - float(c.api(it, "TimelineItem.GetStart"))) / fps,
                }
            )
    return {
        "width": int(s.get("timelineResolutionWidth") or 1920),
        "height": int(s.get("timelineResolutionHeight") or 1080),
        "fps": fps,
        "seconds": round(max(0.0, end - start) / fps, 3),
        "clips": clips,
    }


def source_facts(clips: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """One row per file (ffprobe: shown size, rotation, frame rate), with the smallest zoom any of its clips has."""
    rows: dict[str, dict[str, Any]] = {}
    unread: list[str] = []
    for cl in clips:
        key = cl["path"]
        if key in rows:
            rows[key]["zoom"] = min(rows[key]["zoom"], cl["zoom"])
            rows[key]["seconds"] += cl["seconds"]
            continue
        p = Path(key) if key else None
        if p is None or not p.is_file():
            unread.append(cl["name"] or key or "a clip")
            continue
        try:
            v = probe(p).get("video") or {}
        except Exception:  # ffprobe missing or the file unreadable: say so, never guess
            unread.append(cl["name"] or p.name)
            continue
        rows[key] = {
            "name": cl["name"] or p.name,
            "width": v.get("width"),
            "height": v.get("height"),
            "rotation": v.get("rotation") or 0,
            "fps": v.get("fps"),
            "seconds": cl["seconds"],
            "zoom": cl["zoom"],
            "resolve_width": cl["resolve_width"],
            "resolve_height": cl["resolve_height"],
        }
    return list(rows.values()), unread


@tool("analysis")
def check_guards(
    c: Ctx,
    timeline: TimelineRef = "current",
    platform: Annotated[Literal["", "reels", "shorts", "tiktok"], Field(description="A vertical platform: the timeline must be 1080x1920")] = "",
    width: Annotated[int, Field(ge=0, le=8192, description="Asked size (wins over the platform); 0 = none")] = 0,
    height: Annotated[int, Field(ge=0, le=8192)] = 0,
    fps: Annotated[float, Field(ge=0, le=120, description="Asked frame rate; 0 = it must be the material's")] = 0,
    target_seconds: Annotated[float, Field(ge=0, description="Target length; 0 = no length check")] = 0,
    tolerance_seconds: Annotated[float, Field(ge=0)] = 0,
    captions: Annotated[Literal["none", "timeline", "file"], Field(description="Grade the timeline's subtitle clips, or an .srt file")] = "none",
    captions_file: str = "",
    language: Annotated[str, Field(description="Language of the captions (ta, en, tamil ...) for the script check")] = "auto",
) -> dict[str, Any]:
    """Check a timeline before calling it done: size for Reels, Shorts or TikTok, frame rate vs the footage, rotated clips, black
    bars (pillarbox, letterbox), an uncut timeline far over the target length, and caption quality (loops, repeats, reading speed)."""
    tl = c.timeline(timeline)
    facts = timeline_facts(c, tl)
    sources, unread = source_facts(facts["clips"])
    problems = guards.format_problems(facts, sources, platform, width, height, fps)
    problems += guards.uncut_problems(facts["seconds"], target_seconds, tolerance_seconds)
    out: dict[str, Any] = {
        "timeline": {k: facts[k] for k in ("width", "height", "fps", "seconds")},
        "clips": len(facts["clips"]),
        "sources_read": len(sources),
    }
    gate = None
    if captions == "timeline":
        gate = guards.caption_gate(subtitle_lines(c, tl), language)
    elif captions == "file":
        p = Path(captions_file).expanduser()
        gate = guards.caption_gate(guards.parse_srt(p.read_text(encoding="utf-8-sig", errors="replace")), language) if p.is_file() else None
        if gate is None:
            problems.append({"check": "captions", "problem": f"There is no caption file {captions_file}.", "fix": "Give the path of an .srt file."})
    if gate is not None:
        out["caption_gate"] = {k: gate[k] for k in ("passed", "lines", "bad", "not_checked", "note")} | {"bad_lines": gate["bad_lines"][:8]}
    passed = not problems and (gate is None or gate["passed"])
    out |= {
        "passed": passed,
        "problems": problems,
        "not_checked": [f"clips whose file could not be read: {', '.join(unread[:5])}"] if unread else [],
        "next": "Nothing blocks calling it done." if passed else "Fix the problems (each has a fix), then check again.",
    }
    return out


# ------------------------------------------------------------------------------------ Phase 5.9 the critic
def structure(c: Ctx, tl: Any, fps: float) -> dict[str, Any]:
    """What the edit has: cut times on track 1, titles, motion, grade and sound beyond the camera sound."""
    cuts: list[float] = []
    titles = motion = grade = 0
    first_event: float | None = None
    start = float(c.api(tl, "Timeline.GetStartFrame") or 0)
    pictures: set[str] = set()
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "video", n) or []:
            at = (float(c.api(it, "TimelineItem.GetStart")) - start) / fps
            mpi = c.api(it, "TimelineItem.GetMediaPoolItem")
            if n == 1 and at > 0.01:
                cuts.append(at)
            if mpi is None:
                titles += 1
                first_event = at if first_event is None else min(first_event, at)
            else:
                pictures.add(str(c.api(mpi, "MediaPoolItem.GetUniqueId") or ""))
            props = c.api(it, "TimelineItem.GetProperties") or {}
            moved = abs(float(props.get("ZoomX") or 1) - 1) > 0.01 or abs(float(props.get("Pan") or 0)) > 0.5
            if int(c.api(it, "TimelineItem.GetFusionCompCount") or 0) > 0 or moved:
                motion += 1
                first_event = at if first_event is None else min(first_event, at)
            graph = c.api(it, "TimelineItem.GetNodeGraph", allow_false=True)
            if graph and int(c.api(graph, "Graph.GetNumNodes", allow_false=True) or 0) > 1:
                grade += 1
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "subtitle") or 0) + 1):
        titles += len(c.api(tl, "Timeline.GetItemListInTrack", "subtitle", n) or [])
    sound = 0
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "audio") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "audio", n) or []:
            mpi = c.api(it, "TimelineItem.GetMediaPoolItem")
            if mpi is not None and str(c.api(mpi, "MediaPoolItem.GetUniqueId") or "") not in pictures:
                sound += 1
    if cuts:
        first_event = min(cuts[0], first_event) if first_event is not None else cuts[0]
    return {"cuts": sorted(cuts), "titles": titles, "motion": motion, "grade": grade, "sound": sound, "first_event_s": first_event}


@tool("analysis", write=True)
def critique_edit(
    c: Ctx,
    timeline: TimelineRef,
    action: Literal["rubric", "critique"] = "critique",
    video_type: Literal["shortform", "talking_head", "longform", "motion_graphics", "music_video", "ad", "tutorial", "cinematic", "other"] = "other",
    platform: Annotated[Literal["", "reels", "shorts", "tiktok"], Field(description="A vertical platform: the timeline must be 1080x1920")] = "",
    target_seconds: Annotated[float, Field(ge=0)] = 0,
    tolerance_seconds: Annotated[float, Field(ge=0)] = 0,
    captions: Annotated[Literal["none", "timeline", "file"], Field(description="Grade the timeline's subtitles, or an .srt file")] = "none",
    captions_file: str = "",
    language: str = "auto",
    target_lufs: float | None = None,
    rendered_file: Annotated[str, Field(description="A render of this edit (full path): loudness, black and silent parts are checked")] = "",
    style_profile: Annotated[str, Field(description="rubric: a reference's style_profile.json (understand_footage action=style), full path")] = "",
) -> dict[str, Any]:
    """The critic: scores an edit against a rubric written before it is judged (output-blind): hard checks (format, black bars,
    length, captions, a checked render) and weighted craft criteria (pacing, hook, titles, motion, grade, sound), each with
    evidence and timecodes, the three weakest moments, and a verdict. A hard failure caps the score at 4."""
    import hashlib
    import json

    from .. import critique, guards, mediacheck

    tl = c.timeline(timeline)
    uid = str(c.api(tl, "Timeline.GetUniqueId") or "tl")
    folder = c.rt.config.data_subdir("critique") / uid
    folder.mkdir(parents=True, exist_ok=True)
    rub_file = folder / "rubric.json"
    if action == "rubric" or not rub_file.is_file():
        ref = None
        if style_profile:
            sp = Path(style_profile).expanduser()
            need(sp.is_file(), "NOT_FOUND", f"There is no style profile {style_profile}.", "understand_footage action=style on the reference first.")
            ref = json.loads(sp.read_text(encoding="utf-8"))
        rub = critique.rubric(video_type, platform, target_seconds, captions != "none", target_lufs, ref)
        c.changing("write the rubric", file=str(rub_file))
        rub_file.write_text(json.dumps(rub, indent=1), encoding="utf-8")
        if action == "rubric":
            return {"rubric": rub, "file": str(rub_file), "next": "Make the edit; then critique_edit action=critique (the rubric stays fixed)."}
        blind = False
    else:
        rub = json.loads(rub_file.read_text(encoding="utf-8"))
        body = {k: v for k, v in rub.items() if k not in ("made", "sha256")}
        need(hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() == rub.get("sha256"), "GATE_FAILED",
             "The saved rubric was changed after it was written.", "Write a new one with action=rubric before the edit is judged.")  # fmt: skip
        blind = True
    facts = timeline_facts(c, tl)
    sources, unread = source_facts(facts["clips"])
    fmt = guards.format_problems(facts, sources, platform, 0, 0, 0)
    length = guards.uncut_problems(facts["seconds"], target_seconds, tolerance_seconds) if target_seconds else []
    if not target_seconds and facts["clips"] and len(facts["clips"]) <= 2 and facts["seconds"] > 60:
        length = [
            {"check": "length", "problem": f"{facts['seconds']:.0f} s in {len(facts['clips'])} uncut clip(s)", "fix": "Cut it down to the story."}
        ]
    gate = None
    if captions == "timeline":
        gate = guards.caption_gate(subtitle_lines(c, tl), language)
    elif captions == "file":
        p = Path(captions_file).expanduser()
        need(p.is_file(), "NOT_FOUND", f"There is no caption file {captions_file}.", "Give the full path of an .srt file.")
        gate = guards.caption_gate(guards.parse_srt(p.read_text(encoding="utf-8-sig", errors="replace")), language)
    render = None
    if rendered_file:
        f = Path(rendered_file).expanduser()
        need(f.is_file(), "NOT_FOUND", f"There is no file {rendered_file}.", "Render a proxy first (review action=proxy_render).")
        render = mediacheck.judge(mediacheck.measure(f), None, target_lufs, -1.0 if target_lufs is not None else None)
    st = structure(c, tl, facts["fps"])
    all_facts = {"format_problems": fmt, "length_problems": length, "caption_gate": gate, "render": render, "fps": facts["fps"],
                 "seconds": facts["seconds"], "pace": critique.pacing(st["cuts"], facts["seconds"], fps=facts["fps"]), **st}  # fmt: skip
    scored = critique.score(rub, all_facts)
    return {
        "verdict": critique.verdict(scored),
        "score": scored["total"],
        "hard_failed": scored["hard_failed"],
        "criteria": scored["criteria"],
        "pacing": all_facts["pace"],
        "weakest": critique.weakest(all_facts, scored, facts["fps"]),
        "rubric": {"file": str(rub_file), "sha256": rub["sha256"], "made": rub["made"], "output_blind": blind},
        "not_checked": [f"clips whose file could not be read: {', '.join(unread[:5])}"] if unread else [],
        "next": "Fix the hard failures first, then the weakest moments; at most 3 rounds, then show the person.",
    }


# ------------------------------------------------------------------------------------ Phase 6.4-6.7 the quality gate
def features(c: Ctx, tl: Any, fps: float, seconds: float, st: dict[str, Any], render_lufs: float | None) -> dict[str, Any]:
    """The feature counts ON THE TIMELINE (6.4). None = the API cannot count it (a written reason is needed)."""
    start = float(c.api(tl, "Timeline.GetStartFrame") or 0)
    titles_at: list[tuple[float, float]] = []
    comps = 0
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "video") or 0) + 1):
        for it in c.api(tl, "Timeline.GetItemListInTrack", "video", n) or []:
            a = (float(c.api(it, "TimelineItem.GetStart")) - start) / fps
            b = (float(c.api(it, "TimelineItem.GetEnd")) - start) / fps
            if c.api(it, "TimelineItem.GetMediaPoolItem") is None:
                titles_at.append((a, b))
            if int(c.api(it, "TimelineItem.GetFusionCompCount") or 0) > 0:
                comps += 1
    subs = sum(
        len(c.api(tl, "Timeline.GetItemListInTrack", "subtitle", n) or [])
        for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "subtitle") or 0) + 1)
    )
    sfx_at: list[float] = []
    amb = layers = 0
    for n in range(1, int(c.api(tl, "Timeline.GetTrackCount", "audio") or 0) + 1):
        name = str(c.api(tl, "Timeline.GetTrackName", "audio", n) or "").lower()
        items = c.api(tl, "Timeline.GetItemListInTrack", "audio", n) or []
        if items:
            layers += 1
        if any(k in name for k in ("sfx", "fx", "whoosh", "effect")):
            sfx_at += [(float(c.api(it, "TimelineItem.GetStart")) - start) / fps for it in items]
        if "amb" in name and items:
            amb += 1
    cuts = st["cuts"]
    near = sum(1 for cut in cuts if any(abs(cut - s) <= 0.5 for s in sfx_at))
    base = str(c.api(tl, "Timeline.GetName") or "").split(" AI v")[0]
    count = int(c.api(c.project, "Project.GetTimelineCount") or 0)
    versions = sum(
        1 for i in range(1, count + 1) if str(c.api(c.api(c.project, "Project.GetTimelineByIndex", i), "Timeline.GetName") or "").startswith(base)
    )
    have: dict[str, Any] = {
        "captions": subs, "titles": len(titles_at), "loudness_pass": None if render_lufs is None else int(abs(render_lufs + 14) <= 1.0),
        "hook_title": int(any(a <= 3.0 for a, _ in titles_at)), "end_card": int(any(b >= seconds - 0.5 and a >= seconds - 6 for a, b in titles_at)),
        "motion_events": st["motion"], "sfx_transition_share": round(near / len(cuts), 2) if cuts else 0.0, "music_ducking": None,
        "grade_primary": st["grade"], "grade_look": None, "speed_ramps": None, "tracked_or_kinetic_title": None, "ambience_layers": amb,
        "secondary_correction": None, "fusion_custom": comps, "fusion_graphics": comps, "kinetic_type": None, "particles_or_3d": None,
        "windows_qualifiers": None, "sound_layers": layers, "versions": versions,
    }  # fmt: skip
    have["distinct_features"] = sum(1 for k, v in have.items() if isinstance(v, (int, float)) and v > 0)
    return have


@tool("analysis", write=True, timeout=60)
def quality_gate(
    c: Ctx,
    timeline: TimelineRef,
    depth: Literal["quick", "standard", "pro", "agency"] = "standard",
    edit_file: Annotated[str, Field(description="The edit file this timeline was made from (root:relative), for the plan and beat checks")] = "",
    video_type: Literal[
        "shortform", "talking_head", "longform", "motion_graphics", "music_video", "ad", "tutorial", "cinematic", "other"
    ] = "shortform",
    platform: Literal["", "reels", "shorts", "tiktok"] = "",
    target_seconds: Annotated[float, Field(ge=0)] = 0,
    captions_file: str = "",
    language: str = "auto",
    rendered_file: Annotated[str, Field(description="A render of this timeline (full path): loudness, black, frozen, flashes")] = "",
    style_profile: Annotated[str, Field(description="A reference's style_profile.json (full path): its pacing band wins")] = "",
    reasons: Annotated[dict[str, str], Field(description="feature -> why it is short or cannot be counted (at least 10 characters)")] = {},  # noqa: B006
    motion_audited: Annotated[bool, Field(description="audit_motion passed on every Fusion comp of this timeline")] = False,
) -> Any:
    """The gates before 'done' (6.6) in ONE table with evidence ids: format, captions, length, plan implemented, beat template,
    motion rubric, cuts, safe areas, loudness, licence, the feature budget of the depth (counted on the timeline), pacing band and
    the critic. 'done' only with the full evidence pack (6.7); else 'not done' and what is missing. One picture: the beat frames."""
    import json

    from .. import critique, editfile, footage, guards, mediacheck, planner
    from .vision import sheet_of

    tl = c.timeline(timeline)
    facts = timeline_facts(c, tl)
    fps, seconds = facts["fps"], facts["seconds"]
    sources, _ = source_facts(facts["clips"])
    st = structure(c, tl, fps)
    rows: list[dict[str, Any]] = []

    def gate(name: str, ok: bool | None, evidence: Any, fix: str = "") -> None:
        rows.append(
            {"gate": name, "pass": ok, "evidence_id": f"E{len(rows) + 1}", "evidence": evidence, **({"fix": fix} if fix and ok is not True else {})}
        )

    fmt = guards.format_problems(facts, sources, platform, 0, 0, 0)
    gate(
        "format",
        not fmt,
        [f"{p['check']}: {p['problem']}" for p in fmt] or [f"{facts['width']}x{facts['height']} {fps:g} fps"],
        "Fix size, frame rate, rotation or black bars.",
    )
    spec, beats = None, []
    if edit_file:
        spec = editfile.parse(c.rt.config.roots().read(edit_file).read_text(encoding="utf-8"))
        beats = spec.get("beats") or []
    lines = (
        guards.parse_srt(Path(captions_file).read_text(encoding="utf-8-sig", errors="replace"))
        if captions_file and Path(captions_file).is_file()
        else subtitle_lines(c, tl)
    )
    cap = guards.caption_gate(lines, language) if lines else None
    tamil = language.lower() in ("ta", "tamil")
    gate("captions", bool(cap and cap["passed"]) if cap else (False if depth != "quick" or lines else None),
         ([f"{cap['bad']} bad of {cap['lines']} lines"] if cap else ["no captions"]) + (["Tamil: needs the person's proofreading"] if tamil else []),
         "Fix the caption lines named by check_guards, or add captions.")  # fmt: skip
    length = guards.uncut_problems(seconds, target_seconds, target_seconds * 0.15) if target_seconds else []
    gate("length", not length, [p["problem"] for p in length] or [f"{seconds:.1f} s"], "Cut it to the target length.")
    if spec is not None:
        comp, problems = editfile.validate(spec)
        side = editfile.read_sidecar(c.rt.config.data_dir, str(c.api(tl, "Timeline.GetUniqueId") or ""))
        todo = [o for o in editfile.diff(comp, side) if o["op"] not in ("keep", "skip")] if side else ["no apply recorded"]
        gate("plan implemented", not todo and not [p for p in problems if p.level == "error"], [f"{o['op']} {o['id']}" if isinstance(o, dict) else o for o in todo][:8] or ["every item of the edit file is on the timeline"],
             "edit_file action=plan, then apply.")  # fmt: skip
        bad_beats = planner.check_beats(beats, facts["height"] > facts["width"], platform or "vertical")
        gate(
            "beat template",
            not bad_beats,
            [f"{b['where']}: {b['message']}" for b in bad_beats][:6] or [f"{len(beats)} beats complete"],
            "Fill every beat field.",
        )
        lic = editfile.licence_rule(spec, comp)
        gate("licence", not lic, [p.message for p in lic] or ["no licence problem"], "Private render plus a version without the song.")
        safe = [b for b in bad_beats if "safe area" in b["message"]]
        gate(
            "safe areas",
            not safe,
            [b["where"] for b in safe] or [f"text positions inside {planner.safe_area(platform or 'vertical')['source']}"],
            "Move the text inside the safe area.",
        )
    else:
        for name in ("plan implemented", "beat template", "licence", "safe areas"):
            gate(name, False, ["no edit file given"], "Pass edit_file: the gates check the plan against the timeline.")
    gate("motion rubric", True if st["motion"] == 0 or motion_audited else None,
         ["no Fusion motion on this timeline"] if st["motion"] == 0 else (["audit_motion passed (reported)"] if motion_audited else [f"{st['motion']} items with motion"]),
         "Run audit_motion on each Fusion comp, then pass motion_audited=true.")  # fmt: skip
    render_lufs, ok_l, cuts_ok = None, False, False
    if rendered_file:
        f = Path(rendered_file).expanduser()
        need(f.is_file(), "NOT_FOUND", f"There is no file {rendered_file}.", "Render a proxy first (review action=proxy_render).")
        m = mediacheck.measure(f)
        render_lufs = m.get("lufs")
        ff = footage.probe(mediacheck.program("ffprobe"), f)
        passed = footage.one_pass(mediacheck.program("ffmpeg"), f, ff)
        cuts_ok = not passed["black"] and not passed["frozen"]
        gate("cuts", cuts_ok, [f"black {passed['black'][:3]}", f"frozen {passed['frozen'][:3]}"], "Remove black or frozen frames at the cuts.")
        ok_l = render_lufs is not None and abs(render_lufs + 14) <= 1.0 and (m.get("true_peak") or 0) <= -1.0
        gate("loudness", ok_l, [f"{render_lufs} LUFS, {m.get('true_peak')} dBTP (want -14 / -1)"], "master_audio to -14 LUFS, -1 dBTP.")
    else:
        gate("cuts", None, ["no render checked"], "Render a proxy and pass rendered_file.")
        gate("loudness", None, ["no render checked"], "Render a proxy and pass rendered_file.")
    have = features(c, tl, fps, seconds, st, render_lufs)
    budget = planner.budget_rows(depth, have, reasons)
    short = [r["feature"] for r in budget if not r["ok"]]
    gate(
        "feature budget",
        not short,
        [f"short: {', '.join(short)}"] if short else [f"{depth}: every feature counted or explained"],
        "Add the features, or write a reason for each.",
    )
    pace = critique.pacing(st["cuts"], seconds, fps=fps)
    pace["per_10s"] = planner.per_10s(st["cuts"], seconds)
    style = json.loads(Path(style_profile).read_text(encoding="utf-8")) if style_profile and Path(style_profile).is_file() else None
    held_moves = st["motion"] > 0 and pace["longest_s"] > 0
    pg = planner.pacing_gate(pace, video_type, style, held_moves)
    gate("pacing band", pg["pass"], [f"{pg['cuts_per_minute']} cuts/min, band {pg['band']} from {pg['band_from']}", f"longest hold {pg['longest_hold_s']} s"] + ([pg["why"]] if pg["why"] else []),
         "Recut to the band; a long hold needs a push-in or punch-in.")  # fmt: skip
    rub = critique.rubric(video_type, platform, target_seconds, bool(lines), -14.0)
    allf = {"format_problems": fmt, "length_problems": length, "caption_gate": cap, "fps": fps, "seconds": seconds, "pace": pace,
            "render": [{"check": "loudness", "ok": ok_l}, {"check": "cuts", "ok": cuts_ok}] if rendered_file else None, **st}  # fmt: skip
    scored = critique.score(rub, allf)
    side = editfile.read_sidecar(c.rt.config.data_dir, str(c.api(tl, "Timeline.GetUniqueId") or "")) or {}
    revised = any(h.get("clips_changed") for h in (side.get("history") or [])[1:])
    verdict = critique.verdict(scored)
    gate("critic", verdict["done"] and revised, [f"score {scored['total']}", verdict["why"], "a revision changed shots or pacing" if revised else "no revision that changed shots, story or pacing yet"],
         "Fix the weakest moments; at least one revision must change pacing, story or shot choice.")  # fmt: skip
    frames = sorted({int(b.get("at_s", 0) * fps) for b in beats} | {0}) if beats else [0, *[int(x * fps) for x in st["cuts"][:7]]]
    try:
        pic: Any = sheet_of(c, tl, "Timeline", frames[:9], 320)
        framed = True
    except ResolveError:
        pic, framed = {}, False
    pack = {"frames at beat boundaries": framed, "safe-area check": any(r["gate"] == "safe areas" and r["pass"] for r in rows),
            "loudness readout": render_lufs is not None, "budget table": True, "pacing table": True, "gate table": True,
            "critique summary": True}  # fmt: skip
    missing = [k for k, v in pack.items() if not v]
    failed = [r["gate"] for r in rows if r["pass"] is not True]
    done = not failed and not missing
    pic.update(
        {
            "done": done,
            "answer": "done" if done else "not done",
            "not_done_because": ([f"gates not passed: {', '.join(failed)}"] if failed else [])
            + ([f"evidence missing: {', '.join(missing)}"] if missing else []),
            "gates": rows,
            "budget": budget,
            "pacing": pg,
            "critique": {"score": scored["total"], "weakest": critique.weakest(allf, scored, fps)},
            "evidence_pack": pack,
            "picture": "frames at the beat boundaries, left to right",
        }
    )
    return pic
