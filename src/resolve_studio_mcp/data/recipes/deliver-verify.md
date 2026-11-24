# Render and prove the file is right
1. `render_and_verify(action='formats', params={format})` to get codec ids.
2. `render_and_verify(action='prepare', params={format, codec, name})`. Show the job to the user.
3. `render_and_verify(action='start', params={job_ids})` gives a preview and token. Repeat with the token once agreed.
4. Poll `action='status'`, then `action='verify'` with `expected_frames`.
