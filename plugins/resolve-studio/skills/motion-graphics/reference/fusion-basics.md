# Fusion basics

## What the timeline shows
A clip on the timeline can have Fusion compositions. The picture of the timeline is what goes into `MediaOut1`. `MediaIn1` is the clip
itself (a title has no MediaIn). Every graph ends in MediaOut, or nothing of it is seen. A clip whose MediaIn is not connected to MediaOut
turns black.

Handles: `fc:<clip id>:<composition name>`, from `place_title`, `get_fusion` or `fusion_comps action=add`. A `ti:` clip handle means its
first composition.

## Merge
A Merge has three inputs:
| Input | Color in Fusion | What it is |
|---|---|---|
| `Background` | yellow | what is behind |
| `Foreground` | green | what is put on top, with its alpha |
| `EffectMask` | blue | where the Merge works at all |

`Blend` from 0 to 1 is the strength of the foreground: key it for a fade. `Center` and `Size` move and scale the foreground.

## Masks
Mask tools (`RectangleMask`, `EllipseMask`, `PolylineMask`) output `Mask`, not `Output`. Connect them to an `EffectMask` input. One mask
can serve two Merges; `ApplyMaskInverted = 1` on the second gives the other half. A `PolylineMask` with `Solid = 0` and `BorderWidth`
above 0 is a line; key `WriteLength` from 0 to 1 to draw it.

## Adding tools
`fusion_build` does this for you: `SetActiveTool()` first, then `AddTool(id, False, x, y, False, False)`. Without the first step Fusion
connects the new tool to the selected one. Tools that read files (Loader) are added with the composition locked, so that no file window
opens and blocks Resolve.

## Names
Letters, digits and `_` only. Big and small letters count as the same. Name by job and type, so the graph reads like a sentence:
| Name | Meaning |
|---|---|
| `logo_MI` | the logo picture (MediaIn) |
| `blue_BG` | a blue background |
| `camera_XF` | a Transform that moves like a camera |
| `top_MRG` | the Merge on top |
| `title_TXT` | a Text+ |
| `reveal_MSK` | a mask |

## Values
- Numbers are numbers. Check boxes are 0 or 1.
- Points are `[x, y]`, 0 to 1 from the bottom left. They come back as `{1: x, 2: y, 3: 0}`.
- Colors are one input per channel: `Red1`, `Green1`, `Blue1`.
- Some choices take a number (an index), others a name (`"Normal"`, `"TwoD"`). `get_fusion tool_name=...` shows the type.
- A wrong input ID or type is NOT an error in Fusion: it is ignored. That is why every value is read back.

## Only by hand (or with keys and clicks if the user allows them)
Painting strokes, running a tracker, importing an SVG as a shape, Magic Mask strokes, moving nodes that are already there.
Everything else in this manual works by script.
