# Recipe A: Pop-in title and mask reveal

**Goal:** A title that pops in with a small overshoot, or comes out of an invisible edge.

**When:** Hooks, chapter titles, social media. Use the mask reveal for calmer, cleaner films.

**Node graph:** Text+ -> MediaOut (pop); or clear Background + Text+ + RectangleMask -> Merge -> MediaOut (reveal)

**Keys, eases, timing:** pop: Text+ Size 0 -> size, out_back(0.08), 12 frames. Reveal: Text+ Center from below the mask edge to rest, cubic_out, 14 frames; the last key flat.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='a-pop-reveal' comp='fc:...'` or `animate comp='fc:...' preset='pop' duration=12, amount=0.08`.
3. animate preset='mask_reveal' direction='up'
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The text grows from nothing, is a bit too big around frame 7, and rests from frame 12. The curve rises above its end value once.

## Checks
- preview_animation: max_overshoot_percent is about 8
- audit_motion: no findings
- safe_zone if the video is vertical

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Text+ and Rectangle; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
