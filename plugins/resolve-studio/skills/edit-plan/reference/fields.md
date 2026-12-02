# Fields of an edit plan 1.0
`resolve-studio:edit_plan action=schema` gives the exact schema.

| Part | Fields |
|---|---|
| meta | plan_version "1.0", goal, video_type, created_by, commercial |
| target | timeline_name, fps, width, height, start_timecode, based_on (tl:...) |
| sources | id, path or media_pool_uid (mpi:...), fps, duration_frames, license {type, source_url, attribution}, provenance |
| tracks | type, index, name |
| clips | id, source, src_in, src_out, record, track {type, index}, media (both, video, audio), speed, fades {in, out}, transition_in, transition_out, transform, reframe_keyframes, effects, reason, evidence |
| titles | id, template, text, start, duration, track, params {tool: {input: value}} |
| captions | mode (none, native_auto, text_plus, overlay), srt_path, language, style |
| audio | music, ducking, target_lufs, true_peak, voice_isolation (0 to 100), fairlight_preset |
| color | scope (clip, group, timeline), clips, lut, cdl, drx_template |
| markers | frame, color, name, note, custom_data |
| deliverables | name, preset, format, codec, width, height, fps, bitrate, loudness |

## Frames
- `record`, `start`, `frame`: from 0 at the start of the new timeline, in timeline frames.
- `src_in`, `src_out`: in frames of the source. `src_out` is not used any more.
- Length on the timeline = (src_out - src_in) x timeline fps / source fps / speed.

## Example
```json
{
 "meta": {"plan_version": "1.0", "goal": "30 second teaser", "video_type": "longform"},
 "target": {"timeline_name": "Teaser", "fps": 25, "width": 1920, "height": 1080, "based_on": "tl:..."},
 "sources": [{"id": "a", "path": "D:/Footage/interview.mov", "fps": 25, "duration_frames": 45000, "license": {"type": "own"}}],
 "tracks": [{"type": "video", "index": 1, "name": "Main"}, {"type": "video", "index": 2, "name": "Titles"}],
 "clips": [{"id": "hook", "source": "a", "src_in": 1200, "src_out": 1290, "record": 0, "track": {"type": "video", "index": 1},
            "reason": "strongest sentence", "evidence": "48.0 s: 'we lost everything'"}],
 "titles": [{"template": "lower_third", "text": "Anna Lee", "start": 10, "duration": 75, "track": 2, "params": {"RoleText": {"StyledText": "Editor"}}}]
}
```
