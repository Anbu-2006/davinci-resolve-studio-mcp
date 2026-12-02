# Cut dead air out of a talking head
1. project_backup, then `manage_timeline action='duplicate' name='Tight'` to keep the original.
2. `get_audio timeline='current'` to find the audio clips.
3. `edit_audio action='remove_silence' items=[...] threshold_db=-35`. Show the preview, then confirm.
4. `get_timeline` to see the new cuts.
