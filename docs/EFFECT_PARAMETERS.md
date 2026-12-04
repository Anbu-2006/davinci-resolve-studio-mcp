# Which effects let scripts change their settings

Tried on DaVinci Resolve Studio 21.2.0.6, 2026-12-04: each effect was added to a clip in MCP_TEST, asked for its Fusion composition, one number
was written and read back, and the effect was removed again.

| Kind | Effects | Settings by script |
|---|---|---|
| Fusion | 36 | yes, all of them: `edit_fusion` with `item` and `effect` |
| ResolveFX and other OFX | 95 | no: they have no Fusion composition. Set them by hand in the Inspector, or build the look in Fusion |

## Fusion effects

| Effect | Tried input |
|---|---|
| Arrow Name | ArrowName.CommentsNest |
| Bevel | MediaIn1.SettingsNest |
| Binoculars | Binoculars.CommentsNest |
| CCTV | CCTV.CommentsNest |
| Colored Border | ColoredBorder.CommentsNest |
| Comic Book | ComicBook.CommentsNest |
| DSLR | DSLR.CommentsNest |
| DVE | DVE.CommentsNest |
| Digital Glitch | DigitalGlitch1.CommentsNest |
| Drone Overlay | Drone.CommentsNest |
| Duplicate | MediaIn1.SettingsNest |
| Energy Mask | EnergyMask.CommentsNest |
| Extrude | MediaIn1.SettingsNest |
| Flying Flag | FlyingFlag.CommentsNest |
| Generate | MediaIn1.SettingsNest |
| Graphic Cross Overlay | GraphicCrossOverlay.CommentsNest |
| Graphic Shape Overlay | GraphicShapeOverlay.CommentsNest |
| Highlight Stretch | HighlightStretch.CommentsNest |
| Hologram Glitch | HologramGlitch.CommentsNest |
| Night Vision | NightVision.CommentsNest |
| Noise Distortion | NoiseDistortion1.CommentsNest |
| Outer Stroke | OuterStroke.CommentsNest |
| Pack | MediaIn1.SettingsNest |
| Paper Edge | PaperEdge.CommentsNest |
| Pen Stroke Arrow | PenArrow.CommentsNest |
| Pen Stroke Circle | PenCircle.CommentsNest |
| Pen Stroke Line | PenLine.CommentsNest |
| Rasterize | MediaIn1.SettingsNest |
| Repeat | Repeat.CommentsNest |
| Shape Circle | ShapeCircle.CommentsNest |
| Slice | Slice.CommentsNest |
| Spherize | MediaIn1.SettingsNest |
| Stretch Region | StretchRegion.CommentsNest |
| Video Call | VideoCall.CommentsNest |
| Video Camera | VideoCamera.CommentsNest |
| Watermark | Watermark.CommentsNest |

## ResolveFX and OFX effects without settings by script

3D Keyer, ACES Transform, Abstraction, Alpha Matte Shrink and Grow, Analog Damage, Aperture Diffraction, Automatic Dirt Removal, Beauty, Blanking Fill, Blemish Removal, Box Blur, Camera Shake, Chromatic Aberration Removal, Chromatic Adaptation, CineFocus, Cinematic Haze, Color Compressor, Color Generator, Color Palette, Color Space Transform, Color Stabilizer, ColorTone Diffuser, Contrast Pop, DCTL, Dead Pixel Fixer, Deband, Deflicker, Dehaze, Dent, Depth Map, Despill, Directional Blur, Drop Shadow, Dust Buster, Edge Detect, Emboss, False Color, Fast Noise, Film Damage, Film Grain, Film Look Creator, Flicker Addition, Frame Replacer, Gamut Limiter, Gamut Mapping, Gaussian Blur, Glow, Grid, HSL Keyer, Halation, Invert Color, JPEG Damage, Lens Blur, Lens Distortion, Lens Flare, Lens Reflections, Light Rays, Luma Keyer, Mirrors, Mosaic Blur, Motion Blur, Motion Trails, NVIDIA RTX Video HDR, Noise Reduction, OCIO CDL Transform, OCIO Color Space, OCIO Display, OCIO File Transform, PanoMap, Patch Replacer, Pencil Sketch, Picture In Picture, Prism Blur, Radial Blur, Relight, Ripples, Scanlines, Sharpen, Sharpen Edges, Smear, Soften and Sharpen, Split Tone, Stop Motion, Stylize, Texture Pop, Tilt-Shift Blur, Transform, UltraSharpen, Video Collage, Vignette, Vortex, Warper, Watercolor, Waviness, Zoom Blur
