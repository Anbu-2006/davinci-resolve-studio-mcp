---
name: craft-pacing
description: "Course module 4: pacing: cut-rate bands per video type, the longest static hold, shot-length spread, cutting on music bars and beats, and speed ramps. Use when an edit feels slow, rushed or monotonous, when cutting to music, when matching a reference video's rhythm, or before calling any edit done."
---

# Module 4: pacing

Pace is how often something new happens. Too slow and attention leaves; too even and the edit feels mechanical; too fast and
nothing lands. Measuring it turns "feels slow" into numbers that can be fixed.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- Bands come from a reference video (its style profile) when the user gives one, otherwise from the genre playbook; both are
  "proposal" numbers until measured from good references.

## The numbers
| Measure | Where it comes from | Fix |
|---|---|---|
| Cuts per minute in the band | `resolve-studio:quality_gate` (pacing band) | add or remove cuts in the slow or rushed part |
| Cuts per 10 s window | same table (`per_10s`) | the hook window is busier than the body |
| Longest static hold | same table | a hold over the limit needs a push-in or punch-in (recipe n) |
| Cuts on beats | `resolve-studio:critique_edit` with beats | move cuts to the nearest beat, within 2 frames |
| Shot-length spread | same | vary it: long-short-short-long reads as rhythm (house rule) |

## Steps
- [ ] With a reference: `resolve-studio:understand_footage action=style` on it, then use its style profile
- [ ] Music: `resolve-studio:analyze action=beats` on the music file (needs the beat package; else cut on bars by ear)
- [ ] `resolve-studio:quality_gate depth=standard` and read the pacing band row
- [ ] Change durations in the edit file (shorter shots in the hook, a breath before the payoff)
- [ ] Speed ramps: the API has no retime curves; write them as a hand step for the person (recipe p shows the look)
- [ ] Validator loop: re-run the gate -> fix the windows outside the band -> repeat until the pacing row passes

## Eval brief (generated media)
Footage: the walkthrough set and the music bed (120 BPM). Ask: "Cut it to the music." Pass: the pacing row passes, at least
70 % of cuts within 2 frames of a beat, no static hold over 3 s without motion.
