# Node cookbook

What to build for an effect, and what to animate. The preset names are those of `animate`.

| Effect | Nodes (left to right) | Animate | Preset |
|---|---|---|---|
| Fade in or out | picture + clear `Background` -> `Merge` | Merge `Blend` 0 -> 1 | `fade_in`, `fade_out` |
| Pop in | `Text+` (or picture -> `Transform`) | Text+ `Size` (Transform `Size`) 0 -> a bit too big -> rest | `pop` |
| Slide | picture -> `Transform` | Transform `Center` from outside to [0.5, 0.5] | `slide_up` ... |
| Fly in with a turn | picture -> `Transform` | `Center` and `Angle` together | `fly_in` |
| Drop and bounce | picture -> `Transform` | `Center` from above, `bounce` | `drop_in` |
| Mask reveal | clear `Background` + `Text+` + `RectangleMask` -> `Merge` (mask on the blue input) | Text+ `Center` from behind the edge to rest | `mask_reveal` |
| Letters one by one | `Text+` with a `Follower` on `StyledText` | Follower `Opacity1`, `CharacterOffset`; `Delay` between letters | `cascade`, `typewriter` |
| Write on | `Text+` | `End` 0 -> 1 | `write_on` |
| Counting number | `Text+` with a `Formula` (KD_TextFormula) on `StyledText` | Formula `n1` 0 -> goal | `count_up` |
| Shake, wiggle | picture -> `Transform` with `Perturb Point` on `Center` | Perturb `Strength`, `Speed` | `wiggle` |
| Breathing loop | picture -> `Transform` | `Size` up and down again and again | `loop_pingpong` |
| Camera lands | picture -> `Transform` | `Size` a bit too big -> 1 in 6 frames | `camera_settle` |
| Punch in | `MediaIn` -> `Transform` -> `MediaOut` | `Size` 1 -> 1.15 | `punch_in` |
| Whip pan | `MediaIn` -> `Transform` -> `DirectionalBlur` | `Center` across, blur `Length` up and down, 4 frames | `whip` |
| Lower third | bar (`Background` + `RectangleMask`), name and role (`Text+`), `Merge`s | Merge `Center` and `Blend`, 4 frames apart | `lower_third` |
| Logo reveal | logo -> two `Merge`s with one mask (one inverted) -> two `Transform`s -> `Merge` -> `Transform` | halves slide together, 6-frame settle | `logo_reveal` |
| Route on a map | `Background` color with a `PolylineMask` (Solid 0, BorderWidth) -> `Merge` over the map | mask `WriteLength` 0 -> 1 | `route_draw` |
| Logo to particles | logo -> `pImageEmitter` -> `pTurbulence` -> `pRender` (OutputMode TwoD) | turbulence `XStrength`, `YStrength` | `particles_logo` |
| 3D letters | `Text3D` (ExtrusionDepth, Bevel) + light -> `Merge3D` -> `Renderer3D` | Merge3D `Transform3DOp.Rotate.Y` | `extrude_3d` |
| Picture in picture | `MediaIn` -> `Transform` (Size 0.32) with a round `RectangleMask` | `Center` from outside to the corner | `pip` |
| Speed ramp | `MediaIn` -> `TimeStretcher` | `SourceTime` slower in the middle | `speed_ramp` |
| Follow a moving thing | `Tracker` (pattern) -> track by hand -> connect `TrackerModifier` | the tracked path | `tracker_setup` |
| Stick to a flat surface | `Dimension.PlanarTracker` -> track by hand -> Corner Pin | the plane | `planar_setup` |

A clear background is `Background` with `TopLeftAlpha = 0` and `UseFrameFormatSettings = 1`.
