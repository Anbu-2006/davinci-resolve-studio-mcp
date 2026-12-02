# Name title at the bottom
1. `insert_element kind='fusion_title' name='Text+' text='Anna Lee' style={...} timecode='01:00:05:00'` with Size 0.05 and Center [0.3, 0.15].
2. Put it on a higher track: `set_item items=['ti:...'] track=2`.
3. Fade it: `set_item items=['ti:...'] fade_in=12 fade_out=12`. Then look with export_current_frame.
