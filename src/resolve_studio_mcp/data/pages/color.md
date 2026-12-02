# Color page: grades
Toolset: color.

| What | Details | Tool |
|---|---|---|
| Read a grade | nodes, labels, LUTs, tools used, CDL numbers, versions, group | `get_grade item='ti:...'` |
| Brightness and color | CDL: slope = gain, offset = lift, power = gamma, saturation | `set_grade item='ti:...' slope=[1.1,1,0.9] saturation=1.1` |
| LUT on a node | file must be in Resolve's LUT folder | `set_grade item='ti:...' lut='resolve-studio-mcp/look.cube'` |
| Node label, color, on/off, cache | | `set_grade item='ti:...' node=2 label='Skin' enabled=true` |
| Whole grade from a file | .drx, replaces everything | `apply_grade action='drx' path='C:/looks/film.drx'` |
| Copy to other clips | replaces their grades | `apply_grade action='copy' item='ti:...' targets=[...]` |
| Auto color, reset | | `apply_grade action='auto_color' item='ti:...'` |
| Versions | keep the old grade safe first | `grade_versions action='add' item='ti:...' name='Before'` |
| Groups | shared nodes before and after the clip | `color_groups action='create' name='Interview'` |
| Stills, PowerGrades | list, grab, import, export, label | `gallery action='grab'` |
| LUT and DCTL files | install, check, encrypt, export | `luts action='install' path='C:/x/look.cube'` |
| Stabilize, Magic Mask | Studio AI | `enhance_clips op='stabilize' items=[...]` |
| Dolby Vision | | `analyze_timeline op='dolby_vision' items=[...]` |

## Not possible by script
Adding or connecting nodes; wheels, curves, qualifiers, windows, tracking, HDR wheels, most plugin settings. Make the look once by hand,
export it as .drx, then use it on any clip and fine-tune with CDL numbers.

quirks: drx-invalidates-graph, grade-scope, reset-clears-labels, lut-master-folder, dctl-validate, page-gated, magic-mask-ui.
