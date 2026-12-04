# Recipe I: Planar tracker: a picture on a flat surface

**Goal:** Put a picture on a screen, sign or wall that moves.

**When:** Screen replacements, signs, posters.

**Node graph:** MediaIn -> Planar Tracker (Track) -> after tracking Corner Pin with the new picture -> MediaOut

**Keys, eases, timing:** No keys: the track gives the shape.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='i-planar-tracker' comp='fc:...'` or `animate comp='fc:...' preset='planar_setup'`.
3. Drawing the shape and tracking are done by hand in Fusion: [UI].
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** After tracking: the new picture stays on the surface.

## Checks
- get_fusion: the Planar Tracker is there
- after the person tracked: preview_animation on the moving part

**How:** [API] [FUSION] [UI to draw and track]. **Tested:** the nodes were made live (2026-12-04); the tracking itself needs a person to press Track in the Fusion page.

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Planar Tracker; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
