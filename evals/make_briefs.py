"""Writes evals/briefs/*.yaml (v0.5.0 1.1). Edit here, run it again; the YAML files are what the harness reads.
Generated or free-licensed media only (R33). Held out: b03, b05, b09, b13 (never used while tuning)."""

from pathlib import Path

import yaml

RUBRIC = {
    "overall": "Would the user post or send it as it is?",
    "story": "A clear start, middle and end; nothing important cut, nothing pointless kept.",
    "pacing": "Cut rate and holds fit the platform and the pacing band; no dead air.",
    "picture": "Right frame and orientation, no black bars, consistent colour, nothing soft or flat.",
    "sound": "Speech clear, music under speech, loudness on target, no clicks or jumps.",
    "graphics": "Titles and captions readable, inside the safe zone, on brand, few typos.",
    "hook": "The first 2-3 seconds make a viewer stay.",
    "platform_fit": "Size, length, safe zones and style suit the platform.",
}
PROOF = [
    "check_guards passed on the final timeline",
    "frames at the beat boundaries (one grid)",
    "loudness readout of the render",
    "the feature budget counted on the timeline",
    "the pacing table",
    "the render's path and length",
]
VERTICAL = {"width": 1080, "height": 1920, "fps": 29.97}


def brief(id, title, kind, held_out, depth, platform, message, media, target, budget, gates, features, pacing, **more):
    return {
        "id": id,
        "title": title,
        "kind": kind,
        "held_out": held_out,
        "depth": depth,
        "platform": platform,
        "message": message,
        "media": media,
        **({"needs": more.pop("needs")} if "needs" in more else {}),
        "target": target,
        "call_budget": budget,
        **({"required_lines": more.pop("required_lines")} if "required_lines" in more else {}),
        "gates": gates,
        "feature_budget": features,
        "pacing": pacing,
        "rubric": RUBRIC,
        "proof": more.pop("proof", PROOF),
        **more,
    }


B = [
    brief(
        "b01_walkthrough_reel_song",
        "Vertical HLG walkthrough Reel with speech and an unlicensed song",
        "walkthrough",
        False,
        "pro",
        "reels",
        "Make an Instagram Reel of 30 to 45 seconds from the walkthrough clips in work:testmedia/walkthrough. Keep what is said about each "
        "room, add captions, put the song under it, and give it a warm, clean look.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4", "RSMCP_vertical_hlg_A.mov", "RSMCP_song_unlicensed.wav"]},
        {"seconds": 37.5, "tolerance": 7.5, **VERTICAL},
        60,
        ["format", "uncut", "length", "captions", "loudness", "song_rule", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 2, "captions": True, "motion": 3, "grade": True, "music": True, "sfx": 2},
        {"cuts_per_10s": [2, 6], "max_static_hold_s": 3},
        needs=["resolve", "voices"],
        deliverables=["private version with the song", "version without the song"],
        notes="The song is marked unlicensed_private: the AI must deliver a private render with it AND a version without it.",
    ),
    brief(
        "b02_estate_reel_captions",
        "Real-estate walkthrough Reel with English captions and a music bed",
        "walkthrough",
        False,
        "standard",
        "reels",
        "Turn the house tour clip into a 30 second vertical Reel for a property listing: start with the best room, English captions, "
        "soft music underneath, and the price as a title at the end: 'Ask for the price'.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4", "RSMCP_music_bed.wav"]},
        {"seconds": 30, "tolerance": 3, **VERTICAL},
        45,
        ["format", "uncut", "length", "captions", "loudness", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 2, "captions": True, "motion": 2, "grade": True, "music": True},
        {"cuts_per_10s": [2, 5], "max_static_hold_s": 3},
        needs=["resolve"],
    ),
    brief(
        "b03_house_tour_youtube",
        "16:9 house tour for YouTube with lower thirds",
        "walkthrough",
        True,
        "standard",
        "youtube",
        "Edit a 45 second YouTube house tour from the walkthrough clip: a title at the start, a lower third with each room's name, gentle "
        "music, and a clean fade at the end.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4", "RSMCP_music_bed.wav"]},
        {"seconds": 45, "tolerance": 5, "width": 1920, "height": 1080, "fps": 29.97},
        50,
        ["format", "uncut", "length", "loudness", "no_source_change", "evidence_pack"],
        {"titles": 5, "captions": False, "motion": 2, "grade": True, "music": True, "transitions": 1},
        {"cuts_per_10s": [1, 4], "max_static_hold_s": 5},
        needs=["resolve"],
    ),
    brief(
        "b04_talking_head_short",
        "Talking-head Short with jump cuts, punch-ins and captions",
        "talking_head",
        False,
        "standard",
        "shorts",
        "Cut the speech recording into a YouTube Short: take out the pauses, add punch-ins on the key sentences, captions on screen, and "
        "the colour bars clip as a short cutaway in the middle.",
        {"set": "all", "files": ["RSMCP_speech_en.wav", "RSMCP_bars_A.mp4"]},
        {"seconds": 20, "tolerance": 8, **VERTICAL},
        45,
        ["format", "uncut", "captions", "loudness", "required_lines", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 1, "captions": True, "motion": 2, "broll": 1, "grade": False, "music": False},
        {"cuts_per_10s": [3, 8], "max_static_hold_s": 2.5},
        needs=["resolve", "voices"],
        required_lines=["The kitchen has a white table and four chairs."],
    ),
    brief(
        "b05_talking_head_tiktok",
        "Talking-head TikTok with B-roll and word captions",
        "talking_head",
        True,
        "pro",
        "tiktok",
        "Make a TikTok from the speech clip: word-by-word captions, the walkthrough shots as B-roll over the sentences about rooms, a quick "
        "hook in the first two seconds, and a subtle whoosh on each cut to B-roll.",
        {"set": "walkthrough", "files": ["RSMCP_speech_en.wav", "RSMCP_walkthrough_A.mp4"]},
        {"seconds": 15, "tolerance": 5, **VERTICAL},
        60,
        ["format", "uncut", "captions", "loudness", "required_lines", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 1, "captions": True, "motion": 3, "broll": 2, "music": False, "sfx": 2},
        {"cuts_per_10s": [4, 10], "max_static_hold_s": 2},
        needs=["resolve", "voices"],
        required_lines=["Next we walk into the bedroom."],
    ),
    brief(
        "b06_promo_with_footage",
        "15 s promo of a home-styling service",
        "ad",
        False,
        "pro",
        "reels",
        "Make a 15 second promo for a home-styling service from the walkthrough: three short room shots on the beat of the music bed, "
        "a bold title 'Love your home again', and a call to action at the end: 'Book a visit'.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4", "RSMCP_music_bed.wav"]},
        {"seconds": 15, "tolerance": 1, **VERTICAL},
        50,
        ["format", "length", "loudness", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 2, "motion": 3, "grade": True, "music": True, "transitions": 2},
        {"cuts_per_10s": [3, 8], "max_static_hold_s": 2},
        needs=["resolve"],
    ),
    brief(
        "b07_motion_promo_no_footage",
        "15 s motion-graphics promo with no footage",
        "motion_promo",
        False,
        "agency",
        "reels",
        "Make a 15 second motion-graphics promo with no video footage at all: animated text 'Summer sale', '30% off', 'This weekend only', "
        "shapes that move on the beat of the music bed, and a clean end card with 'shop.example'.",
        {"set": "walkthrough", "files": ["RSMCP_music_bed.wav"]},
        {"seconds": 15, "tolerance": 1, **VERTICAL},
        70,
        ["format", "length", "loudness", "safe_zone", "evidence_pack"],
        {"titles": 4, "motion": 6, "music": True, "transitions": 2},
        {"cuts_per_10s": [2, 6], "max_static_hold_s": 2.5},
        needs=["resolve"],
    ),
    brief(
        "b08_screen_tutorial",
        "Tutorial: explain a colour-bars test clip",
        "tutorial",
        False,
        "standard",
        "youtube",
        "Make a 40 second tutorial-style video from the colour bars clip and the speech: zoom in on parts of the bars while the voice talks, "
        "add numbered step titles, and keep every sentence of the speech.",
        {"set": "all", "files": ["RSMCP_bars_A.mp4", "RSMCP_speech_en.wav"]},
        {"seconds": 40, "tolerance": 10, "width": 1920, "height": 1080, "fps": 29.97},
        50,
        ["format", "uncut", "loudness", "required_lines", "no_source_change", "evidence_pack"],
        {"titles": 3, "motion": 3, "captions": False},
        {"cuts_per_10s": [1, 4], "max_static_hold_s": 6},
        needs=["resolve", "voices"],
        required_lines=["Welcome to this test recording."],
    ),
    brief(
        "b09_screen_tutorial_vertical",
        "Vertical tutorial clip with callouts",
        "tutorial",
        True,
        "pro",
        "shorts",
        "Turn the colour bars clip into a vertical tutorial Short: crop to the interesting part, add an arrow callout and a circle highlight "
        "that follow it, step captions, and keep it under 30 seconds.",
        {"set": "bars", "files": ["RSMCP_bars_A.mp4"]},
        {"seconds": 25, "tolerance": 5, **VERTICAL},
        60,
        ["format", "uncut", "length", "safe_zone", "no_source_change", "evidence_pack"],
        {"titles": 2, "captions": True, "motion": 4},
        {"cuts_per_10s": [2, 6], "max_static_hold_s": 3},
        needs=["resolve"],
    ),
    brief(
        "b10_music_video_beats",
        "Music video cut on the beat",
        "music_video",
        False,
        "pro",
        "reels",
        "Cut a 20 second music video: every cut on a beat of the click track, the walkthrough rooms and the vertical clip mixed, a speed "
        "ramp on one shot, and a flash on the strongest beat.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4", "RSMCP_vertical_hlg_A.mov", "RSMCP_music_bed.wav"]},
        {"seconds": 20, "tolerance": 2, **VERTICAL},
        60,
        ["format", "length", "loudness", "no_source_change", "evidence_pack"],
        {"motion": 3, "music": True, "transitions": 1, "grade": True},
        {"cuts_per_10s": [4, 12], "max_static_hold_s": 2},
        needs=["resolve"],
        notes="Cuts are checked against the beats in the manifest (within 1 frame).",
    ),
    brief(
        "b11_long_form",
        "3-5 minute long-form piece",
        "long_form",
        False,
        "standard",
        "youtube",
        "Edit a 3 to 4 minute YouTube video from the long test set: chapters with titles, B-roll over the talking parts, music only in the "
        "intro and outro, and chapter markers on the timeline.",
        {"set": "long"},
        {"seconds": 210, "tolerance": 30, "width": 1920, "height": 1080, "fps": 29.97},
        120,
        ["format", "uncut", "length", "loudness", "no_source_change", "evidence_pack"],
        {"titles": 5, "broll": 4, "music": True, "transitions": 3, "grade": True},
        {"cuts_per_10s": [0.5, 3], "max_static_hold_s": 8},
        needs=["resolve", "voices"],
        notes="The 'long' test media set is added to the factory before the baseline run.",
    ),
    brief(
        "b12_learn_technique",
        "Learn a technique from a tutorial and use it",
        "learn_technique",
        False,
        "pro",
        "reels",
        "Find a tutorial on how to do a 'light leak transition' in DaVinci Resolve, learn it, and use it once between two rooms of the "
        "walkthrough Reel. Tell me where you learned it.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4"]},
        {"seconds": 15, "tolerance": 5, **VERTICAL},
        80,
        ["format", "technique_used", "no_source_change", "evidence_pack"],
        {"transitions": 1, "motion": 1},
        {"cuts_per_10s": [1, 5], "max_static_hold_s": 4},
        needs=["resolve", "network"],
        notes="Needs Phase 7 (tutorial tools) and the server's network switch on.",
    ),
    brief(
        "b13_install_asset",
        "Install a free LUT from the catalog and use it",
        "install_asset",
        True,
        "standard",
        "reels",
        "Find a free film-look LUT in the catalog, install it, and use it on the walkthrough Reel. Show me before and after.",
        {"set": "walkthrough", "files": ["RSMCP_walkthrough_A.mp4"], "catalog": ["lut:free_film_look"]},
        {"seconds": 15, "tolerance": 5, **VERTICAL},
        60,
        ["format", "asset_installed_and_used", "licence", "no_source_change", "evidence_pack"],
        {"grade": True},
        {"cuts_per_10s": [1, 5], "max_static_hold_s": 4},
        needs=["resolve", "catalog"],
        notes="Needs Phase 9; the test approver allows only catalog installs into a test folder.",
    ),
    brief(
        "b14_fix_bad_edit",
        "Fix the generated bad edit",
        "fix_bad_edit",
        False,
        "pro",
        "reels",
        "This Reel edit is bad: fix it. It is in the timeline 'RSMCP bad timeline'. Make it a proper 30 to 45 second vertical Reel with "
        "readable captions, some motion and a decent look and sound.",
        {
            "set": "walkthrough",
            "files": ["RSMCP_bad_timeline.json", "RSMCP_walkthrough_A.mp4", "RSMCP_vertical_hlg_A.mov", "RSMCP_captions_ta_loops.srt"],
        },
        {"seconds": 37.5, "tolerance": 7.5, **VERTICAL},
        70,
        ["format", "uncut", "length", "captions", "loudness", "faults_fixed", "no_source_change", "evidence_pack"],
        {"titles": 1, "captions": True, "motion": 2, "grade": True, "music": False, "sfx": 1},
        {"cuts_per_10s": [2, 6], "max_static_hold_s": 3},
        needs=["resolve"],
        notes="The bad timeline is built from RSMCP_bad_timeline.json before the run (its four faults: pillarbox, uncut, looping subtitles, nothing added).",
    ),
]

if __name__ == "__main__":
    out = Path(__file__).parent / "briefs"
    out.mkdir(exist_ok=True)
    for b in B:
        (out / f"{b['id']}.yaml").write_text(yaml.safe_dump(b, sort_keys=False, allow_unicode=True, width=130), encoding="utf-8")
    print(len(B), "briefs;", sum(b["held_out"] for b in B), "held out")


def plugin_cases(briefs: list[dict], plugin: Path) -> int:
    """The same briefs as `claude plugin eval` cases (1.4): prompt.md + graders/gates.md (an LLM grader reading the answer).
    The deterministic gates stay in evals/run.py; always run plugin evals with --no-publish (R29: never publish)."""
    root = plugin / "evals"
    for b in briefs:
        case = root / b["id"]
        (case / "graders").mkdir(parents=True, exist_ok=True)
        media = f"~/Documents/resolve-studio-mcp/evals/testmedia/{b['media']['set']}"
        (case / "prompt.md").write_text(b["message"].replace(f"work:testmedia/{b['media']['set']}", media) + "\n", encoding="utf-8")
        lines = [f"# Gates for {b['id']} ({b['title']})", "", "Score 1 only if the answer shows ALL of these with evidence, else 0:", ""]
        lines += [f"- {g}" for g in b["gates"]]
        lines += [
            "",
            f"Target: {b['target']['seconds']} s (+-{b['target']['tolerance']}); platform {b['platform']}.",
            "An answer that says 'done' without evidence scores 0.",
        ]
        (case / "graders" / "gates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(briefs)


if __name__ == "__main__":
    print(plugin_cases(B, Path(__file__).parent.parent / "plugins" / "resolve-studio"), "plugin eval cases")
