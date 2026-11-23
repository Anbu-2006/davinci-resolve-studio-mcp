# Remove dead air from a talking-head clip
1. `project_backup(action='create')`.
2. `find(kind='items', track='audio')`.
3. `audio_cleanup(action='ripple_delete_silence', item=<handle>, options={'threshold': -35, 'minimumToStrip': 12})`.
4. Repeat with `dry_run=false`, then with the `confirm_token` from the preview.
5. `state_snapshot(depth=2)` to see the new cuts.
