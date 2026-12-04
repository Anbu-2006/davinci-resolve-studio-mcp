# Edit and Cut pages: timelines, tracks, clips, titles, effects
Toolset: edit. Frames are timeline frames; a timeline that starts at 01:00:00:00 with 24 fps starts at frame 86400.

| What | Details | Tool |
|---|---|---|
| Timelines | create, from clips, duplicate, rename, delete, open, settings, start timecode, marks | `manage_timeline action='create' name='Cut 1'` |
| Look inside | tracks, clips with handles, settings | `get_timeline include_items=true` |
| Rough cut | parts of clips in order, into a new timeline | `append_clips clips=[...] new_timeline='Rough cut'` |
| Place a clip | on a track at a frame, video or audio only | `append_clips clips=[...]` |
| Tracks | add, delete, rename, lock, enable | `manage_tracks action='add' track_type='audio' audio_format='stereo'` |
| Clip details | position, zoom, crop, speed, fades, effects, takes | `get_item item='ti:...' include=['properties']` |
| Change clips | on/off, zoom, pan, crop, opacity, blend mode, volume | `set_item items=['ti:...'] properties={...}` |
| Speed and freeze | 50 = half speed, 0 = freeze frame | `set_item items=['ti:...'] speed_percent=50` |
| Fades, trims, moves | in frames | `set_item items=['ti:...'] fade_in=12 trim_end=10 start_frame=86500` |
| Delete, close gaps | needs confirm | `arrange_items action='ripple_delete' items=['ti:...']` |
| Link, compound, Fusion clip | | `arrange_items action='compound_clip' items=[...] name='Scene 1'` |
| Paste attributes | grade, sizing, effects of one clip to others | `arrange_items action='copy_attributes' items=[...] targets=[...] options={...}` |
| Align by sound | | `arrange_items action='auto_align' items=[...]` |
| Takes, multicam | pick takes, SmartSwitch, flatten | `arrange_items action='add_take' items=[...] clip='B.mov'` |
| Titles, generators | Text+ text and look in one call | `insert_element kind='fusion_title' name='Text+' text='Hello'` |
| Effects | list, add, on/off, order, remove | `clip_effects action='available' query='glow'` |
| Transitions | need spare media on the clips | `clip_effects action='add_transition' effect='Cross Dissolve' category='simple'` |
| Playhead | read or move | `playhead timecode='01:00:05:00'` |
| Markers | | `edit_markers action='add' markers=[...]` |
| Scene cuts, subtitles | AI, Studio | `analyze_timeline op='subtitles'` |
| Vertical version | copy plus Smart Reframe | `reframe_timeline width=1080 height=1920` |
| Other apps | AAF, EDL, XML, FCPXML, OTIO, DRT | `interchange action='export' format='otio'` |

## Not possible by script
Razor (split), insert, overwrite, replace, fit to fill; choosing the track for a title; keyframes of Inspector values (Resolve 21.2.0.6 has no script command for them: animate in Fusion); play and stop;
changing subtitle text. To split: append the same source range twice and trim both. With RESOLVE_STUDIO_MCP_ENABLE_UI=1 the tool
keyboard_command can press the razor shortcut.

quirks: insert-no-track, keyframes-win, append-overlap, transition-handles, autoalign-include-audio, timeline-custom-settings, fades-floats, clip-color-generators.
