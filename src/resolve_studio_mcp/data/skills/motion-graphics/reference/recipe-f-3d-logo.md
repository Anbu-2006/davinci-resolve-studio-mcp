# Recipe F: 3D extruded text or logo

**Goal:** Letters with depth, a bevel and light, that turn slowly into place.

**When:** Trailers, intros, product names.

**Node graph:** Text3D (ExtrusionDepth, Bevel) + directional light -> Merge3D -> Renderer3D -> MediaOut

**Keys, eases, timing:** Merge3D Transform3DOp.Rotate.Y -35 -> 0, cubic_out, 48 frames.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='f-3d-logo' comp='fc:...'` or `animate comp='fc:...' preset='extrude_3d' text='LOGO'`.
3. A logo from an SVG file must be brought into a shape by hand in Fusion: [UI].
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** The letters have visible depth and turn to face the camera.

## Checks
- preview_animation: depth is visible
- the font is installed (a missing font renders nothing)

**How:** [API] [FUSION] [UI for SVG]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Text 3D, Merge 3D, Renderer 3D; Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
