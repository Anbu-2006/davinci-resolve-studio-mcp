"""MCP prompts: ready-made jobs that chain the tools step by step."""

from __future__ import annotations

from typing import Any

RULES = (
    "Rules: start with status. If the project may not be changed, stop and tell me how to allow it. Never use a confirm_token before you "
    "showed me the preview and I agreed. After each change read the verify result and tell me if something is not 'verified'."
)


def rough_cut_from_folder(folder: str, timeline_name: str = "Rough cut", seconds_per_clip: str = "4") -> str:
    """Import a folder of footage and build a first rough cut."""
    return (
        f"Make a rough cut from the footage in '{folder}'.\n{RULES}\n"
        f"1. browse_storage path='{folder}' to see the files.\n"
        "2. manage_media action=create_bin, then import_media into that bin. Tell me which files were not imported.\n"
        "3. list_media with properties ['Duration','FPS','Type','Date Created'] and put the video clips in shooting order.\n"
        "4. If the vision tools are on, look at each clip with export_frame or contact_sheet and leave out unusable shots.\n"
        f"5. Choose about {seconds_per_clip} seconds from the best part of each clip and show me the list.\n"
        f"6. append_clips with new_timeline='{timeline_name}' (source frames; out_frame is the first frame not used).\n"
        "7. get_timeline to check the order, then project_backup."
    )


def add_subtitles(language: str = "auto", chars_per_line: str = "42") -> str:
    """Make subtitles for the open timeline."""
    return (
        f"Add subtitles to the open timeline. Language: {language}.\n{RULES}\n"
        "1. get_timeline track_type=subtitle: tell me if there are subtitles already.\n"
        f"2. analyze_timeline op=subtitles language={language} chars_per_line={chars_per_line}.\n"
        "3. If it is not finished, ask async_jobs job=subtitles every few seconds.\n"
        "4. get_timeline track_type=subtitle and tell me how many subtitles were made.\n"
        "5. Remind me to check names and spelling by hand: scripts cannot edit subtitle text."
    )


def color_match_shots(reference: str = "current", targets: str = "the selected clips") -> str:
    """Match the look of several shots to a reference shot."""
    return (
        f"Match {targets} to the reference shot '{reference}'.\n{RULES}\n"
        "1. get_grade for the reference and every target; export_frame of each if the vision tools are on.\n"
        "2. grade_versions action=add on each target, so the old grade is kept.\n"
        "3. If the reference has a full grade: apply_grade action=copy (show me the preview first).\n"
        "4. Fine-tune each target with set_grade in small steps: offset for blacks, power for mid-tones, slope for highlights, then saturation.\n"
        "5. Compare the pictures again and repeat at most three times per shot.\n"
        "6. Tell me which shots still differ and why; wheels, curves and windows can only be changed by hand."
    )


def export_for_instagram_reel(timeline: str = "current", file_name: str = "reel") -> str:
    """Make a vertical 9:16 version and render it for Instagram."""
    return (
        f"Make an Instagram Reel from timeline '{timeline}'.\n{RULES}\n"
        f"1. reframe_timeline width=1080 height=1920 timeline='{timeline}'. If clips are left, call it again with items=still_to_do.\n"
        "2. contact_sheet or export_frame on several shots to check the framing; correct Pan and ZoomX/ZoomY with set_item where needed.\n"
        "3. Warn me if the timeline is longer than 90 seconds.\n"
        f"4. render_timeline format=mp4 codec=H264 file_name='{file_name}' settings={{'FormatWidth':1080,'FormatHeight':1920,'AudioCodec':'aac'}}.\n"
        "5. Call render_timeline with the job_id until it is finished, and tell me the file and the check result."
    )


def render_youtube_1080p(timeline: str = "current", file_name: str = "youtube") -> str:
    """Render a timeline as a 1080p file for YouTube."""
    return (
        f"Render timeline '{timeline}' for YouTube in 1080p.\n{RULES}\n"
        "1. get_render_info what=options and what=codecs format=mp4: use the 'YouTube - 1080p' preset if it is there.\n"
        f"2. render_timeline timeline='{timeline}' file_name='{file_name}' with that preset, or format=mp4 codec=H264 "
        "settings={'FormatWidth':1920,'FormatHeight':1080,'VideoQuality':'Best','AudioCodec':'aac'}.\n"
        "3. Call render_timeline with the job_id until it is finished.\n"
        "4. Tell me the file, its size and the check result. Do not upload anything."
    )


PROMPTS = (rough_cut_from_folder, add_subtitles, color_match_shots, export_for_instagram_reel, render_youtube_1080p)


def register(server: Any) -> None:
    for fn in PROMPTS:
        server.prompt(name=fn.__name__, title=fn.__name__.replace("_", " ").capitalize(), description=fn.__doc__)(fn)
