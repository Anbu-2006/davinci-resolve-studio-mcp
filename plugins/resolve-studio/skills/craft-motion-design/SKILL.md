---
name: craft-motion-design
description: "Course module 7: motion design principles for titles and graphics: duration ranges, easing (entrances decelerate, exits accelerate), stagger, and keeping expressive motion for key moments. Use when animating any title, logo, callout or graphic, when motion looks cheap, robotic or busy, and before running a motion recipe."
---

# Module 7: motion design

Motion directs attention. Every move should say where to look or what changed; constant movement says nothing and tires the eye.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- The motion-graphics skill has the Fusion how-to and recipes A to P; this module is the why and the taste.

## Principles
- Durations: small UI-like moves 70-200 ms, titles 300-500 ms, big reveals up to about 700 ms (house rule, in line with common
  motion systems' ranges).
- Easing: entrances decelerate (ease out), exits accelerate (ease in); linear only for constant motion like scrolling
  (house rule; `resolve-studio:audit_motion` flags linear keys).
- Stagger: letters or items start 30-60 ms apart (house rule), so a group reads as one gesture.
- Hierarchy of motion: one expressive move per key moment (the hook, the payoff); everything else calm.
- Exit before the cut, or cut on the move; never leave a title half-animated at a cut.

## Recipes
a pop reveal, b fly-in, c kinetic text, d write-on, e logo reveal, k animated captions, l whip pan, n punch-in, o lower third,
p speed ramp (look). Read one: `resolve-studio:learn topic=recipe-a-pop-reveal`.

## Steps
- [ ] Choose the beat that earns expressive motion (usually the hook)
- [ ] `resolve-studio:run_recipe` with the recipe id and the title's composition
- [ ] `resolve-studio:preview_animation` on the title: one picture of the move over time
- [ ] `resolve-studio:audit_motion` on the composition
- [ ] Validator loop: audit -> fix easing, duration or stagger -> repeat until the audit passes

## Eval brief (generated media)
Footage: the walkthrough set. Ask: "Animate the hook title." Pass: an entrance that eases out within 300-500 ms, the audit passes,
no other title moves at the same time.
