# Fusion page: node-based compositing, titles, motion graphics and VFX

A Fusion composition (comp) belongs to a timeline item (or a Fusion effect). Reach it with
`fusion_call(target={'item': <item handle>, 'comp_index': 1}, ...)`, `{'effect': <effect handle>}` or
`{'page': true}` (the comp open on the Fusion page). A comp on a clip starts as `MediaIn1 -> MediaOut1`.

## Building a comp
1. `fusion_catalog(query='text')` -> script IDs (`TextPlus`, not "Text+") and every control with its input ID and type.
2. `fusion_call(op='add_tool', params={'tool_id': 'TextPlus', 'name': 'Title1'})`.
3. `fusion_call(op='connect', params={'target_tool': 'Merge1', 'input': 'Foreground', 'source_tool': 'Title1'})` -
   mask tools connect to `EffectMask`; images to `Input`/`Background`/`Foreground`. Keep MediaIn -> ... -> MediaOut wired.
4. `fusion_call(op='set_inputs', params={'tool': 'Title1', 'inputs': {'StyledText': 'Hello', 'Size': 0.1}})` -
   each input is read back.
5. Animate: `fusion_call(op='add_keyframes', params={'tool': 'Transform1', 'input': 'Size', 'keys': {'0': 1, '24': 1.2}})`
   (PolyPath modifier for point inputs such as Center).
6. Check: `export_frame(handle=<item>, frame=N)`.

## Value types (silent if wrong)
| Control | Value |
|---|---|
| number / slider / checkbox | float or int (checkbox 0/1) |
| combo | 0-based index |
| ID combo (e.g. Merge ApplyMode, Operator) | exact FuID string ("Normal", "Screen", ...) |
| point (Center, Pivot) | [x, y] in 0..1 |
| colour | one input per channel: Red1/Green1/Blue1/Alpha1 (Text+), TopLeftRed... (Background) |
| text | string (Text+ StyledText) |
| dotted IDs | `Translate.X`, `Transform3DOp.Translate.X` (server falls back to item syntax) |
| gradient, polyline | special objects; prefer a .setting template |

## Most useful tools
- **Generators**: TextPlus (StyledText, Font, Style, Size, Red1.., HorizontalLeftCenterRight, Scroll, Start/End
  write-on), Background, FastNoise, MultiText, OGrafLoader (HTML graphics), Plasma.
- **Composite**: Merge (Background/Foreground, Center, Size, Angle, ApplyMode, Operator, BlendClone), MultiMerge, Dissolve.
- **Transform**: Transform (Center, Size, Angle, Pivot, FlipHoriz), DVE, Crop, Letterbox, CameraShake.
- **Masks**: EllipseMask, RectangleMask, PolylineMask, BSplineMask, MultiPoly, RangesMask, WandMask, BitmapMask
  (output is the mask; connect to a tool's EffectMask).
- **Blur/light**: Blur (XBlurSize), Glow, SoftGlow, Defocus, DirectionalBlur, VariBlur, Sharpen.
- **Color**: ColorCorrector, BrightnessContrast, ColorCurves, HueCurves, ChannelBooleans.
- **Keying**: DeltaKeyer, UltraKeyer, LumaKeyer, ChromaKeyer, Primatte, MatteControl.
- **AI / Neural**: MagicMask (Mode Faster/Better; strokes only in the viewer), DepthMap, Relight, SurfaceTracker,
  SpeedWarp - parameters are scriptable, analysis runs often need the UI.
- **Tracking**: Tracker, PlanarTracker (track runs are UI steps; outputs and parameters scriptable).
- **3D**: Merge3D, Renderer3D, Camera3D, Text3D, Shape3D, ImagePlane3D, lights, materials.
- **Particles**: pEmitter, pRender and forces.
- **Modifiers**: BezierSpline, PolyPath, XYPath, Expression, Shake, Perturb, TextTimer, TimeCode, StyledTextFollower.

Full list and controls: `fusion_catalog()` (from the Fusion Tool Reference installed with Resolve).

## Templates, macros, Fuses, OGraf
- `.setting` macros/templates: `import_assets(kind='fusion_macro', params={path, category: Titles|Transitions|Generators|Effects})`
  installs into `Fusion/Templates/Edit/<category>/resolve-studio-mcp`; restart Resolve; then
  `titles(template='<name>')` or `InsertFusionGeneratorIntoTimeline`.
- `.comp` files: `import_assets(kind='fusion_comp', params={item, path})`; export with `call(handle=<item>, method='ExportFusionComp')`.
- Fuses (Lua tools, `.fuse`) and OGraf HTML templates are file routes: guide('docs') lists the local READMEs.

## Limits
Magic Mask strokes, tracker/planar tracker runs, Object Removal scene analysis and roto painting need the UI.
Key interpolation type cannot be scripted. Values written inside comp.Lock() may not render - this server writes
outside the lock. guide('quirks'): fusion-lock-render, fusion-silent-inputs, fusion-keyframes.
