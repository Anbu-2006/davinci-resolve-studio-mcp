# Exchange timelines with other apps
`timeline_files action='export' format='otio'` and `timeline_files action='import' path='C:/x.xml' name='From Premiere'`.

| Format | Keeps | Loses |
|---|---|---|
| drt | everything | only for Resolve |
| otio | tracks, clips, transitions, markers | a wrong start time imports as an empty timeline |
| fcpxml, fcpxml_1_8, fcpxml_1_9 | cuts, transforms | clip colors, markers, fades; written as a folder |
| xml (Final Cut 7, Premiere) | cuts, variable speed | clip colors, clip markers, some transforms |
| aaf (subtype new or existing) | cuts, variable speed, sound | clip colors, clip markers, transforms |
| edl (subtype cdl, sdl, missing_clips) | one video track, dissolves, constant speed | everything else |
| csv, tab, ale, ale_cdl | lists | not an edit |
| hdr10_a, hdr10_b, dolby_vision_2_9 / 4_0 / 5_1 | HDR data | not an edit |

Subtitle files (.srt): `import_media paths=['C:/x.srt']` puts them into the media pool. Placing them on a timeline by script crashes
Resolve 21.x, so drag them by hand.

quirks: timeline-import, fcpxml-bundle, srt-append-crash, enum-constants.
