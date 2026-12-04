# Use Resolve's screen when nothing else works
Needs RESOLVE_STUDIO_MCP_ENABLE_UI=1. Try every other tool first; `routes` shows what is open.
1. `open_page page='color'`, then `ui_look max_edge=2400`. Places are fractions: x = pixel / width, y = pixel / height.
2. ONE `ui_screen action='click' x=0.5 y=0.5`. Look at the picture it returns. Panels move and the window can change size: never reuse an old place.
3. Values: `ui_screen action='double_click'` on the number field, `ui_screen action='type' text='2.5'`, `ui_screen action='key' text='Enter'`. This is exact; dragging is not.
4. Check the result: `export_frame`, `get_timeline`, or a new `ui_look`. Wrong? `ui_screen action='key' text='Ctrl+Z'`.
5. Stop and tell the user if a dialog is open or three tries fail. 25 actions, then `ui_screen action='more'` asks the user.
