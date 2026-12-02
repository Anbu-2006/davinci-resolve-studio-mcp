# Deliver page: render
Toolset: render (presets are in advanced).

| What | Tool |
|---|---|
| Everything in one call, with a check of the file | `render_timeline preset='H.264 Master' file_name='final'` |
| Queue and progress | `get_render_info what='queue'` |
| Formats, codecs, presets, sizes | `get_render_info what='codecs' format='mp4'` |
| Only the settings | `set_render format='mp4' codec='H264' folder='...'` |
| Queue: add, start, stop, delete | `render_jobs action='add'` |
| Quick Export | `render_timeline quick_export='YouTube'` |
| Render presets, burn-in presets | `presets kind='render' action='list'` |
| Timeline files for other apps | `timeline_files action='export' format='xml'` |

A render that takes longer than wait_seconds goes on in Resolve: call `render_timeline job_id='...'` again.
An existing file is only overwritten with confirm=true. Uploading also needs confirm=true.

## Not possible by script
Reading the current render settings, Render in Place, remote rendering, setting up accounts.

quirks: render-settings-carry-over, start-rendering-false, localized-status, render-codec-ids, render-setters-switch-page, render-close-wedge.
