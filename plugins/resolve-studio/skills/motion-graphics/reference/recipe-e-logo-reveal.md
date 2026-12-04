# Recipe E: Logo reveal

**Goal:** A logo in two halves that slide together and settle.

**When:** Intros and endings of ads and channels.

**Node graph:** logo -> two Merges with one RectangleMask (the second inverted) -> two Transforms -> Merge -> Transform (settle) -> MediaOut

**Keys, eases, timing:** Transforms Center from left and right to [0.5, 0.5], cubic_out, 14 frames; then the last Transform Size 1 -> 1.05 -> 1 in 6 frames.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='e-logo-reveal' comp='fc:...'` or `animate comp='fc:...' preset='logo_reveal'`.
3. For a PNG logo: import_media, append_clips to V2 at the place, then animate comp='ti:...' preset='logo_reveal'.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** Two halves come from both sides, meet in the middle, and the logo bounces a little.

## Checks
- preview_animation shows no gap in the middle at the end
- compare with the logo file at the last frame

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Merge (Apply Mask Inverted); Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
