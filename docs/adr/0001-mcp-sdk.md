# ADR 0001: MCP SDK for v0.5.0

Date: 2026-12-07. Status: decided (re-check at Phase 13).

## Decision
Stay on the Python SDK **mcp 1.x (>=1.30,<2)** for the v0.5.0 release. Do not port to mcp 2.x in this release.

## Facts (probe 0.3, docs/PROBE_0.5.0.md)
- mcp 2.3.0 installs on Python 3.10, 3.12 and 3.13 (Requires-Python >=3.10, MIT). It renames FastMCP to `mcp.server.MCPServer`,
  moves types to `mcp-types`, and removes `mcp.server.fastmcp` (which our server.py uses, including its internals
  `func_metadata.ArgModelBase` and `shared.session.RequestResponder`).
- A client on mcp **2.3.0** (protocol 2026-07-28) connected to our 1.x server over stdio: it negotiated **2025-11-25**, listed 46
  tools and called `status` without error (`scripts/sdk2_client_check.py`). So both protocol generations can use the server today.
- Whether the Claude desktop app accepts a 2.x server is not measured (a user test).

## Why
1. Chat Claude is the first client (change order 1, R34/R35): it must not rely on anything 2026-07-28 adds (Tasks, the new
   elicitation shape), so 2.x brings the first client nothing.
2. 2026-07-28 clients already work with the 1.x server (negotiation to 2025-11-25).
3. A port rewrites the server's core (850 lines that use SDK internals) with no user-visible gain, and its desktop-app
   compatibility is unproven; the risk lands on the hand-over.
4. Deprecated parts the build prompt asks us to avoid are already avoided: no sampling, no roots use, no MCP-level logging
   (logs go to stderr and files).

## Consequences
- pyproject keeps `mcp>=1.30,<2`. The job-handle pattern (async_jobs, jobs) stays; Tasks come when the SDK and the chat support them.
- Acceptance 2's "both protocol versions pass" is met by the 2.x client check above; it becomes a CI-optional script (needs uv).
- Re-check at Phase 13: if the desktop app is proven on a 2.x build and 1.x is no longer maintained, port then (one module).
