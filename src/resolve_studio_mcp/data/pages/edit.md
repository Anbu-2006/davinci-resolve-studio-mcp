# Cut and Edit pages: timelines, tracks, clips, trims, transitions, speed, titles, markers

The Cut and Edit pages share one API: Timeline and TimelineItem (CopyAttributes is documented as working on both).
Get handles with `state_snapshot(depth=2)` or `find(kind='items')`. Frames are timeline frames (GetStartFrame is
often 86400 for 01:00:00:00 at 24 fps); item offsets for ExportFrame are 0-based.

## Features and how to reach them
| Feature | Sub-features / options | Tool |
|---|---|---|
| Timelines | create empty (unique name, optional start TC), from clips, duplicate (moves the current-timeline pointer), delete, rename, enable, current timeline | `call(handle='pool', method='CreateEmptyTimeline')`, `call(handle='project', method='SetCurrentTimeline')`, `find(kind='timelines')` |
| Assemble / rough cut | ordered source ranges -> new timeline, track and video/audio-only per entry, recordFrame placement | `rough_cut(cuts=[...])` (dry run first) |
| Timeline settings | resolution, frame rate (string; ' DF' for drop frame), playback fps (21.2), mismatch behaviour, colour, monitoring - needs `useCustomSettings='1'` first | `call(handle='timeline', method='SetSettings', args=[{...}])` (read back) |
| Tracks | add (audio sub-type: mono/stereo/5.1/adaptive...), delete, name, enable, lock | `call(handle='timeline', method='AddTrack' / 'SetTrackName' / 'SetTrackLock')` |
| Place clips | `AppendToTimeline([{mediaPoolItem, startFrame, endFrame, mediaType, trackIndex, recordFrame}])` | `call(handle='pool', ...)` / `rough_cut` |
| Move / slide | `SetPosition({trackType, trackIndex, startFrame})`, `Timeline.MoveItems(items, pos, moveLinked)` (21.1.2) | `call` |
| Trim / extend | `SetLeftOffset` / `SetRightOffset` (handles at in/out; 21.1.2) | `call(handle=<item>, method='SetRightOffset', args=[frames])` |
| Delete / ripple / gaps | `DeleteClips(items, ripple)` (needs Edit page), `DeleteGaps()` (21.1.2) | `call` (destructive: confirm + backup) |
| Link / unlink | `SetClipsLinked(items, bool)`, `GetLinkedItems()` | `call` |
| Transitions | `AddTransition({type, category simple/fusion/ofx/audio, position start/end, alignment left/center/right, duration})`; needs media handles; read back via properties TransitionType/Duration/Alignment | `call(handle=<item>, method='AddTransition', args=[{...}])` |
| Speed / freeze | `SetSpeed({Percentage, PitchCorrection, StretchKeyframesToFit, RippleTimeline})` (0 = freeze) | `call` (read back with GetSpeed) |
| Fades | `SetFades({FadeIn, FadeOut})` in frames | `call` |
| Inspector properties | transform (Pan, Tilt, ZoomX/Y, Rotation, Anchor, Pitch, Yaw, Flip), crop + softness, dynamic zoom + ease, composite mode (32 modes via $const COMPOSITE_*) + opacity, lens distortion, retime process / motion estimation / scaling / resize filter, audio volume/pan/pitch/voice isolation/dialogue leveler (21.1) | `call(handle=<item>, method='SetProperties', args=[{...}])` - all-or-nothing, read back |
| Paste attributes | `CopyAttributes(targets, {allVideoAttributes, allAudioAttributes, retimeEffect, ...})` | `call` |
| Compound / Fusion clip | `CreateCompoundClip(items, {name, startTimecode})`, `CreateFusionClip(items)` | `call(handle='timeline', ...)` |
| Titles / generators | Fusion titles (Text+ and templates), standard titles, generators, OFX generators, Fusion composition; inserted at the playhead on the patched track | `titles(text=..., template='Text+')`, `call(handle='timeline', method='InsertGeneratorIntoTimeline', args=['Solid Color'])` |
| Markers | timeline/item/clip markers: add, delete by frame/colour/customData, list | `markers_bulk` |
| Flags, clip colour, enable | `AddFlag`, `SetClipColor`, `SetClipEnabled` | `call` |
| Multicam | create, auto-align, SmartSwitch (AI), flatten; takes (AddTake/SelectTakeByIndex/FinalizeTake) | `multicam`, `call` |
| Effects on clips | ResolveFX / OFX / Fusion / audio effects | `effects` |
| Silence removal | `RippleDeleteSilence({threshold, preHead, postTail, minimumToStrip, crossFadeAudio})` | `audio_cleanup(action='ripple_delete_silence')` |
| Playhead | `Get/SetCurrentTimecode`; timeline in/out marks | `call(handle='timeline', ...)` |
| Output blanking | `SetOutputBlanking({Top, Bottom, Left, Right})` pixel bounds | `call` |
| Check the result | frame or contact sheet | `export_frame(handle='timeline', frame=N)` / `export_frame(thumbnails=[...])` |
| Interchange | export OTIO/DRT/EDL/AAF/XML/FCPXML; import timelines | `render_and_verify(action='export_timeline')`, `import_assets(kind='timeline')` |

## Not scriptable (21.2)
Razor/blade/split, insert/overwrite/replace/fit-to-fill/place-on-top edit modes, choosing a track for title/generator
inserts, per-keyframe Inspector animation, playback/transport, subtitle text/style editing, GetTimelineByName.
Split can be emulated: duplicate the item (append the same source range again) and trim both copies with
SetLeftOffset/SetRightOffset.

## Quirks to remember
guide('quirks'): insert-no-track, keyframes-win, append-overlap, transition-handles, autoalign-include-audio,
timeline-custom-settings, fades-floats, clip-color-generators.
