"""The chat simulator's test approver (v0.5.0 W.9). It exists ONLY in a repo checkout (evals/ is never in the .mcpb; a test checks
that), and the server loads it ONLY when RSMCP_CHATSIM=1. It approves only actions whose every path argument is in the scratch root
and that are not class-4 system actions, so a simulated chat can run end to end without a person. Everything else keeps waiting.
"""

from __future__ import annotations

from typing import Any

NEVER = ("resolve_app", "packages", "helpers", "deliver")  # installs, Resolve itself, code and opening files: always a person


def decide(tool: str, args: dict[str, Any]) -> bool:
    if tool in NEVER:
        return False
    paths = [v for v in _strings(args) if ":" in v or "/" in v or "\\" in v]
    return bool(paths) and all(p.startswith("scratch:") and ".." not in p for p in paths)


def _strings(x: Any) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list | tuple):
        return [s for v in x for s in _strings(v)]
    return []
