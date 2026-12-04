# Recipe H: Point tracker: text that follows something

**Goal:** A label that moves with a thing in the picture.

**When:** Name tags on moving people, arrows on moving objects.

**Node graph:** MediaIn -> Tracker (pattern on the thing) -> MediaOut; the label's Center follows the track

**Keys, eases, timing:** No keys: the track gives the path.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='h-point-tracker' comp='fc:...'` or `animate comp='fc:...' preset='tracker_setup' points=[[0.5, 0.5]]`.
3. Running the track is done by hand in Fusion (Track Forward): Blackmagic's reference says tracking is run in the UI. Then connect the label to the track.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** After tracking: the pattern box stays on the thing in every frame.

## Checks
- get_fusion: the Tracker is there with its pattern
- after the person tracked: preview_animation shows the label on the thing

**How:** [API] [FUSION] [UI to track]. **Tested:** the nodes were made live (2026-12-04); the tracking itself needs a person to press Track in the Fusion page.

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Tracker; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
