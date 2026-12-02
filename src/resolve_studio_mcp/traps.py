"""The trap ledger: known Resolve problems, attached to the answers of the calls they affect.

A trap in data/quirks.json has "methods" ("Class.Method" names). level "note" adds a known_limitation to the answer;
level "acknowledge" refuses the call unless acknowledge_trap=true.
"""

from __future__ import annotations

from typing import Any

from .errors import ResolveError


class Ledger:
    def __init__(self, entries: list[dict[str, Any]] | None = None) -> None:
        if entries is None:
            from . import knowledge

            entries = knowledge.quirks()
        self.by_method: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            for m in e.get("methods", []):
                self.by_method.setdefault(m, []).append(e)

    def check(self, cls: str, method: str, acknowledged: bool) -> dict[str, str]:
        """{id: what to know} for one call; raises TRAP if it must be acknowledged first."""
        found = self.by_method.get(f"{cls}.{method}", [])
        for e in found:
            if e.get("level") == "acknowledge" and not acknowledged:
                raise ResolveError("TRAP", f"Known problem '{e['id']}': {e['what']}", trap=e["id"], instead=e.get("workaround", ""))
        return {e["id"]: f"{e['what']} {e.get('workaround', '')}".strip() for e in found}

    def needs_acknowledgement(self, methods: frozenset[str]) -> bool:
        return any(e.get("level") == "acknowledge" for m in methods for e in self.by_method.get(m, []))
