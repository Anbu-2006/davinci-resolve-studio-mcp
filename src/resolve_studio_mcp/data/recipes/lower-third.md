# Lower-third title
1. `titles(text='Name', timecode='01:00:05:00', inputs={'Size': 0.05, 'Center': [0.3, 0.15]})`, then `dry_run=false`.
2. Move it to another track: `call(handle=<item>, method='SetPosition', args=[{...}])`.
3. Animate: `fusion_call(op='add_keyframes', ...)` on the Text+ tool.
4. `export_frame(handle='timeline', frame=<frame>)` to see it.
