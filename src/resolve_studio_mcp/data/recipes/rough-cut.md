# Rough cut: turn a list of good moments into a new timeline
1. `find(kind='clips')` to get clip handles.
2. `rough_cut(cuts=[{clip, in, out}, ...])` shows the plan. `out` is exclusive.
3. Show the plan to the user, then repeat with `dry_run=false`. The old timelines are not touched.
4. Check `verify.status`, then `export_frame(frame=0)`.
