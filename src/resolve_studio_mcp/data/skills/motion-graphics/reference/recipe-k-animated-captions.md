# Recipe K: Animated captions, three ways

**Goal:** Words on the screen that follow the speech.

**When:** Short videos, social media, talking heads.

**Node graph:** 1) plan_parts captions (subtitles from speech); 2) render_overlay (HyperFrames, word by word, transparent); 3) Text+ titles with a Follower per phrase

**Keys, eases, timing:** Way 3: cascade with Delay 1, 6 frames per word.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='k-animated-captions' comp='fc:...'` or `animate comp='fc:...' preset='cascade' delay=1, duration=6`.
3. Way 1: plan_parts with action captions (from analyze transcribe). Way 2: render_overlay with the style kinetic_words. Keep 10 to 16 letters per line inside the safe area.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** Each word comes in on its own; no line is longer than the safe area.

## Checks
- safe_zone platform='tiktok' (or reels, shorts)
- the words match the speech (analyze action='transcribe')

**How:** [API] [FUSION] [outside Resolve for way 2]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
