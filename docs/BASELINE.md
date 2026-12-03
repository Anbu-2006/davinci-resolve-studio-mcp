# Baseline: one pop-in title with version 0.3.0

The job: "Put a pop-in title 'HELLO' on V2 at 2 s for 3 s, with ease-out overshoot, and look at it."

Measured on 2026-12-04 with `python scripts/baseline_pop.py` (real Resolve Studio 21.2.0.6, project MCP_TEST) and
`python scripts/baseline_pop.py --fake` (the stand-in from the tests).

| | Stand-in | Real Resolve |
|---|---|---|
| Calls | 14 | 14 |
| Refused calls | 0 | 0 |
| V1 unchanged | yes | yes |
| Title on V2 at 2 s | yes | yes |
| Real easing (curve handles) | not possible | not possible |
| Motion visible in one picture | no, three single pictures | no, three single pictures |

## The 14 calls

| # | Tool | Why |
|---|---|---|
| 1 | status | Is Resolve there? |
| 2 | state_snapshot | Handle of the timeline |
| 3 | capabilities | How to do it |
| 4, 5 | insert_element | Put the title on V2 (dry run, then for real) |
| 6, 7 | set_item | Make it 3 s long (dry run, then for real) |
| 8 | activate_toolset | Load the Fusion tools |
| 9 | get_fusion | Find the text tool |
| 10, 11 | edit_fusion | Three keys on Size (dry run, then for real) |
| 12, 13, 14 | export_frame | Look at three moments |

This is the shortest way that works. An AI that searches more, or changes the timing once, needs more calls.

## What was wrong with it

- The keys are straight lines. The overshoot is only a third key, not a curve.
- Fusion keeps one extra key at the current frame.
- Three single pictures do not show the motion.
- The search puts a fixed value first for "keyframe opacity of a clip on the edit page" (`set_item`, opacity 50).

## What was already right in 0.3.0

Some problems in the request for 0.4.0 were solved before this baseline (commit 62de221): `insert_element` has `track` and `timecode`, and V1 is not
cut or moved. It has no length, and it gives a length of 5 s.
