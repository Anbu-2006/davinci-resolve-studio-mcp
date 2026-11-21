# Deliver page: render queue, presets, Quick Export, interchange export

| Feature | Sub-features / options | Tool |
|---|---|---|
| Formats and codecs | GetRenderFormats {format: ext}; GetRenderCodecs(ext) {description: codec id} - setters need the id | `render_and_verify(action='formats', params={format:'mov'})` |
| Render job | preset, format+codec, TargetDir, CustomName (never ''), MarkIn/MarkOut (absolute frames), SelectAllFrames, resolution, FrameRate, VideoQuality, audio codec/bit depth/sample rate, ExportAlpha, colour/gamma tags, H.264/H.265 profile, subtitles (BurnIn/EmbeddedCaptions/SeparateFile), unique filenames, frame handles, data burn-in | `render_and_verify(action='prepare', params={...})` (job read back from the queue) |
| Render mode | individual clips (0) / single clip (1) | `call(handle='project', method='SetCurrentRenderMode')` |
| Start / stop | StartRendering(job ids) - confirmed; StopRendering | `render_and_verify(action='start')`, `call(handle='project', method='StopRendering')` |
| Progress | GetRenderJobStatus (CompletionPercentage; status text is localised) | `render_and_verify(action='status')` |
| Prove the file | exists, size, ffprobe codec/size/frames | `render_and_verify(action='verify', params={job_id, expected_frames})` |
| Presets | list, load, save as new, update, delete; import/export preset files; Quick Export flag | `find(kind='render_presets')`, `call(handle='project', method='LoadRenderPreset')` |
| Quick Export | RenderWithQuickExport(preset, {TargetDir, CustomName, VideoQuality, EnableUpload}) - async; poll GetRenderWithQuickExportStatus | `call(handle='project', ...)` |
| Burn-in | LoadBurnInPreset per project / item; import/export burn-in presets | `call` |
| Timeline interchange | OTIO, DRT, EDL (+CDL/SDL/missing clips), AAF (new/existing), FCP7 XML, FCPXML 1.8-1.10, CSV/TAB, ALE, HDR10, Dolby Vision XML | `render_and_verify(action='export_timeline', params={format})` |
| Still frames | ExportCurrentFrameAsStill, ExportFrame | `export_frame` |
| Photo delivery | SetPhotoRenderSettings, RenderPhotosWithQuickExport | guide('photo') |

## Not scriptable (21.2)
GetRenderSettings (read the job back instead), Render in Place, remote render management, YouTube/Vimeo account
setup. guide('quirks'): render-settings-carry-over, start-rendering-false, localized-status, render-codec-ids,
render-setters-switch-page, render-close-wedge, fcpxml-bundle.
