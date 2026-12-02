# Design

## Parts
| File | Job |
|---|---|
| `bootstrap.py` | environment, Python check, logging to stderr and a file |
| `connection.py` | one worker thread, time limits, reconnect; loads Resolve's library only if Resolve is running |
| `engine.py` | `Ctx.api`, the only way a tool calls Resolve; finding objects; reading back |
| `safety.py` | allow-list, write paths, audit log, known crashers |
| `validation.py` | argument types, checked against Resolve's API file on this PC |
| `indexer.py`, `index.py` | read Resolve's own API file and documentation into a local index |
| `registry.py` | `@tool`, toolsets, and which methods a tool uses (read from its source) |
| `toolsets/` | one module per toolset |
| `server.py` | MCP: tools, resources, prompts, answers, stdio and HTTP |
| `coverage.py` | writes API_COVERAGE.md |
| `knowledge.py`, `data/` | page guides, recipes, known problems |
| `setup_cli.py` | checks and settings for AI apps |

## Order of checks in `Ctx.api`
1. Does the object have this method, and does Resolve's API file list it? If not: `NOT_SUPPORTED_IN_THIS_VERSION`.
2. Do the arguments fit?
3. What kind of call is it? `safe`, `nav` (moves the view), `export` (writes a file), `write`, `destructive`.
4. Read-only mode, write paths, files that would be overwritten.
5. Is the open project on the allow-list? Save and back it up before its first change.
6. Every change: dry run first, then the single-use token of exactly that plan (`plans.py`). Deleting needs a plan that showed the deletion.
7. Is it a call known to crash Resolve?
8. Call, log, and write the audit entry.

A read-only tool cannot make a changing call even by mistake.

## Decisions
- Names instead of ids: tools accept handles, exact names, `current` and `selected`. Handles work after a restart.
- `hasattr` alone is not trusted: Resolve's bridge can return something for any name, so the method must be callable and listed.
- Long jobs wait 45 seconds at most by default, report progress, and go on in Resolve. Many AI apps stop a call after 60 seconds.
- Resolve translates status words, so percent, error and the finished file decide.
- Answers are short JSON in one text block. Pictures are JPEG under about 700 KB.
- Input schemas have no unions, because some AI apps cannot read them.
- Two fixes for the MCP library 1.x live in `server.py`: a cancelled call no longer stops the server, and unknown arguments are errors.
  The library is kept below version 2 because 2.x has no FastMCP class of this form.

## Not done on purpose
No patching, injection or memory access. No closing of Resolve. No Python execution. No network requests.
