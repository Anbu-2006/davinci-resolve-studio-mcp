"""Dry-run plans and the single-use tokens that let exactly that plan run."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .errors import ResolveError


class PlanStop(ResolveError):
    """Raised in plan mode at the point where the first change would happen. Nothing was changed."""

    def __init__(self, action: str, **details: Any) -> None:
        super().__init__("PLAN", action)
        self.details = {"action": action, **details}


@dataclass
class Claim:
    checksum: str
    destructive: bool  # the plan showed a deletion or overwrite, so the run may do it
    expires: float
    comps: dict[str, str] = field(default_factory=dict)  # Fusion compositions as the dry run saw them


def checksum(tool: str, args: dict[str, Any], project: str | None, state: Any) -> str:
    """Identifies one request on one project and one timeline in one state."""
    text = json.dumps([tool, args, project, state], sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Tokens:
    def __init__(self, ttl: float = 300.0) -> None:
        self.ttl = ttl
        self._secret = os.urandom(32)
        self._claims: dict[str, Claim] = {}
        self._lock = threading.Lock()

    def issue(self, check: str, destructive: bool, comps: dict[str, str] | None = None) -> str:
        expires = time.time() + self.ttl
        token = hmac.new(self._secret, f"{check}:{expires}:{destructive}:{os.urandom(8).hex()}".encode(), hashlib.sha256).hexdigest()[:32]
        with self._lock:
            now = time.time()
            self._claims = {t: c for t, c in self._claims.items() if c.expires > now}
            self._claims[token] = Claim(check, destructive, expires, dict(comps or {}))
        return token

    def take(self, token: str) -> Claim:
        """Use up a token (also when the request then turns out to be different)."""
        with self._lock:
            claim = self._claims.pop(token, None)
        if claim is None or claim.expires < time.time():
            raise ResolveError("TOKEN_INVALID", "This confirm_token is unknown, already used, or older than five minutes.")
        return claim

    @staticmethod
    def match(claim: Claim, check: str) -> None:
        if not hmac.compare_digest(claim.checksum, check):
            raise ResolveError("PLAN_MISMATCH", "The request or the timeline is not the same as in the dry run.")
