# Recipe B: Fly-in title saved as a template

**Goal:** A title that flies in from the side with a small turn, kept as a .setting template to use again.

**When:** A series of videos that need the same title again and again.

**Node graph:** Text+ -> Transform (fly_XF) -> MediaOut

**Keys, eases, timing:** Transform Center from outside to [0.5, 0.5] and Angle 12 -> 0, both expo_out, 16 frames.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='b-fly-in-macro' comp='fc:...'` or `animate comp='fc:...' preset='fly_in' direction='right'`.
3. save_macro comp='fc:...' name='Fly Title' publish=[{tool: 'Template', input: 'StyledText', label: 'Words'}]
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The text comes in fast from the right, turns straight and slows down softly.

## Checks
- preview_animation: eases are ease_out
- save_macro: the file exists; install_as only with the user's yes, then restart Resolve

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Transform; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
