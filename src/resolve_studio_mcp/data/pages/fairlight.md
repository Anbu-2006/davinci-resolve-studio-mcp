# Fairlight page: audio by script

| Feature | Sub-features / options | Tool |
|---|---|---|
| Clip volume / pan / pitch (21.1) | AudioVolume -100..+30 dB, AudioPan +-100, AudioPitchSemiTones +-24, AudioPitchCents +-100 (with *Enabled keys) | `call(handle=<audio item>, method='SetProperties', args=[{...}])` |
| Voice isolation | per item or per track `{isEnabled, amount 0-100}`; item keys are active-timeline-only | `audio_cleanup(action='voice_isolation', item=... or track=N)` |
| Dialogue leveler (21.1) | AudioDialogueLevelerMode, ReduceLoud, LiftSoft, BackgroundReduction, OutputGain 0-6 dB | `call(... 'SetProperties')` |
| Loudness normalization | modes from GetNormalizeAudioModes, targetLevel dBFS, targetLoudness LKFS, setLevelMode | `audio_cleanup(action='modes')`, `audio_cleanup(action='normalize', items=[...])` |
| Measure loudness | AnalyzeAudioLevels(standard) -> TruePeak dBFS, Integrated LUFS (-100 = nothing measured) | `audio_cleanup(action='analyze', item=...)` |
| Remove silence | threshold dB (-25 default), preHead, postTail, minimumToStrip, crossFadeAudio | `audio_cleanup(action='ripple_delete_silence', item=...)` |
| Audio tracks | add (mono/stereo/5.1/7.1/adaptive), name, enable, lock | `call(handle='timeline', method='AddTrack', args=['audio', 'stereo'])` |
| Channel mapping | clip SetAudioMapping JSON; item SetSourceAudioChannelMapping | `call` |
| Fades | SetFades on audio items | `call` |
| Insert audio at playhead | InsertAudioToCurrentTrackAtPlayhead(path, offsetSamples, durationSamples) | `call(handle='project', ...)` |
| Whole mix presets | GetFairlightPresets + ApplyFairlightPresetToCurrentTimeline (buses, routing, FX saved in Resolve) | `call(handle='resolve', method='GetFairlightPresets')` |
| Audio effects (FairlightFX on clips) | add/enable/order/remove (parameters not scriptable) | `effects(action='add', params={category:'audio', ...})` |
| AI audio | audio classification, transcription, speech generation | `ai_ops` |

## Not scriptable (21.2)
Mixer faders, buses and routing, EQ, dynamics, automation, FairlightFX parameters, the AI Audio Assistant, Music
Remixer, ADR. Save a mix as a Fairlight preset in Resolve and apply it by script.
