# Vertical version for Reels, Shorts, TikTok
1. `reframe_timeline width=1080 height=1920`.
2. If clips are left: `get_job_status job='smart_reframe'`, then `reframe_timeline items=[...]` with still_to_do.
3. Check shots with view_frame; correct with `set_item items=['ti:...'] properties={...}` (Pan, ZoomX, ZoomY).
4. `render_timeline format='mp4' codec='H264' settings={...}`.
