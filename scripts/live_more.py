"""Third part of the live test: the tools that integration_test.py, live_pro.py and live_rest.py do not reach, so that self_test tries
every tool of the registry. Used by integration_test.py after live_rest.

Everything happens in new RSMCP timelines and bins of the test project, and in files under the outputs folder named RSMCP_selftest.
Tools that install, upload or would stop the run are proven by their dry run (a plan, nothing changed); the rest really run.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

# Not run by this part, and why; integration_test adds them to the report's list.
MORE_ON_PURPOSE = {
    "stop_all": "the kill switch would stop every change of this run (unit-tested)",
    "resolve_app": "restarts or starts Resolve; the run must not take Resolve away from the person (unit-tested)",
    "self_test": "it is this test",
    "confirm_selftest": "needs the code the person reads from the screen",
    "certify": "a certification run is its own long job (status is read)",
}


def answered(d: dict[str, Any]) -> bool:
    return bool(d.get("ok"))


async def more(run: Any) -> None:
    out, stamp = run.out, time.strftime("%H%M%S")
    settings = await run.call("get_project_settings", contains="timelineFrameRate")
    fps = str((settings.get("settings") or {}).get("timelineFrameRate") or "24").split(" ")[0]
    clip = out / f"rsmcp_more_{fps.replace('.', '_')}.mov"
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg and not clip.is_file():  # the project's own frame rate: cuts across rates are refused on purpose
        src = ["-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate={fps}:duration=10", "-f", "lavfi", "-i", "sine=frequency=440:duration=10"]
        subprocess.run([ffmpeg, "-y", "-v", "error", *src, "-c:v", "prores_ks", "-c:a", "pcm_s16le", str(clip)], check=True, timeout=120)
    if not clip.is_file():
        print("ffmpeg was not found, so the third part cannot make its clip")
        return

    async def t(label: str, tool: str, check: Any = None, /, **args: Any) -> dict[str, Any]:
        return await run.test(label, tool, check, **args)

    async def plan_only(label: str, tool: str, **args: Any) -> dict[str, Any]:
        """The dry run must answer with a plan and a token; nothing is changed (installs, macros in the person's folders)."""
        t0 = time.perf_counter()
        if run.timeline and tool in run.needs_timeline and "timeline" not in args:
            args["timeline"] = run.timeline
        try:
            data = await run.raw(tool, **args)
            inner = data.get("result") or {}
            # a plan with a token, or (programs and models) nothing done and the package manager named as the next step
            ok = bool(data.get("ok")) and bool(data.get("confirm_token") or inner.get("plan") or (inner.get("done") is False and inner.get("next")))
            code = (data.get("error") or {}).get("code")
            result = "PASS" if ok else "N/A" if code in ("DEPENDENCY_MISSING", "NOT_SUPPORTED_IN_THIS_VERSION") else "FAIL"
            why = "" if ok else json.dumps(data.get("error") or data, default=str, ensure_ascii=False)[:300]
        except Exception as exc:  # noqa: BLE001
            result, why = "ERROR", f"{type(exc).__name__}: {exc}"
        run.results.append(
            {"test": f"{label} (plan only)", "tool": tool, "result": result, "verify": "", "ms": round((time.perf_counter() - t0) * 1000), "why": why}
        )
        print(f"{result:5} {label} (plan only)" + (f"  {why}" if why else ""))
        return {}

    async def refused(label: str, tool: str, code: str, /, **args: Any) -> None:
        """The server must say no, with exactly this code (a rule that protects the person, or a missing precondition)."""
        await run.test(label, tool, None, **args)
        last = run.results[-1]
        last["result"] = "PASS" if code in last["why"] else "FAIL"
        print(f"{last['result']:5} ^ being refused with {code} is what this test wants")

    # ------------------------------------------------------------ the server itself (no Resolve needed)
    await t("start here", "start_here")
    await t("client check", "client_diag")
    await t("routes: all", "routes")
    await t("routes: one feature", "routes", feature="edit.blade")
    await t("read a feature", "perform_read", feature="edit.blade")
    await t("learn: pages", "learn")
    await t("learn: the contract", "learn", topic="contract")
    await t("course: syllabus", "course", action="syllabus")
    await refused("certify: no run yet", "certify", "NOT_FOUND", action="status")
    await t("techniques: list", "techniques", action="list", include_unsigned=True)
    await t("memory: note", "memory", action="note", scope="project", key="rsmcp_selftest", text="written by the self-test")
    await t("memory: read", "memory", lambda d: "rsmcp_selftest" in json.dumps(d), action="read", scope="project")
    await t("memory: forget", "memory", action="forget", scope="project", key="rsmcp_selftest")
    for action in ("checklist", "limits"):
        await t(f"handover: {action}", "handover", action=action)
    await t("helpers: list", "helpers", action="list")
    await t("approvals: list", "approvals", action="list")
    await t("audit: recent", "audit", action="recent", limit=5)
    await t("jobs: list", "jobs", action="list")
    await t("jobs: recent", "jobs", action="recent")
    await t("workbench: status", "workbench_status")
    await t("outside catalog: find", "acquire_find", query="lut", limit=3)
    await t("outside catalog: status", "acquire_status", action="list")
    await t("packages: list", "packages", action="list")
    await t("vision: title box", "vision_title_bbox", text="RSMCP self test", font_family="Arial", font_size_px=96)
    await t("vision: self-test", "vision_selftest", size="s")
    await t("edit file: schema", "edit_file", action="schema")
    await t("brief: schema", "brief", action="schema")
    await t("brief: list", "brief", action="list")
    await t("font: check", "install_font", action="check", family="Arial")

    # ------------------------------------------------------------ files in the outputs folder
    roots = await run.call("files", action="roots")
    outputs = next((Path(r["path"]) for r in roots.get("roots", []) if r.get("root") == "outputs" and r.get("path")), None)
    mine = f"RSMCP_selftest_{stamp}"
    if outputs:
        media = outputs / mine
        media.mkdir(parents=True, exist_ok=True)
        shutil.copy2(clip, media / "rsmcp_test.mov")
        await t("files: list", "files", lambda d: d.get("items") or d.get("entries") or d.get("files"), action="list", path=f"outputs:{mine}")
        await t("files: info", "files", action="info", path=f"outputs:{mine}/rsmcp_test.mov")
        await t("files: probe", "files", action="probe", path=f"outputs:{mine}/rsmcp_test.mov")
        await t("files: tree", "files", action="tree", path=f"outputs:{mine}", depth=1)
        await t("files: write", "files_change", action="write_text", path=f"outputs:{mine}/note.txt", text="RSMCP self test")
        await t("files: read", "files", lambda d: "RSMCP" in json.dumps(d), action="read_text", path=f"outputs:{mine}/note.txt")
        await t("files: copy", "files_change", action="copy", path=f"outputs:{mine}/note.txt", to=f"outputs:{mine}/note2.txt")
        await t("files: rename", "files_change", action="rename", path=f"outputs:{mine}/note2.txt", to="note3.txt")
        await t("files: folder", "files_change", action="mkdir", path=f"outputs:{mine}/sub")
        await t("files: move", "files_change", action="move", path=f"outputs:{mine}/note3.txt", to=f"outputs:{mine}/sub/note3.txt")
        await t("files: trash", "files_change", action="trash", path=f"outputs:{mine}/sub/note3.txt")
        job = await t("media recipe: 48 kHz sound", "media_tool", recipe="extract_audio_wav48k", params={"in": f"outputs:{mine}/rsmcp_test.mov"})
        job_id = (job.get("job") or {}).get("id", "")
        if job_id:
            await t("jobs: wait", "jobs", action="wait", job=job_id, seconds=20)
            await t("jobs: log", "jobs", action="log", job=job_id, lines=10)
            await t("jobs: cancel", "jobs", action="cancel", job=job_id)
        await t("deliver: report", "deliver", action="report", file=f"outputs:{mine}/rsmcp_test.mov")
        await t("deliver: checksum", "deliver", action="checksum", file=f"outputs:{mine}/rsmcp_test.mov")
        await t("deliver: still", "deliver", action="still", file=f"outputs:{mine}/rsmcp_test.mov", at_s=1)
        look = await t("footage: understand", "understand_footage", action="start", folder=f"outputs:{mine}", name=mine, max_files=5)
        look_id = (look.get("job") or {}).get("id", "")
        if look_id:
            for _ in range(6):  # the analysis runs in the background worker; at most 2 minutes here
                state = await t("footage: status", "understand_footage", action="status", job=look_id)
                if (state.get("job") or {}).get("state") in ("succeeded", "failed", "cancelled"):
                    break
                await run.call("jobs", action="wait", job=look_id, seconds=20)
            final = (state.get("job") or {}).get("state")
            if final in ("queued", "waiting_resources"):  # the worker starts a job only with its memory + 2 GB spare: by design
                run.results.append({"test": "footage analysis ran", "tool": "understand_footage", "result": "N/A", "verify": "", "ms": 0,
                                    "why": "waited for free memory the whole time (job + 2 GB spare); Resolve holds most of it"})  # fmt: skip
                await run.call("jobs", action="cancel", job=look_id)
                run.results.append({"test": "plan an edit (needs the analysis)", "tool": "plan_edit", "result": "N/A", "verify": "", "ms": 0,
                                    "why": "the footage analysis it reads never ran (waiting for memory)"})  # fmt: skip
            if final == "succeeded":
                await t("footage: report", "understand_footage", action="report", name=mine)
                await t("plan an edit", "plan_edit", footage=mine, goal="A 10 second test cut", depth="quick", target_seconds=10)
        await t("transcribe (needs Whisper)", "transcribe", input=f"outputs:{mine}/rsmcp_test.mov", quality="fast")
    await t("master the sound", "master_audio", source=str(clip), wait_seconds=40)
    await t(
        "retime (outside Resolve)",
        "retime_media",
        source=str(clip),
        parts=[{"start": 0, "end": 2, "speed": 1}, {"start": 2, "end": 4, "speed": 0.5}],
        wait_seconds=40,
    )
    await t(
        "outside render: title picture",
        "external_render",
        engine="pil",
        slot=f"rsmcp_{stamp}",
        spec={"kind": "title", "text": "RSMCP", "width": 640, "height": 360, "fps": 24, "duration": 1},
        wait_seconds=40,
    )
    await refused("generate: a voice not licensed for commercial use", "generate_asset", "LICENSE_BLOCKED", engine="piper-lessac", prompt="RSMCP")

    # ------------------------------------------------------------ plans only: installs and the person's own folders
    found = await run.call("acquire_find", limit=20)
    rows = [x for x in found.get("items", []) if x.get("id")]
    first = next((x["id"] for x in rows if x.get("category") != "program"), rows[0]["id"] if rows else "")
    if first:
        await plan_only("outside item: install", "acquire_install", item=first)
        await plan_only("outside item: remove", "acquire_uninstall", item=first)
    cube = out / "rsmcp_identity.cube"
    cube.write_text("LUT_3D_SIZE 2\n" + "".join(f"{r} {g} {b}\n" for b in (0, 1) for g in (0, 1) for r in (0, 1)), encoding="utf-8")
    await plan_only("install a LUT", "install_lut", path=str(cube))
    await refused("install a font: the network is off", "install_font", "FEATURE_DISABLED", family="Roboto")

    # ------------------------------------------------------------ a timeline of its own
    await t("bin", "manage_media", action="create_bin", name=f"RSMCP more {stamp}", target="root")
    got = await t("import", "import_media", lambda d: d["count"] >= 1, paths=[str(clip)], folder=f"RSMCP more {stamp}")
    movie = next((x["handle"] for x in got.get("imported", []) if "handle" in x), "")
    if not movie:
        return
    made = await t(
        "timeline with four clips",
        "append_clips",
        new_timeline=f"RSMCP more {stamp}",
        clips=[{"clip": movie, "in_frame": n * 48, "out_frame": n * 48 + 48} for n in range(4)],
    )
    if not made.get("timeline"):
        return
    run.timeline = made["timeline"]["handle"]
    await t("gather clips", "gather_clips", where={"Type": "Video"}, target=f"RSMCP gathered {stamp}")
    await t("asset credits", "asset_credits", action="list")
    await t("guards", "check_guards", width=1920, height=1080, fps=24)
    await t("scopes", "scopes", at="24")
    await t("sound picture", "audio_view")
    await t("look at a cut", "cut_review", cut=1)
    await t("compare with itself", "compare", reference=run.timeline, at="24")
    await t("rubric", "critique_edit", timeline=run.timeline, action="rubric")
    await t("critique", "critique_edit", timeline=run.timeline)
    await t("quality gate (quick)", "quality_gate", timeline=run.timeline, depth="quick")

    # cuts made of other calls
    await t("split", "timeline_edit", lambda d: d.get("verify") == "verified", action="split", frame=24)
    await t("insert", "timeline_edit", action="insert", frame=48, clip=movie, in_frame=0, out_frame=12)
    await t("overwrite", "timeline_edit", action="overwrite", frame=12, clip=movie, in_frame=0, out_frame=6, media="video")
    tl = await run.call("get_timeline")
    first_item = tl["tracks"]["video"][0]["items"][0]["handle"]
    await t("ripple trim", "timeline_edit", action="ripple_trim", item=first_item, by=2)
    await t("perform: close gaps", "perform", operation="close_gaps")
    await t("timeline marks", "manage_timeline", action="set_marks", mark_in=0, mark_out=20)
    await t("perform: marks to marker", "perform", operation="marks_to_marker")
    await t("perform: split", "perform", operation="split", frame=60)
    now = await run.call("get_timeline")
    lane = sorted(now["tracks"]["video"][0]["items"], key=lambda x: x["start"])
    cut = next((a["end"] for a, b in zip(lane, lane[1:]) if a["end"] == b["start"]), None)
    if cut is not None:
        await t("perform write: roll", "perform_write", feature="edit.roll", args={"frame": int(cut - now["start_frame"]), "by": 2}, max_rung="api")

    # titles and Fusion
    title = await t("title", "place_title", lambda d: d.get("comp"), text="RSMCP self test", duration_frames=48, proof=False)
    comp, item = title.get("comp", ""), (title.get("item") or {}).get("handle", "")
    text_tool = next((n for n, kind in (title.get("tools") or {}).items() if kind == "TextPlus"), "Template")
    if comp:
        await t("several values", "bulk_set", comp=comp, values={text_tool: {"Size": 0.07}})  # before keys: then the keys win
        await t("animate: fade in", "animate", comp=comp, preset="fade_in", duration=12)
        await t("keys", "set_keys", comp=comp, tool_name=text_tool, input_id="Size", keys=[[0, 0.05], [12, 0.08]])
        await t("modifier", "add_modifier", comp=comp, tool_name=text_tool, input_id="Center", modifier="Perturb Point", settings={"Strength": 0.05})
        await t("copy a node", "duplicate_tool", comp=comp, tool_name=text_tool, new_name="RSMCPCopy")
        await t("tidy nodes", "node_layout", comp=comp)
        await t("comp as a spec", "fusion_export_spec", comp=comp)
        await t("build nodes", "fusion_build", comp=comp, spec={"nodes": [{"name": "RSMCPXF", "type": "Transform"}]})
        await t("update nodes", "fusion_update", comp=comp, spec={"nodes": [{"name": "RSMCPXF", "inputs": {"Angle": 5}}]})
        await t("recipe A", "run_recipe", recipe="a", comp=comp)
        await t("Fusion call", "fusion_call", method="GetControlPageNames", tool_name=text_tool, comp=comp)
        await refused("Fusion call: not on the allowed list", "fusion_call", "FEATURE_DISABLED", method="GetAttrs", tool_name=text_tool, comp=comp)
        await t("Fusion actions: list", "fusion_action", op="list", query="undo")
        await t("audit the motion", "audit_motion", target=comp)
        await t("preview the motion", "preview_animation", target=comp, n=6)
        await t("safe zone", "safe_zone", target=comp, platform="reels")
        await plan_only("save a macro", "save_macro", comp=comp, name=f"RSMCP macro {stamp}", install_as="Titles")
    square = [[-0.1, 0.1], [0.1, 0.1], [0.1, -0.1], [-0.1, -0.1]]
    if item:  # a title has no footage: tracking a made picture ended Resolve once, so the tool must refuse it
        await refused("planar track on a title", "planar_track", "BAD_ARGUMENTS", item=item, pattern=square)

    # colour from files and the grade library
    clips = [x["handle"] for x in (await run.call("get_timeline"))["tracks"]["video"][0]["items"]]
    if clips:
        await t("Fusion composition on the footage clip", "fusion_comps", action="add", item=clips[0])
        await t("planar track on footage", "planar_track", item=clips[0], pattern=square, wait_seconds=20)
        await t("LUT from a file", "file_apply", path=str(cube), item=clips[0])
        await t("grade library: list", "grade_library", action="list")
        await t("grade library: build", "grade_library", action="build", item=clips[0])
        drx = Path.home() / "AppData" / "Local" / "resolve-studio-mcp" / "grades" / "rsmcp_warm.drx"
        if drx.is_file():
            await t("DRX, checked", "apply_drx_safe", drx_path=str(drx), item=clips[0])
        await plan_only("render in place", "render_in_place", item=clips[0])

    # work session, edit files, briefs and jobs
    session = await t("work session: begin", "begin_work_session", timelines=[run.timeline], scope="variant")
    if session.get("session"):
        await t("work session: end", "end_work_session", session=session["session"])
    else:  # starting one waits for the person's yes; ending an unknown one must be refused
        await run.test("work session: end an unknown one", "end_work_session", None, session="ws-unknown")
        last = run.results[-1]
        last["result"] = "PASS" if last["result"] == "FAIL" and "SESSION" in last["why"].upper() else last["result"]
    await t("edit file: export", "edit_file", action="export", timeline=run.timeline)
    job = f"rsmcp_{stamp}"
    brief = {"goal": "A 10 second test", "video_type": "shortform", "target_seconds": 10, "sources": [movie],
             "deliverables": [{"name": "reel", "width": 1080, "height": 1920, "fps": 24}]}  # fmt: skip
    await t("brief: create", "brief", action="create", name=job, brief=brief)
    await t("edit job: status", "edit_job", action="status", job=job)
    preview = await t("preview render", "start_preview_render", first=0, last=24)
    if preview.get("job_id"):
        await t("watch the preview render", "watch_render", job_id=preview["job_id"], n=4, wait_seconds=40)
