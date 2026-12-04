# Motion rubric

How to judge an animation. Every number here is a default to tune with the user, not a standard.
Measure with `audit_motion`, look with `preview_animation`, and cite the evidence id of the picture in each finding.

| Point | Good | Problem (severity) | Measured by |
|---|---|---|---|
| Coming in | 8 to 16 frames at 24 fps (twice at 50 or 60 fps) | under 4 frames (medium), over 40 frames for a simple move (low) | `audit_motion` in_frames |
| Ease | things that come in end soft (`ease_out`, `cubic_out`); things that go out start soft | constant speed for a title (medium) | eases per piece |
| Last key | flat, unless it overshoots on purpose | a hard stop (low) | last_key_flat |
| Overshoot | 5 to 15 % where the tone is playful; none for serious topics | more than 25 % (medium) | max_overshoot_percent |
| Reading | words rest long enough to read them twice: about 0.35 s per word, at least 1 s | shorter (medium) | readable_seconds |
| Stagger | parts of a group start 2 to 5 frames apart | all at the same frame (low) | stagger_frames |
| Speed | under about 8 % of the picture per frame, or with motion blur | faster without blur (low) | findings |
| Routes | waypoints at constant speed, only the ends eased | slowing down at every waypoint (low) | eases of Center |
| Safe area | titles inside the area of the platform in every frame | outside (high for vertical videos) | `safe_zone`, `preview_animation overlay=...` |
| Picture | no black, frozen or flash frames at cuts; no gap | any of them (high) | `cut_review` flags |
| Sound | no jump of more than 6 dB at a cut without a fade | a jump (medium) | `cut_review` sound |
| Loudness | -14 LUFS and -1 dBTP for the web (confirm with the user) | more than 1 LU off (medium) | `audio_view`, `review action=checks` |

## The loop
1. Plan, edit, check the render (`review action=checks` or `edit_job action=qa`).
2. Look: `preview_animation` for every animated graphic, `cut_review` for every cut, `safe_zone`, `audio_view`.
3. Write a verdict: each finding with severity, timecode, the evidence id, and a fix.
4. Fix, then look again. At most 3 rounds; stop early if the number of findings does not go down.
5. Show the user what is left, honestly.
