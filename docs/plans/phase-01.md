# Phase 1 plan: evals first, test media factory, chat simulator

Design is set by the build prompt and change order 1 (sections 3-4). Decisions made here:
- Test media is package code (`resolve_studio_mcp/testmedia/`), ffmpeg recipes only, seeded, every file named RSMCP_*, with a
  `manifest.json` of the ground truth next to the files. Output: `<output_dir>/testmedia/<set>/` until W.1 adds the work root.
- Speech: Windows voices through System.Speech (approved for local test clips only; never shipped or committed). Without them the
  speech recipe says so and the other recipes still work.
- The "known-bad timeline" is an edit plan (JSON) with the four faults; building it in Resolve is a later step (needs Resolve).

| # | Task (2-5 min each) | Files | Test |
|---|---|---|---|
| 1 | recipe registry + manifest writer + `make(set)` | testmedia/__init__.py | manifest has every file with its hash and ground truth |
| 2 | colour bars with burned-in id and timecode | testmedia/recipes.py | ffprobe: size, fps, frames |
| 3 | room walkthrough (KITCHEN/BEDROOM/... signs, pans, known cuts) | recipes.py | cut list in the manifest = scene changes |
| 4 | vertical 1080x1920 29.97 HLG (BT.2020 + ARIB STD-B67) + rotation tag | recipes.py | ffprobe: color_transfer arib-std-b67, rotation, shown size 1080x1920 |
| 5 | English speech clip (TTS) with its transcript | recipes.py | file exists or a clear "no voices" skip |
| 6 | click/music bed at a known BPM and LUFS; "song" marked unlicensed_private | recipes.py | loudness within 1 LU; licence in the manifest |
| 7 | Tamil SRT with loops + a clean one | recipes.py | caption_gate fails / passes |
| 8 | the bad-timeline plan (16:9 pillarbox, long uncut clips, looping subtitles, no titles/motion/grade/sound) | recipes.py | check_guards-style facts show all four |
| 9 | CLI `python -m resolve_studio_mcp.testmedia <set>` | testmedia/__main__.py | runs the walkthrough set |
| 10 | 1.1 briefs (14, 4 held out) on generated/free media | evals/briefs/*.yaml | schema check of every brief |
| 11 | 1.6 chat simulator proxy + runner + smoke set | evals/chatsim/ | proxy unit tests (instructions stripped, 55 s cut, first image only) |
| 12 | 1.2 harness evals/run.py (headless claude -p) | evals/run.py | dry run on one brief |
| 13 | 1.5 baselines (0.4.1, Claude Code + chat simulator) | evals/baseline_0.4.1*.json | saved; STOP for the user's spot check |
