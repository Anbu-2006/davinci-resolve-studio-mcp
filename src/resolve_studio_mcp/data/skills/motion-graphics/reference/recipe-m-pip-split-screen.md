# Recipe M: Picture in picture and split screen

**Goal:** A second picture small in a corner, or two pictures side by side.

**When:** Reactions, tutorials with a face, comparisons.

**Node graph:** clip on V2: MediaIn -> Transform (Size 0.32) with a round RectangleMask -> MediaOut

**Keys, eases, timing:** Transform Center from outside to the corner, cubic_out, 12 frames.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='m-pip-split-screen' comp='fc:...'` or `animate comp='fc:...' preset='pip' direction='right'`.
3. Split screen: two clips on V1 and V2, each with set_item ZoomX/ZoomY and Pan, or pip with amount=0.5 and a crop.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The small picture slides into the corner and stays there with round edges.

## Checks
- preview_animation: the face is not cut
- safe_zone for vertical videos

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Transform and Rectangle; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
