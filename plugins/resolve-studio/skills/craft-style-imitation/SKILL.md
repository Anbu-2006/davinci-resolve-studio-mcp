---
name: craft-style-imitation
description: "Course module 12: learn a style from a reference video and use its numbers (cut rate, shot lengths, hook versus body, colour, loudness) without copying its media; trends with an expiry date. Use when the user says 'make it like this video', shares a reference or a creator's style, or asks what is trending."
---

# Module 12: style imitation and trends

A style is a set of measurable habits: how often it cuts, how the hook differs from the body, how it looks and sounds. Copying
the numbers gives the feel; copying the media is not allowed.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- A reference is measured, never copied: the style profile holds numbers only, never the reference's pictures or sound.
- A linked video follows the tutorial rules: learn from it, never copy it; credit with the link.
- Trends expire: a trend note carries its date and is ignored after 14 days (house rule); the person picks licensed audio in
  the app.

## Steps
- [ ] Put the reference file in the work folder (the person downloads it; the server does not)
- [ ] `resolve-studio:understand_footage action=style` on it; read cuts per minute, hook versus body, colour and loudness
- [ ] Plan with it: `resolve-studio:plan_edit` with the style profile (its cut rate is copied)
- [ ] Critique against it: `resolve-studio:critique_edit action=rubric` with the style profile, then critique
- [ ] Validator loop: pacing within +-15 % of the reference -> fix -> repeat

## What the numbers mean
| Number | Read it as |
|---|---|
| cuts_per_minute | the overall pace to match |
| hook_cuts_per_5s vs body_cuts_per_5s | how much busier the opening is |
| shot_median_s | the typical shot length |
| luma_median, saturation_median | bright and colourful, or dark and muted |
| loudness_lufs | how loud it was mastered |

## Eval brief (generated media)
Footage: the walkthrough clip as the reference and the walkthrough set as material. Ask: "Cut it like this reference." Pass: the
style profile exists with numbers only, the plan's cut rate is within +-15 % of it, the pacing row passes against it.
