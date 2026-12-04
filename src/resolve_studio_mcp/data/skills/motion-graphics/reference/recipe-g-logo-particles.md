# Recipe G: Logo to particles

**Goal:** A logo or title that falls apart into particles.

**When:** Endings, transitions, magic moments.

**Node graph:** logo -> pImageEmitter -> pTurbulence -> pRender (OutputMode TwoD) -> MediaOut

**Keys, eases, timing:** pTurbulence XStrength and YStrength 0 -> 0.3, ease_in, 24 frames.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='g-logo-particles' comp='fc:...'` or `animate comp='fc:...' preset='particles_logo'`.
3. To build the logo FROM particles, play the same keys backwards: set_keys with the values the other way round.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The first frame shows the logo made of points; later the points drift apart.

## Checks
- preview_animation at the first frame looks like the logo
- rendering is slower: use start_preview_render

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section pImageEmitter, pTurbulence, pRender; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
