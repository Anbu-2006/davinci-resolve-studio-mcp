# Approvals

Some actions change the PC, not only Resolve (installs, opening files on screen, restarting Resolve, uploads). They need the person.

- The tool answers WAITING_APPROVAL with a request id. Tell the person how to approve: the window on the PC, or the code sent to
  their phone (they type it into the chat; then call `approvals action=confirm_code`).
- Then repeat EXACTLY the same call. The approval is bound to that call, used once, and expires after 5 minutes.
- No reply means no. Never type an approval for the person and never click for them.
- Standing permission: short renders can pass without a question when the person turned 'Allow renders' on; uploads always ask.
