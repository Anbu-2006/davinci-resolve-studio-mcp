# Recipe D: Text that writes itself on

**Goal:** Words that appear from left to right as if they were written.

**When:** Signatures, notes, a calm intro.

**Node graph:** Text+ -> MediaOut

**Keys, eases, timing:** Text+ End 0 -> 1, linear, about 1 frame per letter (24 frames for a short line).

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='d-write-on' comp='fc:...'` or `animate comp='fc:...' preset='write_on' duration=24`.
3. Real handwriting (strokes that follow the letters) needs the Paint tool and a person who paints: [UI].
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** At 50 % about half of the letters are there.

## Checks
- preview_animation: the text grows from the left
- the line is complete before it must be read

**How:** [API] [FUSION] [UI for real painting]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Text+ (Write On Start, End); Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
