# Render and prove the file is right
1. `get_render_info what='options'` for presets; `get_render_info what='codecs' format='mp4'` for codecs.
2. `render_timeline preset='H.264 Master' file_name='final'`.
3. `render_timeline job_id='...'` until finished. Tell the user the check result.
