# Gap log of the rich42 edit (0.4.1, Phases 4 and 5)

What the server could not do while editing the user's footage through its own tools, why, and what was done. Each fixed gap has a test.

| # | Phase | What | Why | Fix or next step | Status |
|---|---|---|---|---|---|
| 1 | 4 | The project could not take the clips' frame rate (30 fps): MCP_TEST was 24 fps | Resolve locks a project's frame rate while it has timelines, and refuses a frame rate per timeline (SetSettings returned False) | Deleted only the RSMCP test timelines (backup first), then set the empty project to 30 fps | done (by hand in builder mode; a tool that does this safely is for v0.5.0) |
| 2 | 4 | The iPhone clips are HDR (HLG, Rec.2020, 10 bit): shown as Rec.709 they were flat, then clipped | Without color management Resolve shows the HLG signal as it is; with it but no tone mapping the highlights clip | Project color managed (davinciYRGBColorManagedv2), automatic per clip (Rec.2100 HLG found from the files), working luminance SDR 100, input tone mapping DaVinci: whites keep their detail (contact sheets before and after) | done |
| 3 | 4 | Tamil subtitles from audio were refused | Tamil needs Resolve's 'Extended AI Transcription Language Support 2' package | Installed it with the user's choice (extras_packages) | done |
| 4 | 4 | A song without rights could not be written into the licence ledger | asset_credits had no way to record a file the user already has, and no licence kind for 'rights not held' | New: asset_credits action=record, licence kind 'unlicensed' (blocked for commercial use, a review for a private test); test test_a_song_without_rights_is_recorded_for_a_private_test_only | done |
| 5 | 4 | Tamil subtitles were still refused with the package installed | Resolve wants `extendedLanguageSupport: true` in the caption settings (DaVinciResolveScript.pyi, AutoCaptionSettings); the tool never sent it | New option `analyze_timeline extended_languages=true`, and the refusal says so; test test_tamil_subtitles_ask_for_the_extended_language_models | done |
| 6 | 4 | The subtitle job was reported finished with 0 subtitles; 24 arrived a minute later | Resolve said 'Initializing' with no percentage, and the job check took a status without a percentage as idle | A status that is not idle is running, with or without a percentage (30 minutes at most); test test_a_job_that_initializes_is_not_finished | done |
| 7 | 4 | Resolve's Tamil subtitles were poor: words repeated in loops, two lines were one syllable chain | Resolve's extended model on this speech | faster-whisper large-v3 with language ta (as the prompt allows); Resolve's version kept as resolve_tamil_subtitles_look_timeline.srt for the user to compare | done |
| 8 | 4 | A large model download (3 GB) and a long transcription do not fit in one tool call | The analyze job belongs to the server process; a call waits at most about 9 minutes | Model downloaded on its own first; the server's own worker (media_worker.transcribe) ran as one long job | worked around (v0.5.0: a download step for models) |
| 9 | 4 | Resolve closed without a crash file once (between two reads of the subtitles, 2026-12-06 06:3x) and was found closed again later | unknown | Restarted, MCP_TEST checked: settings, timeline and the 24 subtitles were all saved | logged |

# Gap log of the v0.5.0 build (generated media only)

| # | Phase | What | Why | Fix or next step | Status |
|---|---|---|---|---|---|
| 10 | 3 | The edit file's stable ids cannot be stored on timeline items | SetThirdPartyMetadata exists only on MediaPoolItem in DaVinciResolveScript.pyi, not on TimelineItem (R1) | The ids live in a small file per timeline in the server's data folder, keyed by TimelineItem.GetUniqueId; export falls back to c1, c2 ... when that file is missing (another PC) | done (test_editfile.py) |
| 11 | 3 | Speed ramps in the edit file | Resolve's API has no retime curves (SetSpeed takes one constant speed) | validate says so and lists the ramp as a hand step | advice only |
| 12 | 3 | An apply over 40 s of work | A sync call must stay under 45 s (R24/R35); Resolve calls run in the server process, not in the job worker | plan says too_long; apply refuses with the fix "apply in parts with scope=ids" instead of returning a job | open (a Resolve-side job runner is for Phase 4) |
| 13 | 3 | The fake Resolve placed titles as if every timeline were 24 fps | A stand-in bug (the playhead timecode was read at 24 fps) | Fixed in tests/fake_resolve.py: the timeline's own frame rate | done |
| 14 | 2.5 | The 2-hour soak said FAIL (memory +125%) | The fake Resolve kept every scratch timeline and its log; the server's own Python heap grew about 10 MB over 2 hours (tracemalloc) | scripts/soak.py drops the fake's scratch timelines; rerun 30 minutes | see docs/SOAK.md |
