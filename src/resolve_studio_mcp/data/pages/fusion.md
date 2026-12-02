# Fusion page: compositions, titles, motion graphics, effects
Toolset: fusion. A composition belongs to a timeline clip, a photo, or a Fusion effect on a clip.

| What | Tool |
|---|---|
| See compositions and tools of a clip | `get_fusion item='ti:...'` |
| See the inputs and values of a tool | `get_fusion item='ti:...' tool_name='Text1'` |
| Find a tool ID and its inputs | `fusion_tools query='blur'` |
| Add a composition, import or export .comp | `fusion_comps action='add' item='ti:...'` |
| Add a tool | `edit_fusion op='add_tool' tool_id='TextPlus' new_name='Title'` |
| Change inputs (read back one by one) | `edit_fusion op='set_inputs' tool_name='Title' inputs={...}` |
| Connect tools | `edit_fusion op='connect' tool_name='Merge1' input_id='Foreground' source_tool='Title'` |
| Animate | `edit_fusion op='keyframes' tool_name='Title' input_id='Size' keys={...}` |
| Install a template | `install_fusion_template path='C:/x/Title.setting' category='Titles'` |
| Run a script (off by default) | `run_fusion_script code='...'` |

## Values
Number: 0.08. Check box: 0 or 1. List: number counting from 0. Named list (Merge ApplyMode): exact text such as Screen.
Point (Center): [x, y] from 0 to 1. Color: one number per channel (Text+: Red1, Green1, Blue1). Text: StyledText.
Wrong names and types are ignored by Fusion without an error, so look at the result of every input.

## Useful tools
Text: TextPlus. Combine: Merge (Background, Foreground, Center, Size, ApplyMode). Move: Transform. Shapes: EllipseMask, RectangleMask,
PolylineMask (connect to EffectMask). Looks: Blur, Glow, ColorCorrector. Keys: DeltaKeyer, LumaKeyer. Solid: Background.

## Rules
Keep MediaIn connected through to MediaOut. Check the picture with `export_frame target='ti:...'`.

## Not possible by script
Magic Mask strokes, running trackers, Object Removal analysis, painting, the kind of keyframe curve, ResolveFX settings on clips.

quirks: fusion-lock-render, fusion-silent-inputs, fusion-keyframes, ofx-params, magic-mask-ui, templates-restart.
