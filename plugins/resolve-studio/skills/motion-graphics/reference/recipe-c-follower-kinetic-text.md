# Recipe C: Kinetic text letter by letter (Follower)

**Goal:** Letters that slide up and fade in one after the other, or appear like a typewriter.

**When:** Hooks, quotes, kinetic typography.

**Node graph:** Text+ with a Follower (StyledTextFollower) on StyledText -> MediaOut

**Keys, eases, timing:** Follower Opacity1 0 -> 1 and CharacterOffset [0, -0.06] -> [0, 0], cubic_out, 10 frames; Delay 2 frames between letters, Order left to right.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='c-follower-kinetic-text' comp='fc:...'` or `animate comp='fc:...' preset='cascade' delay=2`.
3. animate preset='typewriter' delay=2
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** At the middle of the move the first letters are in place and the last ones are still missing.

## Checks
- preview_animation spacing='even' over the whole word
- the last letter is in place before the words must be read

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Follower; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
