# Recipe N: Punch-in zoom

**Goal:** A soft zoom into a talking head to stress a sentence.

**When:** Podcasts, interviews, tutorials.

**Node graph:** MediaIn -> Transform (punch_XF) -> MediaOut, on the clip itself

**Keys, eases, timing:** Transform Size 1.0 -> 1.15, cubic_io, 12 frames, at the stressed word.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='n-punch-in' comp='fc:...'` or `animate comp='fc:...' preset='punch_in' amount=0.15`.
3. Use comp='ti:<the clip>': a composition is added to the clip if it has none.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The face becomes bigger, smoothly, without a jump.

## Checks
- the eyes stay in the top third
- the picture stays sharp enough at 1.15

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Transform; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
