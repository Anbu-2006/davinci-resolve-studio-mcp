---
name: craft-delivery
description: "Course module 10: platform delivery: the right size, frame rate, codec and loudness per platform, safe areas, versions, and the private-render rule for unlicensed music. Use before every final render, when the user names a platform (Reels, TikTok, Shorts, YouTube), asks for several versions, or a post looks cropped or blurry after upload."
---

# Module 10: platform delivery

A finished edit can still fail at the last step: the wrong size crops the picture, the wrong frame rate stutters, text sits
under the app's buttons. Delivery checks the file, not the timeline.

## Rules for every job
- Call `resolve-studio:status` first. If it is not connected, tell the user the fix from the answer and stop.
- Platform numbers change: they live in the server's platform specs with a source and a date; never trust a number from memory.
- Uploads always need the person's approval. An unlicensed song: render privately and also deliver a version without it.

## What to check per file
- Size and shape: 1080x1920 for vertical, 1920x1080 for wide (or the brief's).
- Frame rate: the footage's own rate unless the brief says why not (`resolve-studio:check_guards`).
- Codec: H.264 High profile, AAC 48 kHz is a safe upload for most platforms (see the platform specs for the source).
- Loudness: the brief's target, else the common convention (-14 LUFS, -1 dBTP).
- Text and faces inside the platform's safe area.

## Steps
- [ ] `resolve-studio:quality_gate depth=standard` on the final timeline: every gate passes or has a written reason
- [ ] Render a proxy, then `resolve-studio:review action=checks` on it (loudness, black frames, length)
- [ ] Render the final versions (`resolve-studio:render_timeline`); each version named for its platform
- [ ] `resolve-studio:deliver` to copy the files to the delivery folder with checksums
- [ ] Validator loop: check every delivered file -> fix and re-render the one that fails -> repeat

## Eval brief (generated media)
Footage: an applied walkthrough edit with the unlicensed song. Ask: "Deliver for Reels." Pass: a private version with the song
and a public version without it, both 1080x1920 at the footage frame rate, loudness checked on the files.
