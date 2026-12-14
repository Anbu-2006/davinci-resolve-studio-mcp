"""Chat simulator proxy (v0.5.0 1.6a): sits between Claude Code and this MCP server over stdio and makes Claude Code see what a
Claude CHAT sees (the desktop app chat, or a cloud chat linked to the PC):

- no server instructions in initialize; no resources and no prompts (their lists come back empty);
- no _meta "anthropic/alwaysLoad" on tools (chats load every tool by tool search);
- the server is told the client is local-agent-mode-resolve-studio 1.0.0, protocol 2025-11-25, with no elicitation, no sampling, no tasks;
- a tool call that takes longer than 55 s is answered with the chat's error ("did not respond within 60s ... may still be running")
  while the server's call keeps running (its late answer is dropped);
- only the FIRST image of a result arrives, and structuredContent next to an image is dropped;
- every call is logged with its time (JSON lines).

    python proxy.py --log <file.jsonl> -- <server command and args>

Measured facts behind these rules: docs/BUILD_PROMPT_v0.5.0_CHANGE_1.md section 1 (a linked cloud chat, 2026-12-06/07).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

CUT_SECONDS = 55.0
CHAT_CLIENT = {"name": "local-agent-mode-resolve-studio", "version": "1.0.0"}
CHAT_PROTOCOL = "2025-11-25"
CUT_TEXT = "Tool call did not respond within 60s. The tool may still be running there; check before you run it again."


# ------------------------------------------------------------------------------------ pure transforms (tested on their own)
def client_to_server(msg: dict[str, Any]) -> dict[str, Any]:
    """initialize: present the chat's client (no elicitation, sampling, tasks or roots changes)."""
    if msg.get("method") == "initialize":
        params = dict(msg.get("params") or {})
        params["clientInfo"] = dict(CHAT_CLIENT)
        params["protocolVersion"] = CHAT_PROTOCOL
        params["capabilities"] = {"roots": {"listChanged": False}}  # the linked chat reported roots=true, everything else false
        return {**msg, "params": params}
    return msg


def answer_locally(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Requests a chat never makes successfully: answered here, never sent to the server."""
    method = msg.get("method", "")
    if "id" not in msg:
        return None
    empty = {"resources/list": {"resources": []}, "resources/templates/list": {"resourceTemplates": []}, "prompts/list": {"prompts": []}}
    if method in empty:
        return {"jsonrpc": "2.0", "id": msg["id"], "result": empty[method]}
    if method in ("resources/read", "prompts/get"):
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"{method} is not available in this chat"}}
    return None


def server_to_client(msg: dict[str, Any], method: str | None) -> dict[str, Any]:
    """Results the chat would not get as they are: instructions, resources/prompts capabilities, alwaysLoad, extra images."""
    result = msg.get("result")
    if not isinstance(result, dict):
        return msg
    if method == "initialize":
        result = {k: v for k, v in result.items() if k != "instructions"}
        caps = {k: v for k, v in (result.get("capabilities") or {}).items() if k not in ("resources", "prompts", "completions", "logging")}
        result["capabilities"] = caps
    elif method == "tools/list":
        tools = []
        for t in result.get("tools", []):
            t = dict(t)
            meta = {k: v for k, v in (t.get("_meta") or {}).items() if k != "anthropic/alwaysLoad"}
            if meta:
                t["_meta"] = meta
            else:
                t.pop("_meta", None)
            tools.append(t)
        result = {**result, "tools": tools}
    elif method == "tools/call":
        content = result.get("content") or []
        images = [c for c in content if c.get("type") == "image"]
        if images:
            first = images[0]
            content = [c for c in content if c.get("type") != "image" or c is first]
            result = {k: v for k, v in result.items() if k != "structuredContent"}
            result["content"] = content
    return {**msg, "result": result}


def images_in(msg: dict[str, Any]) -> int:
    result = msg.get("result")
    return sum(1 for c in (result.get("content") or []) if c.get("type") == "image") if isinstance(result, dict) else 0


def smoke_evidence(tool: str | None, args: dict[str, Any], msg: dict[str, Any]) -> dict[str, Any]:
    """Log only the fields the smoke scorer needs, never codes, media names or raw results."""
    if tool not in {"confirm_selftest", "slow_echo", "jobs", "status"}:
        return {}
    result = msg.get("result") or {}
    body = result.get("structuredContent")
    if not isinstance(body, dict):
        body = {}
        for block in result.get("content") or []:
            if block.get("type") == "text":
                try:
                    decoded = json.loads(block.get("text", ""))
                except (TypeError, ValueError):
                    continue
                if isinstance(decoded, dict):
                    body = decoded
                    break
    proof = {}
    if body.get("ok") is False:
        proof["tool_ok"] = False
    if isinstance(body.get("result"), dict):
        body = body["result"]
    if tool == "confirm_selftest":
        proof["correct"] = body.get("correct") is True and body.get("pictures_reach_the_ai") is True
    if tool == "status":
        proof["resolve_closed"] = body.get("connected") is False and body.get("resolve_process_running") is False
    if tool == "slow_echo":
        proof.update(background=args.get("background") is True, asked_for=body.get("asked_for"))
    if tool == "jobs":
        proof.update(wait=args.get("action") == "wait", wait_seconds=args.get("seconds", 20))
    if tool in {"slow_echo", "jobs"} and isinstance(job := body.get("job"), dict):
        proof.update(job_id=job.get("id"), job_state=job.get("state"))
    return proof


def cut_answer(request_id: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": CUT_TEXT}], "isError": True}}


# ------------------------------------------------------------------------------------ the proxy
class Proxy:
    def __init__(self, server_cmd: list[str], log: Path | None, cut_seconds: float = CUT_SECONDS) -> None:
        self.child = subprocess.Popen(server_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, bufsize=0)
        self.cut_seconds = cut_seconds
        self.pending: dict[Any, dict[str, Any]] = {}  # id -> {method, tool, args, t0}
        self.cut: set[Any] = set()
        self.lock = threading.Lock()
        self.out_lock = threading.Lock()
        self.log_file = log.open("a", encoding="utf-8") if log else None

    def log(self, **row: Any) -> None:
        if self.log_file:
            self.log_file.write(json.dumps({"t": round(time.time(), 3), **row}, ensure_ascii=False) + "\n")
            self.log_file.flush()

    def to_client(self, msg: dict[str, Any]) -> None:
        with self.out_lock:
            sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    def to_server(self, msg: dict[str, Any]) -> None:
        assert self.child.stdin is not None
        self.child.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        self.child.stdin.flush()

    def from_client(self) -> None:
        for line in sys.stdin:
            if not line.strip():
                continue
            msg = json.loads(line)
            local = answer_locally(msg)
            if local is not None:
                self.log(dir="local", method=msg.get("method"), id=msg.get("id"))
                self.to_client(local)
                continue
            if "id" in msg and "method" in msg:
                params = (msg.get("params") or {}) if msg["method"] == "tools/call" else {}
                with self.lock:
                    self.pending[msg["id"]] = {"method": msg["method"], "tool": params.get("name"),
                                               "args": params.get("arguments") or {}, "t0": time.monotonic()}  # fmt: skip
            self.to_server(client_to_server(msg))
        self.child.terminate()

    def from_server(self) -> None:
        assert self.child.stdout is not None
        for raw in self.child.stdout:
            if not raw.strip():
                continue
            msg = json.loads(raw)
            if "id" in msg and "method" in msg:  # a request from the server (elicitation, sampling ...): the chat cannot answer
                self.log(dir="server_request_refused", method=msg["method"])
                self.to_server({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "not supported by this client"}})
                continue
            rid = msg.get("id")
            with self.lock:
                info = self.pending.pop(rid, None)
                was_cut = rid in self.cut
                self.cut.discard(rid)
            if was_cut:
                self.log(dir="late_answer_dropped", id=rid, tool=(info or {}).get("tool"))
                continue
            method = info["method"] if info else None
            out = server_to_client(msg, method)
            if info:
                error = bool((out.get("result") or {}).get("isError")) or "error" in out
                proof = {} if error else smoke_evidence(info["tool"], info["args"], out)
                self.log(dir="call", method=method, tool=info["tool"], id=rid, seconds=round(time.monotonic() - info["t0"], 2),
                         images_in=images_in(msg), images_out=images_in(out), error=error, **proof)  # fmt: skip
            self.to_client(out)

    def watchdog(self) -> None:
        while self.child.poll() is None:
            now = time.monotonic()
            with self.lock:
                late = [
                    rid for rid, p in self.pending.items() if p["method"] == "tools/call" and now - p["t0"] > self.cut_seconds and rid not in self.cut
                ]
                for rid in late:
                    self.cut.add(rid)
                    self.pending[rid]["method"] = "tools/call(cut)"
            for rid in late:
                self.log(dir="cut", id=rid, after=self.cut_seconds)
                self.to_client(cut_answer(rid))
            time.sleep(0.5)

    def run(self) -> None:
        threading.Thread(target=self.from_server, daemon=True).start()
        threading.Thread(target=self.watchdog, daemon=True).start()
        self.from_client()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--log", type=Path, default=None)
    p.add_argument("--cut", type=float, default=CUT_SECONDS)
    p.add_argument("server", nargs=argparse.REMAINDER)
    a = p.parse_args()
    cmd = a.server[1:] if a.server and a.server[0] == "--" else a.server
    if not cmd:
        p.error("give the server command after --")
    # MCP stdio is UTF-8 even when Windows pipes default to a legacy code page.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    Proxy(cmd, a.log, a.cut).run()


if __name__ == "__main__":
    main()
