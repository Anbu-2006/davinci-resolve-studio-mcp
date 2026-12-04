# Subtitle file on a track, and its style
Placing a subtitle file by script crashes Resolve. With the mouse it works (measured in 21.2).
1. `import_media paths=['C:/film.srt']`, `manage_tracks action='add' track_type='subtitle'`.
2. `open_page page='edit'`, then `ui_look max_edge=2400`. Drag the subtitle clip from the media pool to the start of track ST1.
3. Check: `get_timeline track_type='subtitle'`. The first line can start some frames late: snapping follows where you drop.
4. Style: click a subtitle on the timeline. Inspector > "Track" tab: Font, Color, Size, Stroke, Position. Double-click a number, type, Enter. It changes the whole track.
5. Proof: `ui_look` (the viewer shows the subtitles). `export_frame` does NOT contain subtitles.
