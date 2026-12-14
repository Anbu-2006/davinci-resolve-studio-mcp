# Dependency card (R30) for Phase 13: the MCPB validator

**Installed on this development PC on 2026-12-14** after the person's own words ("you have permission for ... installing or
anything ... complete everything on your own"). It is a build-time tool only: it is not shipped in the `.mcpb`, not imported by the
server, and not needed by any user.

| Package | Version | Licence + class | Why | Without it |
|---|---|---|---|---|
| @anthropic-ai/mcpb (npm) | 2.1.2 | MIT, commercial_ok (npm metadata) | `mcpb validate` checks `manifest.json` against the official MCPB schema; `mcpb info` reads the built archive | the manifest is only checked by this repo's own tests |

Where: its own folder `~/.cache/rsmcp-tools/mcpb` (`npm install --prefix`), not global and not in the repo. Remove: delete that
folder. No admin, no driver, no restart. Signing for publication needs the owner's own code-signing certificate; the builder does
not create or store one.
