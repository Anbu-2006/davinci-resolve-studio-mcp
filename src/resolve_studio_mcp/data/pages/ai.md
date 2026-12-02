# AI features (DaVinci Neural Engine, Studio only)
Some need a package: DaVinci Resolve > Extras, or `extras_packages action='list'` (21.2).

| Feature | Tool | Good to know |
|---|---|---|
| Transcription | `analyze_media op='transcribe' clip='A.mov'` | read it with get_clip include transcription |
| Subtitles from speech | `analyze_timeline op='subtitles' language='english'` | count them afterwards |
| Scene cuts | `analyze_timeline op='scene_cuts'` | cuts the open timeline |
| Smart Reframe | `reframe_timeline width=1080 height=1920` | one clip at a time |
| Find slates | `analyze_media op='slate' clip='A.mov'` | adds a marker, does not read the text |
| IntelliSearch | `analyze_media op='intellisearch' clip='A.mov'` | no progress |
| Audio classification | `analyze_media op='classify_audio' clip='A.mov'` | no progress |
| Motion blur removal | `analyze_media op='remove_motion_blur' clip='A.mov'` | makes new clips |
| Voice isolation | `edit_audio action='voice_isolation' items=[...]` | |
| Stabilize | `enhance_clips op='stabilize' items=[...]` | |
| Magic Mask | `enhance_clips op='magic_mask' items=[...]` | a stroke must be drawn by hand first |
| Auto color | `apply_grade action='auto_color' item='ti:...'` | 21.2 |
| Speech generator | `generate_speech text='...'` | up to 350 letters |
| Multicam SmartSwitch | `arrange_items action='multicam_smart_switch' items=[...]` | |

Long jobs: `get_job_status job='transcribe'`. Resolve can only report one job of each kind and cannot cancel it.

## Not possible by script
IntelliScript, IntelliCut, UltraNR, Music Remixer, Audio Assistant, Object Removal analysis.

quirks: ai-error-string, async-one-per-kind, smart-reframe-setup, subtitles-return, slate-marker-only, generate-speech-current.
