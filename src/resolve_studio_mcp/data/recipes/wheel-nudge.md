# Color wheels, bars and curves by hand
`set_grade` is exact and comes first. Use this for lift, gamma, gain, offset, contrast, curves.
1. `playhead` inside the clip. `ui_look page='color' max_size=2400`.
2. Wheels: click the circle symbol in the palette row. Double-click the number under Lift, Gamma, Gain or Offset, type the value, Enter. The order is Y, R, G, B (Offset: R, G, B).
3. Curves: click the curve symbol. Drag from a point ON the line to where it shall go.
4. Proof: `export_frame` before and after. Undo: `ui_screen action='key' text='Ctrl+Z'`.
