# Recipe J: Route on a map

**Goal:** A line that draws itself from place to place over a map.

**When:** Travel videos, explainers, history.

**Node graph:** map -> Merge (Background); color Background with a PolylineMask (Solid 0, BorderWidth) -> Merge (Foreground) -> MediaOut

**Keys, eases, timing:** PolylineMask WriteLength 0 -> 1, in_out, 36 frames. Points of the route: no easing in the middle.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='j-map-route' comp='fc:...'` or `animate comp='fc:...' preset='route_draw' points=[[0.2, 0.3], [0.4, 0.6], [0.6, 0.4], [0.8, 0.7]]`.
3. Put the map as a clip on V1 and the route on the map clip itself (comp='ti:...'), or on a title above it.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** At 50 % about half of the route is drawn; it starts and ends softly.

## Checks
- preview_animation: the line follows the points
- the line is thick enough at the size of the video

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design, Fusion Tool Reference (in Resolve's Developer folder), section Polygon (Write On Length); Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.
