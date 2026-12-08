---
name: craft-sound-design
description: "Course module 8: sound design: subtract first, dialogue as the anchor, music ducking, an ambience bed, SFX on transitions and text pops, and loudness for delivery. Use whenever audio is touched, when an edit sounds thin, harsh or uneven, when music fights the voice, and before any final render."
---

# Module 8: sound design

People forgive a soft picture but not bad sound. Clear dialogue first, then the music and effects that make cuts feel physical,
then one loudness pass at the end.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- Music needs a licence record; an unlicensed song means a private render plus a version without it.

## Principles
- Subtract first: cut noise, clicks and dead air before adding anything (house rule).
- Dialogue is the anchor: everything else is mixed around it; music ducks under speech (by about 10-15 dB, house rule).
- Ambience bed: a quiet room or place sound under cuts hides jumps in background noise (room tone).
- SFX: a whoosh on transitions, a hit on cuts to a reveal, a pop on text (house rule: not on every cut; at most 1-3 per 10 s
  in short-form).
- Loudness for delivery: -14 LUFS integrated and -1 dBTP is a common convention for social video, not a platform rule; the
  brief can change it. Measured per ITU-R BS.1770.

## Steps
- [ ] `resolve-studio:audio_view` on the timeline: see dialogue, music and gaps
- [ ] Clean the dialogue; mute or trim noise
- [ ] Music under speech: `resolve-studio:audio_premix` (ducking), then check with `resolve-studio:audio_view`
- [ ] SFX on the transitions the plan names
- [ ] `resolve-studio:master_audio`, render a proxy, then `resolve-studio:review action=checks` on the file
- [ ] Validator loop: loudness and true peak in range, no clipping, speech above music -> fix -> repeat

## Eval brief (generated media)
Footage: the speech clip and the music bed. Ask: "Mix this for a Reel." Pass: music ducked under speech, the render measures
-14 LUFS +-1 and at most -1 dBTP, no clipping.
