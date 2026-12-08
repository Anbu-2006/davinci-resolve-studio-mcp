---
name: craft-colour
description: "Course module 9: colour: white balance and exposure first, shot matching, the skin-tone line, one look across the edit, per-room white balance for interiors, HDR phone footage, and stabilizing before grading. Use for any grade, when shots do not match, skin looks wrong, interiors look orange or blue, or HDR footage looks flat or clipped."
---

# Module 9: colour

A grade first makes shots look like they belong together, then gives them one mood. Skipping the balance step makes every look
fight the footage.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- The color-grade skill has the Resolve how-to; this module is the order and the judgement.

## Order (each step has its check)
1. Stabilize shaky shots before grading (house rule: the crop changes the frame you grade).
2. HDR phone clips (HLG): the project must be colour managed; see the footage report's `hdr` flag.
3. White balance and exposure per shot: neutral greys, highlights not clipped (`resolve-studio:scopes`).
4. Interiors: white balance per room, because each room has its own light (house rule).
5. Shot match to the hero shot (`resolve-studio:compare`).
6. Skin tones near the skin-tone line on the vectorscope (a widely taught colourist convention).
7. One look over everything (warm and clean for homes, house rule), then check the skin again.

## Steps
- [ ] `resolve-studio:understand_footage action=report`: note dark, bright and HDR shots
- [ ] Balance each shot: `resolve-studio:apply_grade`, then `resolve-studio:scopes`
- [ ] Match to the hero shot with `resolve-studio:compare`
- [ ] Apply the one look; check skin on the vectorscope again
- [ ] Validator loop: scopes and compare on every shot -> fix outliers -> repeat until they match

## Eval brief (generated media)
Footage: the vertical HLG clip and the walkthrough clip. Ask: "Grade these to match." Pass: the HLG clip is colour managed and
not clipped, both shots match in the comparison, one look on both.
