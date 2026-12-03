# Power window: grade only one area
1. `playhead` inside the clip. `ui_look page='color' max_size=2400`.
2. Click the ellipse symbol in the palette row. Click the symbol at the left of a row: square, circle, line, pen or gradient. The shape appears in the middle of the viewer.
3. Place and size: the numbers on the right (Size, Pan, Tilt, Soft 1). Double-click, type, Enter. 50 is the middle.
4. `set_grade item='ti:...' slope=[1.2,1.2,1.2]` changes only the inside. Proof: `export_frame` before and after.
