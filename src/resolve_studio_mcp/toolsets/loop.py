"""core: the editing loop. Brief, analysis, plan, new timeline, test render, checks, corrections, final render. A person decides three times."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import brief as briefs
from .. import editplan, guards, jobstore, mediacheck, mediatools, qa
from ..approval import IN_WINDOW
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import track_items, uid
from ..jobstore import Job
from ..registry import tool
from ..versions import fingerprint
from .common import AsyncCtx, Confirm, Wait, missing
from .ingest import follow, local_file, probe
from .plan import checklists, review
from .render import render_steps
from .vision import Picture, shrink, write_frame

JobArg = Annotated[str, Field(description="Id from brief action=create")]
PLATFORM = {"tiktok": "tiktok", "instagram_reels": "reels", "youtube_shorts": "shorts", "tv": "title_safe"}


def eyes_for(c: Ctx, handle: str, brief: dict[str, Any]) -> list[dict[str, Any]]:
    """The calls that show this version: every animated graphic, every cut, the safe areas, the sound."""
    tl = c._pin(handle)
    calls: list[dict[str, Any]] = []
    graphics = [i for tt, n, i in track_items(tl) if tt == "video" and n > 1 and int(i.GetFusionCompCount() or 0)]
    for it in graphics[:12]:
        calls.append({"tool": "preview_animation", "args": {"target": f"ti:{uid(it)}", "n": 12, "spacing": "ease"}})
        calls.append({"tool": "audit_motion", "args": {"target": f"ti:{uid(it)}"}})
    cuts = max(0, len(tl.GetItemListInTrack("video", 1) or []) - 1)
    calls += [{"tool": "cut_review", "args": {"cut": n, "timeline": handle}} for n in range(1, min(cuts, 20) + 1)]
    wanted = [str((brief.get("captions") or {}).get("safe_zone") or ""), *(str(d.get("safe_zone") or "") for d in brief.get("deliverables", []))]
    places = {PLATFORM.get(w, "") for w in wanted} - {""}
    for platform in sorted(places):
        calls += [{"tool": "safe_zone", "args": {"target": f"ti:{uid(it)}", "platform": platform}} for it in graphics[:6]]
    length = int(tl.GetEndFrame()) - int(tl.GetStartFrame())
    calls.append({"tool": "audio_view", "args": {"target": f"0-{length}", "timeline": handle}})
    return calls


async def decision(a: AsyncCtx, what: str, show: dict[str, Any]) -> tuple[str, str]:
    """A person decides: the server asks in the app, or in a window on this computer. Nothing that the AI writes counts.
    Returns the person's words, and how they were asked."""
    await a.run(lambda c: c.changing(f"ask the user to approve {what}", **show), write=True)  # a dry run ends here
    text = f"{what}\n\n" + json.dumps(show, indent=1, ensure_ascii=False)[:6000]
    answer, words = await a.ask_person(text) if a.ask_person else ("cannot", "")
    if answer == "yes":
        return words or "(approved in the app)", "in a window on the computer" if words == IN_WINDOW else "in the app"
    if answer == "no":
        raise ResolveError("NOT_APPROVED", f"The user did not approve: {words or 'no reason given'}.", "Change it as the user wants, and ask again.")
    raise ResolveError(
        "CONFIRMATION_REQUIRED", "Nobody could be asked: this app cannot ask the user, and no window could be opened on the computer with Resolve."
    )


@tool("core", write=True)
async def brief(
    a: AsyncCtx,
    action: Literal["create", "validate", "show", "approve", "list", "schema"],
    job: JobArg = "",
    name: Annotated[str, Field(description="create: a short name for the job")] = "",
    brief: Annotated[
        dict[str, Any] | None,
        Field(description="create, validate: {goal, video_type, target_seconds, sources, deliverables, ...}; see action=schema"),
    ] = None,
) -> dict[str, Any]:
    """Start an edit with a brief: goal, length, format, loudness, what must stay or go. create checks it and makes a job folder; show it to
    the user; approve asks the user (checkpoint 1 of 3). Then edit_job does the rest."""
    if action == "schema":
        return {"schema": briefs.schema(), "safe_zones": briefs.SAFE, "check_limits": qa.LIMITS}
    if action == "list":
        return {"jobs": jobstore.listing(a.config)}
    if action in ("create", "validate"):
        missing(brief=brief)
        problems = briefs.validate(brief or {})
        errors = [p.to_dict() for p in problems if p.level == "error"]
        if action == "validate":
            return {"valid": not errors, "problems": [p.to_dict() for p in problems], "with_defaults": None if errors else briefs.full(brief or {})}
        need(
            not errors,
            "BAD_ARGUMENTS",
            f"The brief has {len(errors)} errors. First: {errors[0]['where']}: {errors[0]['message']}" if errors else "",
            "Correct it; see action=schema.",
        )
        full = briefs.full(brief or {})
        for n, s in enumerate(full["sources"]):  # a media pool clip: its file, so that it can be looked into
            if s.startswith("mpi:"):
                try:
                    full["sources"][n] = str(await local_file(a, s))
                except ResolveError:
                    pass  # no Resolve, or no single file: it stays a media pool clip
        made = jobstore.create(a.config, name or str(full["goal"])[:30], full)
        return {
            "job": made.id,
            "folder": str(made.folder),
            "brief": made.brief,
            "next": "Show the brief with all its defaults to the user. Then action=approve: the server asks the user itself.",
        }
    j = jobstore.get(a.config, job)
    if action == "show":
        return {"job": j.id, "brief": j.brief, "approved": j.approved("brief", j.brief), "approvals": j.state.get("approvals", {})}
    words, how = await decision(a, "The brief of this edit", {"brief": j.brief})
    j.approve("brief", j.brief, words, how)
    j.update(clock=time.time())
    return {"job": j.id, "approved": True, "verify": "verified" if j.approved("brief", j.brief) else "mismatch", "next": "edit_job action=analyze"}


# ------------------------------------------------------------------------------------ analysis of the sources
def sources_of(j: Job) -> list[Path]:
    return [Path(s).expanduser() for s in j.brief["sources"] if not s.startswith("mpi:")]


def facts_file(path: Path, kind: str) -> str:
    return f"analysis/{jobstore.media_hash(path)}_{kind}.json"


def transcripts(j: Job, plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """source id -> words, for sources that were transcribed."""
    out = {}
    for s in plan["sources"]:
        p = Path(s["path"]).expanduser() if s.get("path") else None
        data = j.read(facts_file(p, "words")) if p is not None and p.is_file() else None
        if p is not None and data and data.get("segments"):
            out[s["id"]] = briefs.without_silence(data, (j.read(facts_file(p, "levels")) or {}).get("silence") or [])
    return out


def scene_times(j: Job, plan: dict[str, Any]) -> dict[str, list[float]]:
    out = {}
    for s in plan["sources"]:
        p = Path(s["path"]).expanduser() if s.get("path") else None
        data = j.read(facts_file(p, "levels")) if p is not None and p.is_file() else None
        if data:
            out[s["id"]] = data.get("scenes", [])
    return out


async def job_step(a: AsyncCtx, j: Job, key: str, start: Any, wait: float) -> dict[str, Any] | None:
    """Start a background program, or go on with it. The answer, or None while it runs. A lost one (after a crash) starts again."""
    running = a.rt.jobs.setdefault("edit jobs", {})
    mine = f"{j.id}/{key}"
    try:
        work = a.rt.media.get(running[mine]) if mine in running else None
    except ResolveError:
        work = None
    if work is None:
        work = start()
        running[mine] = work.id
    try:
        out = await follow(a, work, wait, "edit_job")
    except ResolveError:
        running.pop(mine, None)
        raise
    if not out["finished"]:
        return None
    running.pop(mine, None)
    return out


def own_program(a: AsyncCtx, j: Job, spec: dict[str, Any]) -> mediatools.Job:
    file = j.write(f"analysis/spec_{jobstore.digest(spec)}.json", spec)
    return a.rt.media.start(
        "checks", [sys.executable, "-m", "resolve_studio_mcp.qa_run", str(file)], lambda text: dict(json.loads(text.strip().splitlines()[-1]))
    )


async def analyze(a: AsyncCtx, j: Job, model: str, language: str, wait: float) -> dict[str, Any]:
    end, done, skipped = time.monotonic() + wait, [], []
    has_tools = True
    try:
        mediatools.tools_python(a.config)
    except ResolveError:
        has_tools = False
    for path in sources_of(j):
        if not j.read(facts_file(path, "probe")):
            j.write(facts_file(path, "probe"), await asyncio.to_thread(probe, path))
        info = j.read(facts_file(path, "probe"))
        picture = path.suffix.lower() in briefs.PICTURES
        kinds = [] if picture else ["levels"]
        if info.get("audio") and has_tools:
            kinds.append("words")
            if j.brief["video_type"] in ("music_video", "ad", "shortform") or "video" not in info:
                kinds.append("beats")
        if "video" in info and has_tools and not picture:
            kinds.append("faces")
        if info.get("audio") and not has_tools:
            skipped.append(f"{path.name}: words, beats, faces (the analysis packages are not installed)")
        for kind in kinds:
            name = facts_file(path, kind)
            if j.read(name) is not None:
                done.append(f"{path.name}: {kind}")
                continue

            def start(kind: str = kind, path: Path = path, info: dict[str, Any] = info) -> mediatools.Job:
                if kind == "levels":
                    return own_program(a, j, {"do": "levels", "path": str(path), "has_video": "video" in info, "has_audio": bool(info.get("audio"))})
                args = {"path": str(path), "out_dir": str(j.path("analysis/x").parent), "allow_download": a.config.enable_network}
                more = {"words": {"language": language, "model": model}, "beats": {}, "faces": {"per_second": 1}}[kind]
                return a.rt.media.worker({"words": "transcribe"}.get(kind, kind), {**args, **more}, dict)

            try:
                if kind == "beats" and path.suffix.lower() not in (".wav", ".flac"):  # the beat finder reads sound files only
                    wav = j.path(f"analysis/{jobstore.media_hash(path)}.wav")
                    if not wav.is_file():
                        cmd = [mediacheck.program("ffmpeg"), "-y", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "22050", str(wav)]
                        await asyncio.to_thread(mediacheck.run, cmd, 600)

                    def start(wav: Path = wav) -> mediatools.Job:
                        return a.rt.media.worker("beats", {"path": str(wav), "out_dir": str(wav.parent)}, dict)

                out = await job_step(a, j, name, start, max(1.0, end - time.monotonic()))
            except ResolveError as exc:
                if kind == "levels":
                    raise
                j.write(name, {"missing": exc.message[:300]})
                skipped.append(f"{path.name}: {kind} ({exc.message[:120]})")
                continue
            if out is None:
                return {"finished": False, "done": done, "now": f"{path.name}: {kind}", "next": "Still running: call edit_job action=analyze again."}
            j.write(name, {k: v for k, v in out.items() if k not in ("finished", "job_id")})
            done.append(f"{path.name}: {kind}")
    j.log("analyzed", done=len(done), skipped=skipped)
    return {
        "finished": True,
        "done": done,
        "not_possible": skipped,
        "summary": summary(j),
        "next": "edit_job action=shots, then write the strategy and the plan.",
    }


def summary(j: Job) -> list[dict[str, Any]]:
    out = []
    for n, path in enumerate(sources_of(j)):
        info = j.read(facts_file(path, "probe")) or {}
        levels = j.read(facts_file(path, "levels")) or {}
        words = j.read(facts_file(path, "words")) or {}
        text = " ".join(s.get("text", "") for s in words.get("segments", []))
        out.append(
            {
                "source": f"s{n + 1}",
                "path": str(path),
                "hash": jobstore.media_hash(path),
                "seconds": info.get("seconds"),
                "video": info.get("video"),
                "scenes": len(levels.get("scenes", [])),
                "lufs": levels.get("lufs"),
                "silence": levels.get("silence", [])[:20],
                "words": len(briefs.words_of(words)),
                "text": text[:1500],
                "words_file": str(j.folder / facts_file(path, "words")) if words.get("segments") else None,
                "beats": len((j.read(facts_file(path, "beats")) or {}).get("beats", [])),
                "speakers": "not told apart (use analyze_media op=transcribe detect_speakers=true for that)" if words.get("segments") else None,
            }
        )
    return out


async def shots(a: AsyncCtx, j: Job, notes: list[dict[str, Any]], cursor: int, limit: int) -> Any:
    """One picture per shot of the sources, for the AI to describe. Descriptions are kept."""
    if notes:
        have = {(n["source"], n["second"]): n for n in j.read("analysis/shots.json") or []}
        have.update({(str(n.get("source")), n.get("second")): n for n in notes})
        j.write("analysis/shots.json", list(have.values()))
        return {"kept": len(have)}
    rows = []
    for n, path in enumerate(sources_of(j)):
        info = j.read(facts_file(path, "probe")) or {}
        if "video" not in info:
            continue
        marks = [0.0, *(j.read(facts_file(path, "levels")) or {}).get("scenes", []), float(info["seconds"] or 0)]
        for x, y in zip(marks, marks[1:]):
            rows.append({"source": f"s{n + 1}", "path": str(path), "from": round(x, 2), "to": round(y, 2), "second": round((x + y) / 2, 2)})
    need(rows, "BAD_ARGUMENTS", "There are no shots yet.", "Run edit_job action=analyze first.")
    pic = Picture(
        b"",
        "",
        shots=rows[cursor : cursor + limit],
        total=len(rows),
        next="Describe each in a few words: edit_job action=shots shot_notes=[{source, second, what}]",
    )
    for r in rows[cursor : cursor + limit]:
        out = j.path(f"frames/{r['source']}_{r['second']:.2f}.jpg")
        cmd = [
            mediacheck.program("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-ss",
            str(r["second"]),
            "-i",
            r["path"],
            "-frames:v",
            "1",
            "-vf",
            "scale=480:-2",
            str(out),
        ]
        await asyncio.to_thread(mediacheck.run, cmd, 120)
        if out.is_file():
            data, mime, _, _ = shrink(out, 480)
            pic.pictures.append((data, mime))
    if cursor + limit < len(rows):
        pic["next_cursor"] = cursor + limit
    return pic


# ------------------------------------------------------------------------------------ plan and timeline
def keep_plan(j: Job, plan: dict[str, Any], snap: bool, fresh: bool, strategy: str = "") -> dict[str, Any]:
    texts = transcripts(j, plan) if not [p for p in editplan.validate(plan) if p.level == "error"] else {}
    moved: list[str] = []
    if snap and texts:
        plan, moved = briefs.snap(plan, texts)
    problems = editplan.validate(plan)
    if not [p for p in problems if p.level == "error"]:
        problems += briefs.fits(plan, j.brief, texts)
    errors = [p.to_dict() for p in problems if p.level == "error"]
    shown = {"moved_to_word_edges": moved, "problems": [p.to_dict() for p in problems]}
    if errors:
        return {"kept": False, "errors": len(errors), **shown, "next": "Correct the plan and send it again. Cuts inside words: snap=true."}
    version = j.version + 1
    j.write(f"plan_v{version}.json", plan)
    j.update(plan_version=version, **({"first_version": version, "strategy": strategy} if fresh else {}))
    j.log("plan kept", version=version, seconds=round(briefs.seconds_of(plan), 2))
    return {
        "kept": True,
        "plan_version": version,
        "seconds": round(briefs.seconds_of(plan), 2),
        "clips": len(plan["clips"]),
        **shown,
        "in_words": editplan.explain(plan),
    }


def strategy_of(j: Job) -> dict[str, Any]:
    return {"strategy": j.state.get("strategy", ""), "brief": j.brief}


def apply(c: Ctx, j: Job, plan: dict[str, Any], label: str) -> dict[str, Any]:
    based = plan["target"].get("based_on")
    original = c._pin(based) if based else None
    before = fingerprint(original) if original is not None else None
    others = {uid(t): fingerprint(t) for t in _timelines(c)}
    c.changing(
        f"build {label} as a new timeline",
        name=editplan.free_name(c, plan["target"]["timeline_name"]),
        steps=[o["what"] for o in editplan.operations(plan)][:40],
    )
    built = editplan.build(c, plan)
    differences, counts = editplan.compare(c, plan, built.timeline)
    bad = [s for s in built.steps if s["status"] not in ("verified", "unverifiable")]
    same = all(others.get(uid(t)) == fingerprint(t) for t in _timelines(c) if uid(t) in others)
    return {
        "timeline": c.ref(built.timeline, "Timeline"),
        "counts": counts,
        "differences": differences,
        "steps_not_ok": bad[:40],
        "other_timelines_untouched": same,
        "original_untouched": None if original is None else fingerprint(original) == before,
        "verify": "verified" if not differences and not bad and same else "mismatch",
    }


def _timelines(c: Ctx) -> list[Any]:
    from ..handles import timelines

    return list(timelines(c.project))


# ------------------------------------------------------------------------------------ checks
def overlay_slots(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Titles, and graphics of external_render on higher tracks."""
    slots = [{"name": t.get("id") or t["text"][:24], "start": t["start"], "end": t["start"] + t["duration"]} for t in plan.get("titles", [])]
    generated = {s["id"] for s in plan["sources"] if "/generated/" in str(s.get("path", "")).replace("\\", "/")}
    return slots + [
        {"name": s["id"], "start": s["start"], "end": s["end"]} for s in briefs.spans(plan) if s["source"] in generated and s["track"] > 1
    ]


def overlay_boxes(c: Ctx, handle: str, j: Job, plan: dict[str, Any], version: int) -> list[dict[str, Any]]:
    """Where titles and overlays are seen: the frame with and without the topmost track at that place."""
    from PIL import Image, ImageChops, ImageStat

    tl = c._pin(handle)
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    slots = overlay_slots(plan)
    c.changing("switch title tracks off and on again to see where the titles are", titles=len(slots))
    rows = [(n, editplan.relative(start, i.GetStart()), editplan.relative(start, i.GetEnd())) for tt, n, i in track_items(tl) if tt == "video"]
    out = []
    for s in slots[:20]:
        size = s["end"] - s["start"]
        edge = min(max(2, size // 4), 10)
        for place, f in (("start", s["start"] + edge), ("middle", s["start"] + size // 2), ("end", s["end"] - 1 - edge)):
            top = max((n for n, a, b in rows if a <= f < b), default=0)
            if not top:
                out.append({"name": s["name"], "place": place, "frame": f, "box": None})
                continue
            with_it = Image.open(write_frame(c, tl, "Timeline", f, 640)).convert("RGB")
            c.api(tl, "Timeline.SetTrackEnable", "video", top, False)
            try:
                without = Image.open(write_frame(c, tl, "Timeline", f, 640)).convert("RGB").resize(with_it.size)
            finally:
                c.api(tl, "Timeline.SetTrackEnable", "video", top, True)
            diff = ImageChops.difference(with_it, without).convert("L").point(lambda v: 255 if v > 28 else 0)
            box = diff.getbbox()
            bright, under = (sum(ImageStat.Stat(x).mean) / 3 for x in (with_it, without))
            w, h = with_it.size
            out.append(
                {
                    "name": s["name"],
                    "place": place,
                    "frame": f,
                    "box": [box[0] / w, box[1] / h, box[2] / w, box[3] / h] if box else None,
                    "black": bright < 4 and under > 20,
                }
            )
            if place == "middle":
                with_it.save(j.path(f"frames/v{version}_{f}.jpg"), quality=85)
    return out


async def check(a: AsyncCtx, j: Job, version: int, wait: float, model: str, language: str) -> dict[str, Any]:
    plan, end = j.plan(version), time.monotonic() + wait
    handle = need(
        j.state.get("timelines", {}).get(str(version)), "BAD_ARGUMENTS", f"Plan {version} is not a timeline yet.", "Use edit_job action=apply."
    )["handle"]
    run = j.state.get("qa_run") or {}
    if run.get("version") != version:
        run = {"version": version}
    if "file" not in run:
        if "render_job" not in run:
            boxes = (
                await a.run(lambda c: overlay_boxes(c, handle, j, plan, version), write=True, on=handle, timeout=300) if overlay_slots(plan) else []
            )
            run = {"version": version, "boxes": boxes}
            j.update(qa_run=run)
            w, h = plan["target"]["width"], plan["target"]["height"]
            scale = 640 / max(w, h)
            size = {"FormatWidth": max(2, round(w * scale / 2) * 2), "FormatHeight": max(2, round(h * scale / 2) * 2)}
            out = await render_steps(
                a,
                handle,
                format="mp4",
                codec="H264",
                folder=str(j.path("renders/x").parent),
                file_name=f"proxy_v{version}_{time.strftime('%H%M%S')}",
                settings=size,
                wait_seconds=max(1.0, end - time.monotonic()),
            )
            j.update(renders=int(j.state.get("renders", 0)) + 1)  # here, because a dry run or a refused call is no render
        else:
            out = await render_steps(a, handle, job_id=run["render_job"], wait_seconds=max(1.0, end - time.monotonic()))
        run["render_job"] = out.get("job_id")
        j.update(qa_run=run)
        if not out.get("finished"):
            return {"finished": False, "now": "rendering the test file", "next": "Call edit_job action=qa again."}
        found = out.get("check") or {}
        need(
            found.get("status") in ("verified", "suspicious") and found.get("file"),
            "CALL_FAILED",
            f"The test render is not there: {found}.",
            "Run action=qa again.",
        )
        run["file"] = found["file"]
        j.update(qa_run=run)
    rows = await measure(a, j, f"v{version}", plan, Path(run["file"]), None, True, run.get("boxes"), end, model, language)
    if rows is None:
        return {"finished": False, "now": "measuring the test file", "next": "Call edit_job action=qa again."}
    j.write(
        f"qa_v{version}.json",
        {
            "version": version,
            "file": run["file"],
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "checks": rows,
            "findings": [],
            "eyes": False,
            "problems": qa.problems(rows, []),
        },
    )
    j.update(qa_run={})
    j.log("checked", version=version, failed=[r["id"] for r in rows if r["pass"] is False])
    return {"finished": True, **verdict(j), "next": "edit_job action=look: look at the pictures, then action=findings."}


async def measure(
    a: AsyncCtx,
    j: Job,
    tag: str,
    plan: dict[str, Any],
    file: Path,
    deliverable: dict[str, Any] | None,
    proxy: bool,
    boxes: Any,
    end: float,
    model: str,
    language: str,
) -> list[dict[str, Any]] | None:
    texts = transcripts(j, plan)
    heard, why = None, "the sources were not transcribed"
    if texts and briefs.planned_words(plan, texts):
        name = f"analysis/heard_{tag}_{jobstore.media_hash(file)}.json"
        heard = j.read(name)
        if heard is None:
            try:
                out = await job_step(
                    a,
                    j,
                    name,
                    lambda: a.rt.media.worker(
                        "transcribe",
                        {
                            "path": str(file),
                            "out_dir": str(j.path("analysis/x").parent),
                            "allow_download": a.config.enable_network,
                            "language": language,
                            "model": model,
                        },
                        dict,
                    ),
                    max(1.0, end - time.monotonic()),
                )
                if out is None:
                    return None
                heard = {k: v for k, v in out.items() if k not in ("finished", "job_id")}
                j.write(name, heard)
            except ResolveError as exc:
                why = exc.message[:200]
    spec = {
        "do": "checks",
        "path": str(file),
        "plan": plan,
        "brief": j.brief,
        "deliverable": deliverable,
        "proxy": proxy,
        "transcripts": texts,
        "heard": heard,
        "heard_why": why,
        "boxes": boxes,
        "scenes": scene_times(j, plan),
    }
    out = await job_step(a, j, f"measure_{tag}", lambda: own_program(a, j, spec), max(1.0, end - time.monotonic()))
    return None if out is None else list(out["checks"])


def final_guards(c: Ctx, j: Job, handle: str) -> list[dict[str, Any]]:
    """The live timeline of the job against its brief: size, frame rate (the footage's unless fps_reason), black bars, uncut length."""
    from .checks import source_facts, timeline_facts

    facts = timeline_facts(c, c.timeline(handle))
    sources, _ = source_facts(facts["clips"])
    b = briefs.full(j.brief)
    d = next((x for x in b["deliverables"] if (x["width"], x["height"]) == (facts["width"], facts["height"])), b["deliverables"][0])
    asked = float(d["fps"]) if d.get("fps_reason") else 0.0
    problems = guards.format_problems(facts, sources, width=d["width"], height=d["height"], fps=asked)
    return problems + guards.uncut_problems(facts["seconds"], b["target_seconds"], b["tolerance_seconds"])


def verdict(j: Job) -> dict[str, Any]:
    history = j.history()
    out = qa.decide(history, j.brief["limits"], j.minutes(), int(j.state.get("renders", 0)))
    if not history:
        return out
    now = history[-1]
    return {
        **out,
        "plan_version": now["version"],
        "problems": now["problems"],
        "not_checked": [r for r in now["checks"] if r["pass"] is None],
        "passed": sum(r["pass"] is True for r in now["checks"]),
        "revise_passes_done": len(history) - 1,
    }


# ------------------------------------------------------------------------------------ the final files
def for_deliverable(plan: dict[str, Any], d: dict[str, Any]) -> dict[str, Any] | None:
    """The plan for another shape (9:16, 1:1), or None if the shape is the same."""
    t = plan["target"]
    if abs(d["width"] / d["height"] - t["width"] / t["height"]) < 0.01 and abs(d["fps"] - t["fps"]) < 0.01:
        return None
    need(abs(d["fps"] - t["fps"]) < 0.01, "BAD_ARGUMENTS", f"'{d['name']}' has another frame rate than the plan.", "Make a job of its own for it.")
    out: dict[str, Any] = json.loads(json.dumps(plan))
    out["target"].update(width=d["width"], height=d["height"], timeline_name=f"{t['timeline_name']} {d['name']}")
    for c in out["clips"]:
        if c["track"]["type"] == "video":
            c["transform"] = {"Scaling": {"$const": "SCALE_FILL"}, **c.get("transform", {})}
    return out


async def final(a: AsyncCtx, j: Job, name: str, wait: float, model: str, language: str) -> dict[str, Any]:
    version, end = j.version, time.monotonic() + wait
    d = need(
        next((x for x in j.brief["deliverables"] if x["name"] == name), None),
        "NOT_FOUND",
        f"The brief has no deliverable '{name}'.",
        f"Use one of: {', '.join(x['name'] for x in j.brief['deliverables'])}.",
    )
    need(
        j.approved("final", {"version": version, "plan": j.plan()}),
        "CONFIRMATION_REQUIRED",
        "The user has not approved the final render of this version.",
        "Show the result and the open problems, then edit_job action=approve_final.",
    )
    plan = j.plan()
    other = for_deliverable(plan, d)
    key = f"final_{name}"
    run = dict(j.state.get(key) or {})
    if run.get("version") != version:
        run = {"version": version}
    if "handle" not in run:
        if other is None:
            run["handle"] = j.state["timelines"][str(version)]["handle"]
        else:
            made = await a.run(lambda c: apply(c, j, other, f"the {name} version"), write=True, timeout=600)
            need(made["verify"] == "verified", "CALL_FAILED", f"The {name} version is not as planned: {made['differences'] or made['steps_not_ok']}")
            run |= {"handle": made["timeline"]["handle"], "timeline": made["timeline"]["name"]}
        j.update(**{key: run})
    if "file" not in run:
        if "render_job" in run:
            out = await render_steps(a, run["handle"], job_id=run["render_job"], wait_seconds=max(1.0, end - time.monotonic()))
        else:
            settings = {"FormatWidth": d["width"], "FormatHeight": d["height"], **({"ExportAudio": False} if d.get("silent") else {})}
            out = await render_steps(
                a,
                run["handle"],
                format=d.get("format", "mp4"),
                codec=d.get("codec", "H264"),
                folder=str(j.path("renders/x").parent),
                file_name=f"{j.id}_{name}_v{version}_{time.strftime('%H%M%S')}".replace(" ", "-"),
                settings=settings,
                wait_seconds=max(1.0, end - time.monotonic()),
                final=True,
            )
            j.update(renders=int(j.state.get("renders", 0)) + 1)
        run["render_job"] = out.get("job_id")
        j.update(**{key: run})
        if not out.get("finished"):
            return {"finished": False, "now": f"rendering {name}", "next": "Call edit_job action=render again."}
        found = out.get("check") or {}
        need(found.get("status") in ("verified", "suspicious") and found.get("file"), "CALL_FAILED", f"The final file is not there: {found}.")
        run["file"] = found["file"]
        j.update(**{key: run})
    rows = await measure(
        a, j, f"final_{name}", other or plan, Path(run["file"]), d, False, [] if not plan.get("titles") else None, end, model, language
    )
    if rows is None:
        return {"finished": False, "now": f"checking {name}", "next": "Call edit_job action=render again."}
    # titles were measured on the timeline already; a file alone cannot show where they are
    rows = [r for r in rows if r["id"] != "overlays"]
    j.write(f"qa_final_{name}.json", {"version": version, "file": run["file"], "checks": rows, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
    failed = [r for r in rows if r["pass"] is False]
    j.log("final render", deliverable=name, file=run["file"], failed=[r["id"] for r in failed])
    path = report(j)
    return {"finished": True, "file": run["file"], "deliverable": name, "failed": failed, "not_checked": [r for r in rows if r["pass"] is None], "passed": sum(r["pass"] is True for r in rows), "report": str(path), "verify": "verified" if not [r for r in failed if r["severity"] == "high"] else "mismatch"}  # fmt: skip


def report(j: Job) -> Path:
    s, b = j.state, j.brief
    lines = [
        f"# Report: {j.id}",
        "",
        f"- Goal: {b['goal']}",
        f"- Wanted: {b['target_seconds']} s, {', '.join(d['name'] for d in b['deliverables'])}",
        f"- Time since the brief was approved: {j.minutes():.0f} minutes, {s.get('renders', 0)} renders",
        "",
    ]
    lines += ["## What the user approved", "", "| What | When | Asked | In the user's words |", "|---|---|---|---|"]
    lines += [f"| {k} | {v['time']} | {v.get('asked', '')} | {v['user_said'].replace('|', '/')} |" for k, v in s.get("approvals", {}).items()]
    lines += [
        "",
        "## Strategy",
        "",
        s.get("strategy", ""),
        "",
        "## Versions",
        "",
        "| Plan | Timeline | Checks passed | Open problems | Of these high |",
        "|---|---|---|---|---|",
    ]
    for n in range(1, j.version + 1):
        q = j.qa(n)
        name = s.get("timelines", {}).get(str(n), {}).get("name", "not built")
        lines.append(
            f"| v{n} | {name} | {sum(r['pass'] is True for r in q['checks']) if q else '-'} | {len(q['problems']) if q else '-'} | {sum(p['severity'] == 'high' for p in q['problems']) if q else '-'} |"
        )
    now = j.qa(j.version)
    lines += ["", "## Open problems of the last version", ""]
    lines += [f"- {p['severity']}: {p['what']} {p['timecode'] or ''} {p['detail']}" for p in now["problems"]] if now and now["problems"] else ["none"]
    lines += ["", "## Not checked", ""]
    lines += [f"- {r['id']}: {r['evidence']}" for r in (now or {}).get("checks", []) if r["pass"] is None] or ["none"]
    for f in sorted(j.folder.glob("qa_final_*.json")):
        q = json.loads(f.read_text(encoding="utf-8"))
        bad = [r for r in q["checks"] if r["pass"] is False]
        lines += [
            "",
            f"## Final file: {Path(q['file']).name}",
            "",
            f"{sum(r['pass'] is True for r in q['checks'])} checks passed, {len(bad)} failed.",
            *(f"- {r['id']} {r['timecode'] or ''}: {r['evidence']}" for r in bad),
        ]
    plan = j.read(f"plan_v{j.version}.json") or {"sources": [], "clips": []}
    lines += ["", "## Sources and rights", "", "| Source | Licence | Credit |", "|---|---|---|"]
    lines += [
        f"| {Path(x.get('path') or x.get('media_pool_uid', '')).name} | {x['license']['type']} | {x['license'].get('attribution') or x['license'].get('source_url') or ''} |"
        for x in plan["sources"]
    ]
    lines += [
        "",
        "## Ways used",
        "",
        *(f"- {r}" for r in sorted({f"{o['op']}: {o['route']}" for o in (editplan.operations(plan) if plan["clips"] else [])})),
    ]
    lines += [
        "",
        "## What happened",
        "",
        *(
            f"- {r['time']} {r['action']}" + "".join(f", {k}: {v}" for k, v in r.items() if k not in ("time", "action", "user_said"))
            for r in s.get("log", [])
        ),
    ]
    p = j.path("report.md")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return p


def next_step(j: Job) -> str:
    if not j.approved("brief", j.brief):
        return "brief action=approve (the user decides)"
    if not j.version:
        return "edit_job action=analyze, then action=plan"
    if not j.approved("strategy", strategy_of(j)):
        return "edit_job action=approve_strategy (the user decides)"
    if str(j.version) not in j.state.get("timelines", {}):
        return "edit_job action=apply"
    if j.qa(j.version) is None:
        return "edit_job action=qa"
    v = verdict(j)["verdict"]
    if v == "LOOK":
        return "edit_job action=look, then action=findings"
    if v == "REVISE":
        return "edit_job action=revise, then apply, qa, look, findings"
    if not j.approved("final", {"version": j.version, "plan": j.plan()}):
        return ("Tell the user the open problems. " if v == "STOP" else "") + "edit_job action=approve_final (the user decides)"
    return "edit_job action=render for each deliverable, then action=report"


@tool("core", write=True, timeout=900)
async def edit_job(
    a: AsyncCtx,
    action: Literal[
        "status",
        "analyze",
        "shots",
        "plan",
        "approve_strategy",
        "apply",
        "qa",
        "look",
        "findings",
        "critique",
        "revise",
        "approve_final",
        "render",
        "rollback",
        "report",
    ],
    job: JobArg,
    strategy: Annotated[str, Field(max_length=3000, description="plan: the idea of the edit in 4 to 8 plain sentences")] = "",
    plan: Annotated[dict[str, Any] | None, Field(description="plan, revise: a whole edit plan (see guide topic=edit-plan)")] = None,
    changes: Annotated[
        list[dict[str, Any]], Field(description="revise: [{op: set|remove|add, path: 'clips/#intro/src_out', value}] on the last plan")
    ] = [],  # noqa: B006
    snap: Annotated[bool, Field(description="plan, revise: move cuts out of words")] = True,
    findings: Annotated[
        list[dict[str, Any]],
        Field(
            description="findings: [{problem, severity: high|medium|low, timecode, fix, check: the point of the checklist it belongs to}] from looking; empty list = you looked and found nothing"
        ),
    ] = [],  # noqa: B006
    checklist: Annotated[
        list[dict[str, Any]], Field(description="findings: the checklist from action=look, each with ok true, false, or null for not checked")
    ] = [],  # noqa: B006
    shot_notes: Annotated[list[dict[str, Any]], Field(description="shots: [{source, second, what}]")] = [],  # noqa: B006
    deliverable: Annotated[str, Field(description="render: name from the brief")] = "",
    version: Annotated[int, Field(ge=0, description="rollback: plan version to go to; 0 = the one before")] = 0,
    model: Annotated[Literal["tiny", "base", "small", "medium", "large-v3"], Field(description="speech recognition")] = "small",
    language: str = "",
    cursor: int = 0,
    max_pictures: Annotated[int, Field(ge=1, le=16)] = 8,
    wait_seconds: Wait = 45,
    confirm: Confirm = False,
) -> Any:
    """Edit a whole video in steps, with checks, after brief: analyze, plan, apply (always a NEW timeline), qa (test render and measured
    checks), look, findings, revise (at most three times), render. status tells the next step. The user approves the strategy and the final
    render. Never edit the timeline by hand in between: change the plan."""
    j = jobstore.get(a.config, job)
    if action == "status":
        return {
            "job": j.id,
            "folder": str(j.folder),
            "plan_version": j.version,
            "approvals": sorted(j.state.get("approvals", {})),
            "timelines": j.state.get("timelines", {}),
            **verdict(j),
            "next": next_step(j),
        }
    if action == "report":
        return {"report": str(report(j)), "text": (j.folder / "report.md").read_text(encoding="utf-8")[:20000]}
    need(
        j.approved("brief", j.brief),
        "CONFIRMATION_REQUIRED",
        "The user has not approved this brief.",
        "Show it to the user, then brief action=approve.",
    )
    if action == "analyze":
        return await analyze(a, j, model, language, wait_seconds)
    if action == "shots":
        return await shots(a, j, shot_notes, cursor, max_pictures)
    if action == "plan":
        missing(plan=plan, strategy=strategy)
        out = keep_plan(j, plan or {}, snap, True, strategy)
        if out["kept"]:
            out["strategy"] = strategy
            out["next"] = "Show strategy and plan (in_words) to the user. Then action=approve_strategy: the server asks the user itself."
        return out
    if action == "approve_strategy":
        need(j.version, "BAD_ARGUMENTS", "There is no plan yet.", "Use action=plan.")
        words, how = await decision(a, "The strategy of this edit", {"strategy": j.state.get("strategy"), "plan": editplan.explain(j.plan())})
        j.approve("strategy", strategy_of(j), words, how)
        return {"approved": True, "verify": "verified" if j.approved("strategy", strategy_of(j)) else "mismatch", "next": "edit_job action=apply"}
    if action == "rollback":
        target = version or max((int(n) for n in j.state.get("timelines", {}) if int(n) < j.version), default=0)
        row = need(j.state.get("timelines", {}).get(str(target)), "NOT_FOUND", f"There is no timeline of plan {target}.")

        def back(c: Ctx) -> dict[str, Any]:
            c.changing("open an earlier version of the edit", timeline=row["name"])
            c.open_timeline(c._pin(row["handle"]))
            return {"open_timeline": row["name"]}

        done = await a.run(back, write=True)
        plan_then = j.plan(target)
        j.write(f"plan_v{j.version + 1}.json", plan_then)
        j.update(plan_version=j.version + 1, timelines={**j.state["timelines"], str(j.version + 1): row})
        j.log("rolled back", to=target)
        return {**done, "plan_version": j.version, "same_as": target, "verify": "verified", "next": "edit_job action=qa"}
    need(
        j.approved("strategy", strategy_of(j)),
        "CONFIRMATION_REQUIRED",
        "The user has not approved this strategy.",
        "Show it to the user, then action=approve_strategy.",
    )
    if action == "apply":
        current = j.version
        need(
            str(current) not in j.state.get("timelines", {}),
            "BAD_ARGUMENTS",
            f"Plan {current} is a timeline already.",
            "Use action=qa, or action=revise for a new version.",
        )
        made = await a.run(lambda c: apply(c, j, j.plan(), f"plan {current}"), write=True, timeout=600)
        j.update(timelines={**j.state.get("timelines", {}), str(current): made["timeline"]})
        j.log("applied", version=current, timeline=made["timeline"]["name"], verify=made["verify"])
        return {
            "plan_version": current,
            **made,
            "next": "edit_job action=qa"
            if made["verify"] == "verified"
            else "Read differences and steps_not_ok; correct the plan with action=revise.",
        }
    if action == "qa":
        return await check(a, j, j.version, wait_seconds, model, language)
    if action == "look":
        row = need(j.state.get("timelines", {}).get(str(j.version)), "BAD_ARGUMENTS", "This plan is not a timeline yet.", "Use action=apply.")
        pic = await review(a, "frames", timeline=row["handle"], max_pictures=max_pictures, cursor=cursor)
        lists = checklists()
        pic["checklist"] = [{"check": x, "ok": None} for x in [*lists["all"], *lists[j.brief["video_type"]]]]
        pic["look_with"] = await a.run(lambda c: eyes_for(c, row["handle"], j.brief))
        pic["next"] = (
            "Be strict. Look with every call in look_with (one picture each), then judge against the rubric (guide topic='motion-rubric'). Name every "
            "problem with its timecode and the evidence id of the picture that shows it. Then action=findings with findings and the checklist."
        )
        return pic
    if action in ("findings", "critique"):
        q = need(j.qa(j.version), "BAD_ARGUMENTS", "This version was not checked yet.", "Use action=qa first.")
        if action == "findings":
            need(
                checklist,
                "BAD_ARGUMENTS",
                "The checklist is missing.",
                "Answer every point of the checklist from action=look; ok null means not checked.",
            )
            bad = [
                {"problem": str(x.get("check")), "severity": "medium", "timecode": x.get("timecode"), "fix": ""}
                for x in checklist
                if x.get("ok") is False and not any(x.get("check") == f.get("check") or x.get("check") in str(f.get("problem")) for f in findings)
            ]
            unproved = [f.get("problem") for f in findings if f.get("severity") in ("high", "medium") and not f.get("evidence")]
            for f in findings:
                need(
                    f.get("problem") and f.get("severity") in ("high", "medium", "low"),
                    "BAD_ARGUMENTS",
                    "Each finding needs problem and severity (high, medium, low).",
                )
                try:
                    qa.second_of(f.get("timecode"))
                except ValueError as exc:
                    raise ResolveError("BAD_ARGUMENTS", f"'{f.get('timecode')}' is not a time.", "Write it as 00:00:12.500.") from exc
            q |= {"findings": [*findings, *bad], "checklist": checklist, "eyes": True}
            q["problems"] = qa.problems(q["checks"], q["findings"])
            j.write(f"qa_v{j.version}.json", q)
            j.log("looked at", version=j.version, findings=len(q["findings"]), not_checked=sum(x.get("ok") is None for x in checklist))
            out = {**verdict(j), "next": next_step(j)}
            if unproved:
                out["note"] = (
                    f"{len(unproved)} findings name no picture. Next time add the evidence id of the picture (preview_animation, cut_review, ...)."
                )
            return out
        row = j.state["timelines"][str(j.version)]
        fps = float(j.plan()["target"]["fps"])
        marks = [
            {
                "frame": round(qa.second_of(p["timecode"]) * fps),
                "problem": f"{p['what']}: {p['detail']}"[:190],
                "severity": p["severity"],
                "fix": p["fix_hint"],
            }
            for p in q["problems"][:40]
        ]
        need(marks, "BAD_ARGUMENTS", "There are no problems to mark.")

        def mark(c: Ctx) -> dict[str, Any]:
            tl = c._pin(row["handle"])
            c.changing("put the problems on the timeline as markers", markers=len(marks))
            taken = {int(float(k)) for k in c.api(tl, "Timeline.GetMarkers") or {}}
            done = 0
            for n, f in enumerate(marks):
                frame = f["frame"]
                while frame in taken:
                    frame += 1
                taken.add(frame)
                color = {"high": "Red", "medium": "Yellow"}.get(f["severity"], "Cyan")
                done += bool(
                    c.api(
                        tl,
                        "Timeline.AddMarker",
                        frame,
                        color,
                        "Review",
                        f["problem"],
                        1,
                        json.dumps({"review": True, "n": n, "fix": f["fix"]}),
                        allow_false=True,
                    )
                )
            return {"markers": done, "verify": "verified" if done == len(marks) else "mismatch"}

        return {**await a.run(mark, write=True, on=row["handle"]), **verdict(j), "top": q["problems"][:5]}
    if action == "revise":
        v = verdict(j)
        need(
            v["verdict"] == "REVISE",
            "BAD_ARGUMENTS",
            f"Nothing to revise now: {v['verdict']}. {v['why']}",
            "STOP: give the user the honest list of what is left. LOOK: use action=look. PASS: action=approve_final.",
        )
        need(changes or plan, "BAD_ARGUMENTS", "revise needs changes or a whole plan.")
        return keep_plan(j, plan or jobstore.patch(j.plan(), changes), snap, False) | {"next": "edit_job action=apply, then qa, look, findings"}
    content = {"version": j.version, "plan": j.plan()}
    if action == "approve_final":
        v = verdict(j)
        need(
            v["verdict"] in ("PASS", "STOP"), "BAD_ARGUMENTS", f"Not ready for the final render: {v['verdict']}. {v['why']}", f"Next: {next_step(j)}."
        )
        row = j.state.get("timelines", {}).get(str(j.version))
        if row:  # 0.2: never "done" with the wrong size or frame rate, black bars, or a timeline that is not cut yet
            blocked = await a.run(lambda c: final_guards(c, j, row["handle"]))
            if blocked:
                guards.refuse("The edit cannot be called done yet", problems=blocked)
        unseen = [x["check"] for x in (j.qa(j.version) or {}).get("checklist", []) if x.get("ok") is None]
        words, how = await decision(
            a,
            "The final render of this edit",
            {"verdict": v["verdict"], "why": v["why"], "open_problems": v["problems"], "not_checked": [*v["not_checked"], *unseen]},
        )
        j.approve("final", content, words, how)
        return {
            "approved": True,
            "verify": "verified" if j.approved("final", content) else "mismatch",
            "open_problems": v["problems"],
            "next": "edit_job action=render deliverable=...",
        }
    missing(deliverable=deliverable)
    return await final(a, j, deliverable, wait_seconds, model, language)
