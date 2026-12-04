# Recipe L: Whip pan between two clips

**Goal:** A fast swing with blur that hides a cut.

**When:** Energetic travel and music videos.

**Node graph:** clip A: MediaIn -> Transform -> DirectionalBlur -> MediaOut (out); clip B the same (in)

**Keys, eases, timing:** Transform Center swings across, cubic_in out of A and cubic_out into B, 4 frames each side; blur Length up and down.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='l-whip-pan' comp='fc:...'` or `animate comp='fc:...' preset='whip' direction='out'`.
3. Then on the next clip: animate comp='ti:<clip B>' preset='whip' direction='in'.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The last 4 frames of A and the first 4 of B are streaks in the same direction.

## Checks
- cut_review at that cut: no black frame
- the blur goes the same way on both sides

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Directional Blur; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
