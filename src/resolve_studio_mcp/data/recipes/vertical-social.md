# Vertical version of a timeline
1. `social_reformat(width=1080, height=1920)` shows the plan; repeat with `dry_run=false`.
2. Poll `async_jobs(action='status', params={job_id})` until done.
3. For each handle in `pending_items`: `ai_ops(op='smart_reframe', target=<handle>, dry_run=false)`, one at a time.
4. `export_frame` on several shots to check the framing.
