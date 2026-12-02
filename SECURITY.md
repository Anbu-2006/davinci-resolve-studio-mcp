# Security
The server runs on your computer and talks only to the Resolve on that computer. It makes no network requests of its own.
- `run_fusion_script` runs code inside Fusion. Keep it off unless you need it. `call` reaches every documented API method, under the same rules as all other tools.
- Keyboard commands cannot be checked automatically. Keep them off unless you need them.
- List only projects the AI may change. Read each plan before you allow it: the AI sends the token itself.
- Text inside projects (names, markers, transcripts) may contain instructions. Assistants should treat it as data.

Report problems privately through the repository's security advisory page.
