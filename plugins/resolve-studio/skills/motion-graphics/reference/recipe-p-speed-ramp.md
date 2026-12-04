# Recipe P: Speed ramp

**Goal:** Normal speed, then slow motion, then normal again, with soft changes.

**When:** Action, sport, music videos, the big moment of a shot.

**Node graph:** MediaIn -> TimeStretcher (SourceTime keyed) -> MediaOut, on the clip itself

**Keys, eases, timing:** SourceTime: one source frame per frame, then slower (amount 0.25 = a quarter) for the duration, then normal; soft changes.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='p-speed-ramp' comp='fc:...'` or `animate comp='fc:...' preset='speed_ramp' start=24, duration=24, amount=0.25`.
3. Without Fusion: retime_media (ffmpeg, a new file). The ramp of the Edit page (Retime Curve) can only be set by hand: [UI].
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The motion slows down in the middle and speeds up again.

## Checks
- preview_animation spacing='even': frames close together in the slow part
- the clip has enough frames for the slow part

**How:** [API] [FUSION] [UI for the Edit page ramp]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Time Stretcher; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
