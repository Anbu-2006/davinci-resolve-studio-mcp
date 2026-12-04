# Qualifier: pick a color in the picture
1. `playhead` inside the clip. `open_page page='color'`, then `ui_look max_edge=2400`.
2. Click the eyedropper symbol in the palette row. The panel says "Qualifier - HSL" and the picker is already on.
3. Click the color in the viewer. The Hue, Saturation and Luminance bars get narrow.
4. Soften: double-click a number such as "L. Soft", type, Enter.
5. `set_grade item='ti:...' saturation=0.2` now changes only this color. Proof: `export_frame` before and after.
