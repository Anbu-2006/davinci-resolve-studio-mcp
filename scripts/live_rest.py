"""Second part of the live test: the tools that the first part does not reach. Used by integration_test.py.

Everything happens in new timelines and bins named 'RSMCP ...' inside MCP_TEST. What could touch anything else is in ON_PURPOSE.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

# Not run by this script, and why. The report shows this list.
ON_PURPOSE = {
    "cloud_watch": "sends a preview to Google Gemini: needs the person's own key, ALLOW_CLOUD_UPLOAD and their agreement",
    "vision_capture_viewport": "needs Resolve as the front window; the test never brings it to the front",
    "render_alpha_overlay": "needs HyperFrames, Remotion, Manim or Blender installed (live_pro reports N/A when missing)",
    "cloud_projects": "would change projects in the Blackmagic Cloud",
    "generate_speech": "needs a voice package that is downloaded first",
    "render_overlay": "needs HyperFrames and --screen",
    "install_fusion_template": "writes into your own template folder; only with --screen, and the file is removed again",
    "run_fusion_script": "free scripts are off; only with --screen",
    "keyboard_command": "key presses are off; only with --screen",
    "start_resolve": "only with --network",
    "fetch_media": "the network is off; only with --network",
    "stock": "the network is off; only with --network",
}


def ok(d: dict[str, Any]) -> bool:
    """A change counts only if it was read back, or cannot be read back."""
    return d.get("verification") in (None, "verified", "unverifiable")


def make(out: Path, name: str, *args: str) -> Path | None:
    exe, path = shutil.which("ffmpeg"), out / name
    if exe and not path.is_file():
        subprocess.run([exe, "-y", "-v", "error", *args, str(path)], check=True, timeout=120, stdin=subprocess.DEVNULL)
    return path if path.is_file() else None


async def rest(run: Any) -> None:
    out, stamp = run.out, time.strftime("%H%M%S")
    clip = out / "rsmcp_test.mov"
    still = make(out, "rsmcp_still.png", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=1", "-frames:v", "1")
    tone = make(out, "rsmcp_mono_tone.wav", "-f", "lavfi", "-i", "sine=frequency=330:duration=6:sample_rate=48000", "-ac", "1")
    beat = make(out, "rsmcp_mono_beat.wav", "-f", "lavfi", "-i", "sine=frequency=110:duration=6:sample_rate=48000", "-ac", "1")
    if not (clip.is_file() and still and tone and beat):
        print("ffmpeg was not found, so the second part could not make its test files")
        return

    async def t(label: str, tool: str, check: Any = ok, /, **args: Any) -> dict[str, Any]:
        return await run.test(label, tool, check, **args)

    def wanted(text: str) -> None:
        """The last test wants to be refused with this text."""
        last = run.results[-1]
        last["result"] = "PASS" if last["result"] == "FAIL" and text in last["why"] else "FAIL"
        print(f"{last['result']:5} ^ being refused is what this test wants")

    # ------------------------------------------------------------ look only
    page = (await run.call("get_page")).get("page") or "edit"
    for p in ("media", "cut", "edit", "fusion", "color", "fairlight", "deliver"):
        await t(f"open page {p}", "open_page", None, page=p)
    await t("open page before", "open_page", None, page=page)
    await t("API: list", "api_describe", None)
    await t("API: one class", "api_describe", None, object="Timeline")
    await t("API: one method", "api_describe", None, object="Timeline.AddMarker")
    await t("Fusion tools: search", "fusion_tools", None, query="blur")
    await t("Fusion tools: one", "fusion_tools", None, tool_id="TextPlus")
    await t("system version", "resolve_system", None, action="version")
    await t("extras: list", "extras_packages", None, action="list")
    await t("copy status", "clone_media", None, action="status")
    await t("keyframe mode: read", "keyframe_mode", None)
    for kind in ("layout", "keyboard", "preferences", "burn_in", "render", "project_settings"):
        await t(f"presets: list {kind}", "presets", None, kind=kind, action="list")
    for job in ("transcribe", "slate", "scene_cuts", "smart_reframe", "subtitles"):
        await t(f"job status {job}", "async_jobs", None, job=job)
    await t("load a toolset", "activate_toolset", None, toolset="color")

    # ------------------------------------------------------------ own material
    await t("bin", "manage_media", action="create_bin", name=f"RSMCP rest {stamp}", target="root")
    got = await t(
        "import four files",
        "import_media",
        lambda d: d["count"] == 4,
        paths=[str(clip), str(still), str(tone), str(beat)],
        folder=f"RSMCP rest {stamp}",
    )
    by_name = {x.get("name"): x["handle"] for x in got.get("imported", []) if "handle" in x}
    movie, picture, sound, music = (by_name.get(x.name) for x in (clip, still, tone, beat))
    if not movie:
        return
    await t("clip details", "get_clip", None, clip=movie, include=["properties", "metadata", "markers", "marks", "flags", "audio_mapping"])
    await t("clip markers", "get_markers", None, target=movie)
    made = await t(
        "timeline with four clips",
        "append_clips",
        new_timeline=f"RSMCP rest {stamp}",
        clips=[{"clip": movie, "in_frame": n * 48, "out_frame": n * 48 + 48} for n in range(4)],
    )
    if not made.get("timeline"):
        return
    run.timeline = made["timeline"]["handle"]
    tl = await run.call("get_timeline")
    items = [x["handle"] for x in tl["tracks"]["video"][0]["items"]]
    sounds = [x["handle"] for x in (tl["tracks"].get("audio") or [{}])[0].get("items", [])]
    a, b, c, d = items[:4]
    await t("read four clips", "get_timeline", lambda x: len(x["tracks"]["video"][0]["items"]) == 4)

    # ------------------------------------------------------------ project and timeline
    settings = await run.call("get_project_settings", contains="timelineResolutionWidth")
    width = str((settings.get("settings") or {}).get("timelineResolutionWidth") or "1920")
    await t("project setting, same value", "set_project_settings", settings={"timelineResolutionWidth": width})
    mode = (await run.call("keyframe_mode")).get("mode")
    if mode in ("all", "color", "sizing"):
        await t("keyframe mode, same value", "keyframe_mode", mode=mode)
    for action, kw in {
        "rename": {"name": f"RSMCP rest2 {stamp}"},
        "disable": {},
        "enable": {},
        "set_marks": {"mark_in": 0, "mark_out": 20},
        "clear_marks": {},
        "duplicate": {"name": f"RSMCP copy {stamp}"},
        "switch": {},
    }.items():
        await t(f"timeline {action}", "manage_timeline", action=action, **kw)
    await t("timeline create", "manage_timeline", action="create", name=f"RSMCP new {stamp}")
    await t("playhead read", "playhead", None)
    await t("playhead move", "playhead", lambda x: x["moved"], timecode="01:00:01:00")
    for action, kw in {"add": {"name": "RSMCP"}, "rename": {"index": 2, "name": "RSMCP 2"}, "lock": {"index": 2}, "unlock": {"index": 2}}.items():
        await t(f"track {action}", "manage_tracks", action=action, track_type="video", **kw)
    for action in ("disable", "enable", "delete"):
        await t(f"track {action}", "manage_tracks", action=action, track_type="video", index=2)

    # ------------------------------------------------------------ clips on the timeline
    every = ["properties", "timing", "speed", "fades", "effects", "flags", "takes", "audio", "cache", "linked"]
    await t("clip on the timeline", "get_item", None, item=a, include=every)
    await t("unlink", "arrange_items", action="unlink", items=[a, *sounds[:1]])
    await t("link", "arrange_items", action="link", items=[a, *sounds[:1]])
    await t("add take", "arrange_items", action="add_take", items=[b], clip=movie, in_frame=0, out_frame=48)
    await t("select take", "arrange_items", action="select_take", items=[b], take=1)
    await t("finalize take", "arrange_items", action="finalize_take", items=[b])
    copied = {"opacity": True, "colorCorrection": True}
    await t("copy attributes", "arrange_items", action="copy_attributes", items=[a], targets=[b], options=copied)
    await t("compound clip", "arrange_items", action="compound_clip", items=[c], name=f"RSMCP compound {stamp}")
    await t("Fusion clip", "arrange_items", action="fusion_clip", items=[d])
    await t("delete gaps", "arrange_items", action="delete_gaps", items=[])
    await t("batch reads", "batch", None, calls=[{"object_path": "timeline", "method": "GetName"}])
    await t("call", "call", None, object_path="timeline", method="GetStartFrame")

    # ------------------------------------------------------------ color
    await t("grade: read", "get_grade", None, item=a)
    await t("grade: timeline", "get_grade", None, scope="timeline")
    for action in ("list", "add", "load"):
        await t(f"grade version {action}", "grade_versions", action=action, item=a, name="RSMCP v" if action != "list" else "")
    await t("grade version rename", "grade_versions", action="rename", item=a, name="RSMCP v", new_name="RSMCP w")
    await t("grade version back", "grade_versions", action="load", item=a, name="Version 1")
    await t("grade version delete", "grade_versions", action="delete", item=a, name="RSMCP w")
    for action in ("auto_color", "auto_color_off", "auto_color_on", "clear_auto_color", "reset_node_colors", "reset"):
        await t(f"grade {action}", "apply_grade", action=action, item=a)
    await t("grade copy is refused first", "apply_grade", None, action="copy", item=a, targets=[b])
    wanted("TRAP")
    await t("LUTs: list", "luts", None, action="list")
    await t("LUTs: refresh", "luts", action="refresh")
    await t("LUT from grade", "luts", None, action="export_from_grade", item=a, path=str(out / f"g{stamp}.cube"), size="17")
    await t("grab still", "grab_still", None)
    await t("clip thumbnail", "clip_thumbnail", None)
    await t("stabilize", "enhance_clips", None, op="stabilize", items=[a], wait_seconds=40)

    # ------------------------------------------------------------ Fusion and sound
    await t("Fusion: read", "get_fusion", None, item=a)
    await t("sound: read", "get_audio", None)
    if sounds:
        await t("sound: measure", "measure_audio", None, item=sounds[0])
        await t("sound: normalize", "edit_audio", action="normalize", items=[sounds[0]], target_level=-6.0)
        await t("sound: voice isolation", "edit_audio", action="voice_isolation", items=[sounds[0]], enabled=True, amount=40)
    if sound and music:
        await t("sync: 3D needs videos", "sync_clips", None, action="create_stereo", clips=[sound, music])
        wanted("Sounds do not work")
    await t("sound at the playhead (known problem)", "insert_audio_at_playhead", None, path=str(tone))
    run.results[-1]["known"] = "insert-audio-refused"
    mix = await t("music under voice", "audio_premix", None, voice=str(tone), music=str(beat), wait_seconds=40)
    if mix.get("job_id") and not mix.get("finished"):
        await t("music under voice goes on", "audio_premix", None, job_id=mix["job_id"], wait_seconds=40)
    await t("analysis: probe", "analyze", None, action="probe", source=str(clip))
    quiet = await t("analysis: silence", "analyze", None, action="silence", source=str(clip), wait_seconds=40)
    await t("analysis: loudness", "analyze", None, action="loudness", source=str(clip), wait_seconds=40)
    file = quiet.get("file")
    if file:
        await t("pieces of a plan", "plan_parts", None, action="cuts", analysis_file=file, fps=24, source="a", total_seconds=10)
    await t("sound classification", "analyze_media", None, op="classify_audio", clip=sound or movie, wait_seconds=40)
    await t("scene cuts", "analyze_timeline", None, op="scene_cuts", wait_seconds=40)

    # ------------------------------------------------------------ photos
    if picture:
        album = f"RSMCP album {stamp}"
        await t("photo album", "manage_photos", action="create_album", name=album, clips=[picture])
        photos = await run.call("get_photos", album=album)
        one = next((x["handle"] for x in photos.get("items", []) if "handle" in x), "")
        if one:
            await t("photo: rating", "set_photo", photos=[one], rating=3)
            await t("photo: sheet", "photo_sheet", None, photos=[1], album=album)
            await t(
                "photo: export settings",
                "render_photos",
                lambda d: d["set"] is not False,
                action="settings",
                folder=str(out),
                file_name=f"rsmcp_photo_{stamp}",
                settings={"Format": "JPEG"},
            )
            run.results[-1]["known"] = "photo-settings-refused"
        await t("photo album: delete", "manage_photos", action="delete_album", album=album)

    # ------------------------------------------------------------ render queue
    await t("render settings", "set_render", format="mp4", codec="H264", file_name=f"rsmcp_rest_{stamp}", folder=str(out))
    job = await t("render queue: add", "render_jobs", None, action="add")
    jobs = job.get("job_ids") or ([job["job_id"]] if job.get("job_id") else [])
    if jobs:
        await t("render queue: delete", "render_jobs", None, action="delete", job_ids=jobs)
