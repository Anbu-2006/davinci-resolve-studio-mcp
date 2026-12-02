# Rough cut from good moments
1. `list_media properties=['Duration','FPS']` to get the clips.
2. Show the user the list of moments. out_frame is the first frame that is not used.
3. `append_clips clips=[...] new_timeline='Rough cut'`. Other timelines are not touched.
4. `get_timeline timeline='Rough cut'`, then look at some shots with export_frame, then project_backup.
