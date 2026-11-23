# Captions from speech (Studio)
1. `captions(mode='auto')` shows the plan; repeat with `dry_run=false`. It returns a job_id.
2. Poll `async_jobs(action='status', params={job_id})`.
3. Count the subtitle items with `state_snapshot()`: Resolve's own return value is not reliable.
4. To use a ready-made SRT: `captions(mode='srt', path=...)`, then drag it to a subtitle track by hand.
