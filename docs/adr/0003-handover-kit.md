# ADR 0003: the hand-over kit (Phase H)

Date: 2026-12-08. Status: accepted (the builder's design; the user asked not to be stopped for questions).

## Context
Chat Claude must learn Resolve and this server from the server itself, prove it on generated media, and keep what it learns
between chats, because it cannot write files on the PC (change order 1, section 6).

## Decisions
1. **start_here** is a core tool that assembles one text (rules, chat limits, toolset map, certification level, memory summary,
   open jobs, pending approvals, needs-you items) and exactly ONE next call. Its static part is the single source of the server
   instructions (one function makes both; a test keeps them equal and <= 4,096 characters).
2. **learn levels**: level 1 = a focused card (the first 60 lines of a page), level 2 = the full page, level 3 = the API detail
   (a pointer to `guide` with Class.Method). "quick"/"full" stay as aliases so old calls keep working.
3. **course** exercises and **certify** tasks are generated from seeds by code. The exam pool lives in a Python module that no
   tool returns (files, learn, capabilities and resources never read the package source); exercises and exam tasks share no
   template. Results are stored per (server version, reported model, date); a self-reported model name can only lower trust.
4. **The certification gate** guards begin_work_session and writes on projects that are not scratch projects (MCP_TEST and
   RSMCP_ names are scratch). Setting `require_certification` (default true) turns it off.
5. **memory** is two small JSON files (user, project) in the server's data folder, size-capped, 90-day expiry, a secret filter
   on write. Nothing leaves the PC.
6. **knowledge** extends the technique cards (7.8-7.11): draft -> reproduced -> tested -> approved (by the person through the
   approval broker) -> signed (HMAC with a key file only the server reads). learn and capabilities serve only signed cards; a
   card whose signature does not match is refused as forged. A Resolve or server version change makes a card stale.
7. **Errors that teach** add `what`, `next {tool, args}`, `learn` and `did_you_mean` NEXT TO the existing `code`, `message` and
   `fix`, so no client that reads the old fields breaks.
8. **The claude.ai Skill** (`resolve-studio-editor`) is mostly pointers to tools; a script zips it into `dist/`, and
   `handover action=skill_zip` copies it to `outputs:handover`.
9. Chat-simulator tests (H.9: reaching L2, the ablation, start_here first in >= 9 of 10 chats) need Resolve open and spend the
   user's Claude usage: they are a STOP step, run when the user opens Resolve.

## Consequences
Offline tests cover the tools on the fake Resolve; the certification table and the ablation numbers come from the live STOP.
