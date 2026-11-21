# Interchange: moving timelines between Resolve and other apps

## Import
`import_assets(kind='timeline', params={path, name, import_source_clips, source_clips_path})` -> MediaPool.ImportTimelineFromFile.
Formats: AAF, EDL, FCP7 XML, FCPXML, DRT, ADL, OTIO. Into the *current* timeline (AAF only): `call(handle='timeline',
method='ImportIntoTimeline', args=[path, {...}])`. Bins: DRB via `ImportFolderFromFile`.

## Export
`render_and_verify(action='export_timeline', params={format, timeline, path, subtype})`.

| Format | Keeps | Loses / notes |
|---|---|---|
| drt | everything (Resolve's own) | Resolve-only; re-import duplicates media |
| otio | tracks, clips, transitions, markers, metadata | source frames are timecode-absolute; can import empty/offline without TC origin |
| fcpxml (1.8-1.10) | cut, transforms, colour metadata to FCP | clip colour, item/timeline markers; fades (21.1); writes a bundle folder |
| fcp7 | cut, variable speed | clip colour, item markers, some transforms |
| aaf (subtype NEW/EXISTING) | cut, variable speed, audio | clip colour, item markers, transforms |
| edl (subtype CDL/SDL/MISSING_CLIPS/NONE) | single-track cut, dissolves, linear speed | everything else |
| csv / tab / ale / ale_cdl | lists and metadata | not timelines |
| hdr10_a/b, dolby_vision_* | HDR metadata XML | - |

## Subtitles
SRT files import into the Media Pool only (`import_assets(kind='subtitles')`). Appending a subtitle clip by script
crashes 21.x, so this server refuses it. Generate captions with `captions(mode='auto')`.

## Generating a cut list yourself
For a rough cut from known ranges, prefer `rough_cut` (direct API, verified). An OTIO or CMX3600 EDL written by
another tool can be imported with `import_assets(kind='timeline')`; check item counts and offline media afterwards.
