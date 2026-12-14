---
name: resolve-studio-editor
description: "Edits video in DaVinci Resolve on the user's PC through the resolve-studio tools: Reels, timelines, cuts, colour grade, captions, sound, render. Use for any Resolve or video edit request."
---

# Editing in DaVinci Resolve with resolve-studio

The resolve-studio tools run on the user's PC and control DaVinci Resolve Studio. They are deferred: load them with tool search
(search "resolve-studio") before the first call.

## Always first
1. Call `start_here`. It returns the rules, the chat limits, a map of the tools, what is remembered about the user, open jobs and
   approvals, and exactly ONE next call. Follow its `next`.
2. Unsure how to do something? `capabilities` with the user's own words, or `learn` with a topic (level 1 is a short card).

## The rules
{rules}

## The chat limits
{limits}

## How to approach any edit
brief -> footage (`understand_footage`) -> plan (`plan_edit`) -> build (`edit_file`) -> look and listen -> critique
(`critique_edit`) -> deliver (`quality_gate` must say "done"). `learn topic=approach` has the details.

## Memory
The user's style and the project's decisions are kept by the server: `memory action=read`. Write what the user tells you to
remember with `memory action=note` (never secrets).

## When something goes wrong
- A call cut at about 60 s: the work goes on as a job. Check `jobs action=recent`; never send a timed-out change again.
- WAITING_APPROVAL: tell the user how to approve (the window on the PC or the code on their phone), then repeat the same call.
- Missing feature or a bug: `handover action=report_gap` records it for the developer.

More: [rules](references/rules.md), [chat limits](references/chat-limits.md), [approvals](references/approvals.md),
[troubleshooting](references/troubleshooting.md).
