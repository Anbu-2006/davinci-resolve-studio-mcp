# Fairlight page: sound
Toolset: fairlight (volume and pan are in edit).

| What | Tool |
|---|---|
| Tracks, voice isolation, loudness modes, presets | `get_audio timeline='current'` |
| Volume -100 to +30 dB, pan, pitch | `set_item items=['ti:...'] properties={...}` with AudioVolume, AudioPan, AudioPitchSemiTones |
| Measure loudness and peak | `measure_audio item='ti:...' standard='EBU R128'` |
| Voice isolation on clips or a track | `edit_audio action='voice_isolation' track=1 amount=60` |
| Loudness normalization | `edit_audio action='normalize' items=[...] mode='EBU R128' target_loudness=-23` |
| Cut out silence | `edit_audio action='remove_silence' items=[...] threshold_db=-35` |
| Clip channels | `edit_audio action='channel_mapping' items=[...] mapping='{...}'` |
| Whole mix from a preset | `edit_audio action='apply_preset' preset='Podcast'` |
| Put a sound at the playhead | `insert_audio_at_playhead path='C:/x/music.wav'` |
| Speech from text | `generate_speech text='Hello'` |
| Tracks | `manage_tracks action='add' track_type='audio'` |

## Not possible by script
Faders, buses, routing, EQ, dynamics, automation, FairlightFX settings, Music Remixer, ADR. Save the mix as a Fairlight preset by hand
and apply it here.

quirks: fairlight-scope.
