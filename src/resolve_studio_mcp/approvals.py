"""The approval broker (v0.5.0 W.7, R37): approvals that work while the person is on their phone, and that the AI can never produce.

Every approval is bound to ONE action digest (tool + its arguments + project/timeline), is single use, and expires in 5 minutes.
A call never blocks while it waits: the action answers WAITING_APPROVAL with a request id, and the person approves by
  - the window on the PC (shown in the background; their click is the answer), or
  - a 6-digit code sent to their own channel (an ntfy topic they set; only the code and a short action name are sent), which they
    type into the chat; the AI passes it on with approvals action=confirm_code. 5 wrong codes lock the request.
Then the AI repeats the SAME call: the server finds the approved request for that digest, uses it up, and acts.
There is no 'approve' action for the AI, no argument that approves, and standing permissions are set only in the person's settings.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .errors import ResolveError

TTL_S = 300.0
MAX_WRONG = 5
NTFY_HOST = "https://ntfy.sh/"
CONTROL = ("dry_run", "confirm_token", "idempotency_key", "response_format", "session", "acknowledge_trap")


def digest(tool: str, args: dict[str, Any], context: str = "") -> str:
    keep = {k: v for k, v in args.items() if k not in CONTROL}
    return hashlib.sha256(json.dumps([tool, keep, context], sort_keys=True, default=str).encode("utf-8")).hexdigest()


@dataclass
class Request:
    id: str
    tool: str
    digest: str
    what: str
    cls: int
    created: float
    code_hash: str = ""
    state: str = "waiting"  # waiting -> approved | refused | expired | used | locked
    wrong: int = 0
    how: str = ""
    channels: list[str] = field(default_factory=list)
    detail: str = ""  # the full question, shown ONLY in the window on the PC (never sent to the phone)

    def expired(self) -> bool:
        return time.time() - self.created > TTL_S

    def public(self) -> dict[str, Any]:
        state = "expired" if self.state == "waiting" and self.expired() else self.state
        left = max(0, int(TTL_S - (time.time() - self.created)))
        return {"request": self.id, "tool": self.tool, "what": self.what, "class": self.cls, "state": state, "seconds_left": left,
                "channels": self.channels, "approved_by": self.how or None}  # fmt: skip


class Broker:
    def __init__(
        self,
        notify_target: str = "",
        window: Callable[[str, str], tuple[str, str]] | None = None,
        audit: Callable[..., None] | None = None,
        test_approver: Callable[[str, dict[str, Any]], bool] | None = None,
    ) -> None:
        self.requests: dict[str, Request] = {}
        self.test_approver = test_approver  # ONLY the chat simulator's (RSMCP_CHATSIM=1, repo checkout); never in the .mcpb
        self.lock = threading.Lock()
        self.notify_target = notify_target  # an ntfy topic, set only in the person's settings (sensitive)
        self.window = window
        self.audit = audit or (lambda **_: None)
        self._key = os.urandom(32)

    # ------------------------------------------------------------ the server side
    def require(self, tool: str, args: dict[str, Any], what: str, cls: int = 4, context: str = "", detail: str = "") -> None:
        """Before a class-4 action: pass when an approved request for exactly this call exists (and use it up); otherwise open
        a request and answer WAITING_APPROVAL at once (never block)."""
        d = digest(tool, args, context)
        with self.lock:
            for r in self.requests.values():
                if r.digest == d and r.state == "approved" and not r.expired():
                    r.state = "used"
                    self.audit(event="approval_used", request=r.id, tool=tool, how=r.how)
                    return
            r = next((r for r in self.requests.values() if r.digest == d and r.state == "waiting" and not r.expired()), None)
        if r is None:
            if self.test_approver is not None and self.test_approver(tool, {k: v for k, v in args.items() if k not in CONTROL}):
                self.audit(event="approval_used", tool=tool, how="the chat simulator's test approver (scratch only)")
                return
            r = self.open(tool, d, what, cls, detail)
        raise ResolveError(
            "WAITING_APPROVAL",
            f"{what}: waiting for the person's approval (request {r.id}, {r.public()['seconds_left']} s left).",
            "Tell the person: approve in the window on the PC, or type the 6-digit code they received into this chat "
            f"(then call approvals action=confirm_code request={r.id} code=...). Then repeat exactly the same call.",
            request=r.public(),
        )

    def decide(self, tool: str, args: dict[str, Any], what: str, wait_s: float = 2.0, detail: str = "") -> tuple[str, str]:
        """For the questions that used to block in a window (work sessions, approvals of a brief, imports): ('yes'|'no', how).
        A refusal is told once; an open request answers WAITING_APPROVAL after at most wait_s (the AI repeats the same call)."""
        d = digest(tool, args)
        with self.lock:
            for r in self.requests.values():
                if r.digest == d and r.state == "refused":
                    r.state = "refused_told"
                    return "no", r.how.split(": ", 1)[-1]
        end = time.monotonic() + wait_s
        while True:
            try:
                self.require(tool, args, what, detail=detail)
            except ResolveError as e:
                if e.code != "WAITING_APPROVAL" or time.monotonic() >= end:
                    raise
                time.sleep(0.1)
                with self.lock:
                    r = next((r for r in self.requests.values() if r.digest == d and r.state in ("refused", "unreachable")), None)
                    if r is not None:
                        told, r.state = r.state, ("refused_told" if r.state == "refused" else "expired")
                        return ("no", r.how.split(": ", 1)[-1]) if told == "refused" else ("cannot", "")
                continue
            used = max((r for r in self.requests.values() if r.digest == d and r.state == "used"), key=lambda r: r.created, default=None)
            return "yes", used.how if used else "the chat simulator's test approver"

    def open(self, tool: str, d: str, what: str, cls: int, detail: str = "") -> Request:
        r = Request("ap-" + secrets.token_hex(4), tool, d, what[:200], cls, time.time(), detail=detail[:6000])
        code = f"{secrets.randbelow(1_000_000):06d}"
        r.code_hash = hmac.new(self._key, f"{r.id}:{code}".encode(), hashlib.sha256).hexdigest()
        with self.lock:
            self.requests[r.id] = r
        if self.notify_target:
            r.channels.append("code")
            threading.Thread(target=self._send_code, args=(r, code), daemon=True).start()
        if self.window is not None:
            r.channels.append("pc_window")
            threading.Thread(target=self._ask_window, args=(r,), daemon=True).start()
        self.audit(event="approval_requested", request=r.id, tool=tool, what=r.what, channels=r.channels)
        return r

    def _send_code(self, r: Request, code: str) -> None:
        """Only the code and a short action name leave the PC (never file names, paths or footage)."""
        body = f"resolve-studio: code {code} for '{r.tool}' (request {r.id}, 5 minutes)".encode()
        try:
            req = urllib.request.Request(
                NTFY_HOST + self.notify_target, data=body, headers={"Title": "Approval code", "User-Agent": "resolve-studio-mcp"}
            )
            urllib.request.urlopen(req, timeout=15).close()
        except OSError:
            self.audit(event="approval_code_not_sent", request=r.id)

    def _ask_window(self, r: Request) -> None:
        try:
            answer, words = self.window("resolve-studio asks for your approval", f"{r.detail or r.what}\n\nRequest {r.id}. Approve?")  # type: ignore[misc]
        except Exception:  # noqa: BLE001 - no window: the code channel still works
            return
        with self.lock:
            if r.state == "waiting" and answer == "cannot" and "code" not in r.channels:
                r.state = "unreachable"  # no window and no code channel: nobody can be asked
            if r.state == "waiting" and not r.expired() and answer in ("yes", "no"):  # 'cannot' (no window): the code still works
                r.state, r.how = ("approved", words or "the window on the PC") if answer == "yes" else ("refused", f"the window on the PC: {words}")
        self.audit(event="approval_answer", request=r.id, state=r.state, how=r.how)

    # ------------------------------------------------------------ what the AI may do
    def confirm_code(self, request_id: str, code: str) -> dict[str, Any]:
        with self.lock:
            r = self.requests.get(request_id)
            if r is None:
                raise ResolveError("NOT_FOUND", f"There is no approval request {request_id}.")
            if r.state != "waiting" or r.expired():
                return r.public()
            given = hmac.new(self._key, f"{r.id}:{str(code).strip()}".encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(given, r.code_hash):
                r.state, r.how = "approved", "the code sent to the person"
            else:
                r.wrong += 1
                if r.wrong >= MAX_WRONG:
                    r.state = "locked"
        self.audit(event="approval_code", request=r.id, state=r.state)
        if r.state == "waiting":
            raise ResolveError(
                "NOT_APPROVED", f"That code is not right ({MAX_WRONG - r.wrong} tries left).", "Ask the person to read the code again."
            )
        return r.public()

    def list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [r.public() for r in sorted(self.requests.values(), key=lambda x: -x.created)][:20]

    def status(self, request_id: str) -> dict[str, Any]:
        r = self.requests.get(request_id)
        if r is None:
            raise ResolveError("NOT_FOUND", f"There is no approval request {request_id}.")
        return r.public()

    def void_all(self) -> int:
        with self.lock:
            n = sum(1 for r in self.requests.values() if r.state in ("waiting", "approved"))
            for r in self.requests.values():
                if r.state in ("waiting", "approved"):
                    r.state = "expired"
        return n
