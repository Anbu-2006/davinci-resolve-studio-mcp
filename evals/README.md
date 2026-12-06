# Evals (v0.5.0 Phase 1)

Measure before writing big docs: the curriculum (Phase 7) and the hand-over kit (Phase H) must beat these numbers.

| Part | What |
|---|---|
| `briefs/*.yaml` | 14 editing tasks on generated media (4 held out: b03, b05, b09, b13 - never used while tuning). Made by `make_briefs.py`. |
| `brief.schema.json` | What a brief must say (gates, budgets, pacing band, rubric, proof). |
| `run.py` | The harness: runs a brief through the chat simulator (primary) or Claude Code headless (`--mode code`), then checks the gates itself. |
| `chatsim/` | The chat simulator (see its README). |
| `../plugins/resolve-studio/evals/` | The same briefs as `claude plugin eval` cases (prompt + an LLM grader). |

## Judging (1.3)

- A single edit is judged by the **deterministic gates** (checked by `run.py` through the server's own tools, never from the AI's
  words) plus **the user's score (1-5)**. The user scores a 10% spot-check of every run.
- An AI judge (3 samples per edit, z-scored) is used ONLY to compare whole versions over the suite (regression). It is weak on
  single edits and never decides a pass.
- A gate whose check comes with a later phase is `not_checked` with the reason, never `pass`.

## Running

    python evals/run.py b02_estate_reel_captions --dry-run            # what would run (makes the test media once)
    python evals/run.py b02_estate_reel_captions                       # chat simulator
    python evals/run.py --all --skip-held-out --only b01_walkthrough_reel_song b02_estate_reel_captions b04_talking_head_short \
        b06_promo_with_footage b07_motion_promo_no_footage b14_fix_bad_edit --mode code --out evals/baseline_0.4.1.json \
        --server-src .inventory/v041/src                                # the 0.4.1 baseline (code mode); repeat without --mode for chatsim

Needs: Resolve Studio open with MCP_TEST (most briefs), ffmpeg. Every run spends Claude usage.

Plugin evals (1.4): `claude plugin eval plugins/resolve-studio --no-publish --mocks off --allow-tools "mcp__*" --runs 1` - ALWAYS
`--no-publish` (the command publishes its report to claude.ai by default; R29: never publish).
