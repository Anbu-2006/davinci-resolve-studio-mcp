"""W.7 approval broker (R37): approvals bound to one action, single use, 5 minutes, never from the AI, never blocking."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import approvals
from resolve_studio_mcp.approvals import Broker
from resolve_studio_mcp.errors import ResolveError


def broker(window_answer: str | None = None) -> tuple[approvals.Broker, dict[str, str]]:
    sent: dict[str, str] = {}
    done = threading.Event()

    def window(title: str, text: str) -> tuple[str, str]:
        done.set()
        return (window_answer or "cannot", "")

    b = approvals.Broker(notify_target="rsmcp-test-topic", window=window if window_answer else None)
    b._send_code = lambda r, code: sent.__setitem__(r.id, code)  # type: ignore[method-assign]  # never sent anywhere in tests
    b.done = done  # type: ignore[attr-defined]
    return b, sent


def waiting(b: approvals.Broker, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    with pytest.raises(ResolveError) as e:
        b.require(tool, args, f"Run {tool}")
    assert e.value.code == "WAITING_APPROVAL"
    return e.value.extra["request"]


def test_waiting_never_blocks_and_a_code_approves_only_its_own_action() -> None:
    b, sent = broker()
    t0 = time.monotonic()
    a = waiting(b, "packages", {"action": "install", "package": "cuda12_libs"})
    assert time.monotonic() - t0 < 1 and a["state"] == "waiting" and a["channels"] == ["code"]
    assert waiting(b, "packages", {"action": "install", "package": "cuda12_libs", "dry_run": False})["request"] == a["request"]  # same action
    other = waiting(b, "packages", {"action": "install", "package": "whisper_large_v3"})
    assert other["request"] != a["request"]
    b.confirm_code(a["request"], sent[a["request"]])
    with pytest.raises(ResolveError):  # the code of A never approves B
        b.require("packages", {"action": "install", "package": "whisper_large_v3"}, "x")
    b.require("packages", {"action": "install", "package": "cuda12_libs"}, "x")  # approved: passes once
    assert waiting(b, "packages", {"action": "install", "package": "cuda12_libs"})["request"] != a["request"]  # single use


def test_wrong_codes_lock_and_old_codes_expire(monkeypatch: pytest.MonkeyPatch) -> None:
    b, sent = broker()
    r = waiting(b, "deliver", {"action": "open", "file": "outputs:a.mp4"})
    for _ in range(approvals.MAX_WRONG - 1):
        with pytest.raises(ResolveError):
            b.confirm_code(r["request"], "000000" if sent[r["request"]] != "000000" else "111111")
    assert b.confirm_code(r["request"], "999999" if sent[r["request"]] != "999999" else "123456")["state"] == "locked"
    assert b.confirm_code(r["request"], sent[r["request"]])["state"] == "locked"  # even the right code no longer works
    r2 = waiting(b, "deliver", {"action": "reveal", "file": "outputs:a.mp4"})
    monkeypatch.setattr(approvals, "TTL_S", 0.0)
    time.sleep(0.05)  # Windows clocks tick in ~15 ms steps
    assert b.confirm_code(r2["request"], sent[r2["request"]])["state"] == "expired"


def test_the_pc_window_approves_in_the_background() -> None:
    b, _ = broker(window_answer="yes")
    r = waiting(b, "packages", {"action": "remove", "package": "whisper_large_v3"})
    assert "pc_window" in r["channels"]
    assert b.done.wait(5)  # type: ignore[attr-defined]
    time.sleep(0.1)
    assert b.status(r["request"])["state"] == "approved" and b.status(r["request"])["approved_by"] == "the window on the PC"
    b.require("packages", {"action": "remove", "package": "whisper_large_v3"}, "x")


def test_the_ai_has_no_way_to_approve() -> None:
    names = {n for n in dir(approvals.Broker) if not n.startswith("_")}
    assert names == {"require", "decide", "open", "confirm_code", "list", "status", "void_all"}  # none of them approves for the AI
    assert "approve" not in " ".join(names)
    b, _ = broker()
    r = waiting(b, "packages", {"action": "install", "package": "cuda12_libs", "approved": True})  # an argument never approves
    assert r["state"] == "waiting" and b.void_all() == 1


def test_the_tool_requests_and_confirms_a_code(box: Any) -> None:
    b = box(approval_ntfy_topic="rsmcp-test")
    sent: dict[str, str] = {}
    b.rt.broker._send_code = lambda r, code: sent.__setitem__(r.id, code)  # captured, never sent in tests
    args = {"action": "install", "package": "whisper_large_v3"}
    r = b.call("approvals", action="request", tool_name="packages", tool_args=args)["request"]
    assert r["channels"][:1] == ["code"]
    assert (
        b.code("approvals", action="confirm_code", request=r["request"], code="000000" if sent[r["request"]] != "000000" else "111111")
        == "NOT_APPROVED"
    )
    ok = b.call("approvals", action="confirm_code", request=r["request"], code=sent[r["request"]])
    assert ok["request"]["state"] == "approved" and "Repeat exactly the same call" in ok["next"]


def test_the_chatsim_test_approver_is_scratch_only_and_never_in_the_extension(monkeypatch: Any) -> None:
    import importlib.util
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import build_mcpb

    assert not any("evals" in n or "approver" in n for n in build_mcpb.contents())  # absent from the .mcpb
    from resolve_studio_mcp.engine import chatsim_approver

    monkeypatch.delenv("RSMCP_CHATSIM", raising=False)
    assert chatsim_approver() is None  # off unless RSMCP_CHATSIM=1
    monkeypatch.setenv("RSMCP_CHATSIM", "1")
    decide = chatsim_approver()
    assert decide is not None and importlib.util.find_spec("resolve_studio_mcp") is not None
    assert decide("files_change", {"action": "copy", "path": "scratch:a.mp4", "to": "scratch:b.mp4"})
    assert not decide("files_change", {"action": "copy", "path": "work:a.mp4", "to": "scratch:b.mp4"})
    assert not decide("files_change", {"path": "scratch:../work/a.mp4"})
    assert not decide("packages", {"action": "install", "package": "scratch:x"})  # installs: always a person
    assert not decide("render_timeline", {"timeline": "tl:1"})  # no scratch path: a person
    b = Broker(test_approver=decide)
    b.require("files_change", {"path": "scratch:a", "dry_run": False}, "copy")  # passes at once
    with pytest.raises(ResolveError):
        b.require("files_change", {"path": "work:a"}, "copy")


def test_decide_never_blocks_and_the_same_call_passes_after_the_yes() -> None:
    gate = threading.Event()

    def window(title: str, text: str) -> tuple[str, str]:
        gate.wait(5)  # the person is slow
        return "yes", "clicked"

    b = Broker(window=window)
    t0 = time.monotonic()
    with pytest.raises(ResolveError) as e:
        b.decide("ask_person", {"text": "Start a session?"}, "Start a session?", wait_s=0.3)
    assert e.value.code == "WAITING_APPROVAL" and time.monotonic() - t0 < 2  # never blocks
    gate.set()
    for _ in range(50):
        if b.list()[0]["state"] == "approved":
            break
        time.sleep(0.05)
    assert b.decide("ask_person", {"text": "Start a session?"}, "Start a session?") == ("yes", "clicked")  # the SAME call, once
    gate.clear()
    with pytest.raises(ResolveError):
        b.decide("ask_person", {"text": "Start a session?"}, "Start a session?", wait_s=0.1)  # used up: asks again


def test_nobody_to_ask_is_cannot_and_a_no_is_told_once() -> None:
    assert Broker(window=lambda t, x: ("cannot", "")).decide("ask_person", {"text": "x"}, "x") == ("cannot", "")
    assert Broker(window=lambda t, x: ("no", "too long")).decide("ask_person", {"text": "x"}, "x") == ("no", "too long")


def test_a_standing_permission_lets_short_renders_pass(box: Any) -> None:
    b = box(projects=["*"])
    assert b.code("render_timeline", format="mp4", codec="H264", file_name="a", wait_seconds=10) == "CONFIRMATION_REQUIRED"  # nobody to ask
    b.rt.config.allow_renders = True
    assert b.call("render_timeline", format="mp4", codec="H264", file_name="a", wait_seconds=10)["ok"]  # allow_renders: no question
    assert "approval_standing" in b.rt.safety.audit_path.read_text(encoding="utf-8")
    assert b.code("render_timeline", quick_export="YouTube", upload=True, wait_seconds=10) == "CONFIRMATION_REQUIRED"  # upload: always asked
