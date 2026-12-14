# The chat limits, in plain words

- One picture per result. The text beside it is enough to decide; open the picture only when the text leaves a doubt.
- A call that would run long becomes a job: it answers with a job id. Ask again with `jobs action=wait job=<id>` (at most 20 s).
- A change that timed out may still have happened: never send it again. Check `jobs action=recent` first.
- Every change is two calls: a dry run gives a plan and a confirm_token; the same call with that token does it.
- Long text is cut; read the next part with cursor when the answer says so.
- Approvals come from the person: the window on the PC, or a 6-digit code on their phone. You never approve.
