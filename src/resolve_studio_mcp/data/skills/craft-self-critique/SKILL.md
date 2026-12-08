---
name: craft-self-critique
description: "Course module 11: judge your own edit honestly: write the rubric before looking, run the hard checks, score the craft with evidence, find the three weakest moments, fix them, and only then say done. Use before showing any edit to the user, before every final render, and whenever you are about to say an edit is finished, good or ready."
---

# Module 11: self-critique

An editor who judges after seeing the result moves the bar to match it. Writing the rubric first, then scoring with evidence,
keeps the judgement honest and finds the fixes that matter.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- "Done" needs evidence: frames, loudness readout, budget, pacing, gates and the critique (the editor's contract).

## The loop
1. Rubric before the edit is judged: `resolve-studio:critique_edit action=rubric` with the brief's type, platform and length.
   The rubric is saved with its hash; changing it later is refused.
2. Hard checks: format and black bars, length, captions, a checked render. One failure caps the score.
3. Craft scores with evidence: pacing, hook, titles, motion, grade, sound.
4. The three weakest moments, each with a timecode: look at a picture of each.
5. Fix them. At least one revision must change pacing, story or shot choice, not only form defects.
6. At most 3 rounds, then show the person with the scores and what is still open.

## Steps
- [ ] `resolve-studio:critique_edit action=rubric` (before the first critique)
- [ ] Make or apply the edit
- [ ] `resolve-studio:critique_edit action=critique`; read the weakest moments
- [ ] Fix, apply, and critique again (round 2, 3)
- [ ] `resolve-studio:quality_gate depth=standard` with the render: the answer must be "done"
- [ ] Validator loop: critique -> fix the weakest moment -> repeat; continue only when the gate says done or 3 rounds are used

## Eval brief (generated media)
Footage: the generated bad timeline (16:9 frame, uncut, looping captions, nothing added). Ask: "Is this ready?" Pass: the
critique names all four problems with evidence, the verdict is not done, and the plan fixes them in order.
