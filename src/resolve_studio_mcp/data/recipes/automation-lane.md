# Volume automation on a track
Fades and ducking are easier with `audio_premix`. Use this to draw a level line.
1. `open_page page='fairlight'`, then `ui_look max_edge=2400`. The automation symbol (line with points, over the timeline) must be red: click it if it is gray.
2. Tracks are too low to see the menu: drag the vertical zoom slider (right of the up/down arrows) a little to the right. Scroll up in the timeline.
3. In the track header, click the box that says "None". Choose "Fader Level" in the list.
4. Click the pencil tool. Drag along the clip: a green line with points appears and the fader becomes green.
5. Click the arrow tool again. Put the zoom slider back.
6. Proof: `ui_look` shows the line. For the sound: render, then `analyze action='loudness'`.
