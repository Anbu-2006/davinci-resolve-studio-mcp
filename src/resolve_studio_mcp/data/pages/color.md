# Color page: grading by script (what is reachable and how)

Grades live on timeline items (and photo items). The node graph is reached through `GetNodeGraph(layer)`;
the `grade` tool wraps it and reads every change back.

## Features and how to reach them
| Feature | Sub-features / options | Tool |
|---|---|---|
| Inspect a grade | per node: label, colour, enabled (21.2), LUT, cache mode, tools in node (strings like 'LUT: name', 'Primary Balance'), CDL equivalent (21.2 GetCDL); auto colour state; current version | `grade(action='describe', params={item})` |
| CDL (slope/offset/power/saturation) | per node; the only numeric primary you can set | `grade(action='set_cdl', params={item, node, slope, offset, power, saturation})` |
| LUT on a node | file must be in the master LUT folder | `import_assets(kind='lut')` then `grade(action='set_lut', params={item, node, lut_path})` |
| DCTL | transform DCTLs apply like LUTs; validated on install; transition DCTLs only work in the OFX transition (no API) | `import_assets(kind='dctl')` + `grade(set_lut)` |
| Node label / colour / enable / cache | 16 node colours ('' clears) | `grade(action='set_node', params={item, node, label, color, enabled})` |
| Apply a saved grade | DRX file replaces the whole graph; gradeMode 0 no keyframes / 1 source TC aligned / 2 start frames aligned; keyframe mode ALL/COLOR/SIZING | `grade(action='apply_drx', ...)` (confirm + backup) |
| Copy grades | current layer to the same layer on targets | `grade(action='copy_grades', params={item, targets})` |
| Auto color (21.2) | apply, enable/disable, clear | `grade(action='auto_color')`, `call(..., 'ClearAutoColor')` |
| Reset | `ResetAllGrades` (also clears labels), `ResetAllNodeColors` | `call` (destructive) |
| Versions | add/load/rename/delete local or remote versions | `call(handle=<item>, method='AddVersion' / 'LoadVersionByName')` |
| Color groups | create/delete groups, assign clips, pre/post-clip graphs | `find(kind='color_groups')`, `call(handle='project', method='AddColorGroup')`, `call(handle=<item>, method='AssignToColorGroup')` |
| Stills / gallery / PowerGrades | grab still(s), albums, import stills; export stills only with the Gallery panel visible | `grade(action='grab_still')`, `find(kind='albums')`, `import_assets(kind='stills')` |
| Export a LUT from a grade | 17/33/65-point cube or Panasonic VLUT; only from the Color page | `call(handle=<item>, method='ExportLUT', args=[{'$const':'EXPORT_LUT_33PTCUBE'}, path])` |
| Magic Mask | `CreateMagicMask('F'/'B'/'BI')` after the user draws strokes; `RegenerateMagicMask` | `call` |
| Stabilize | `Stabilize()` | `call` |
| Render cache | colour / Fusion output cache per item | `call(..., 'SetColorOutputCache')` |
| Colour management | project / timeline settings (colorScienceMode, colour spaces, tone mapping, ACES) | `call(handle='project', method='SetSettings', args=[{...}])` |
| Dolby Vision | `AnalyzeDolbyVision(items, mode)`; export DV XML via timeline export | `call`, `render_and_verify(export_timeline, format='dolby_vision_5_1')` |
| Check visually | before/after frames | `export_frame(handle=<item>)` |

## Not scriptable (21.2)
Adding/deleting/connecting nodes, lift/gamma/gain wheels, curves, qualifiers, windows/power windows, tracking,
blur/sharpen tab, keyframes, HDR wheels, most ResolveFX parameters. Workflow: build looks once in Resolve, save them
as DRX/PowerGrades, then apply and fine-tune with CDL by script.

guide('quirks'): drx-invalidates-graph, grade-scope, reset-clears-labels, lut-master-folder, dctl-validate,
page-gated, magic-mask-ui.
