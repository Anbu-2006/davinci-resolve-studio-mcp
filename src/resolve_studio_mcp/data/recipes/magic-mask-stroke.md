# Magic Mask: point at a person or thing
Measured in 21.2 (Magic Mask 2). First read screen-basics.
1. `playhead` to a frame where the thing is clear. `open_page page='color'`.
2. `open_page page='color'`, then `ui_look max_edge=2400`. Click the Magic Mask symbol (person in a dotted frame) in the row of palette symbols.
3. The panel says "No Mask". Click ON the thing in the viewer: a blue dot and a row "Click 1" appear.
4. Follow it through the clip: the two-arrow button above the mask timeline (track both ways). Wait, then look.
5. Change the grade, for example `set_grade item='ti:...' slope=[0.5,0.5,0.5]`: only the thing must change. Proof: `export_frame` before and after.
Wrong part: click the bin symbol at "Click 1", or Ctrl+Z.
