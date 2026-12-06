"""Which tools does a real model take? OFF by default: it sends the questions to a model service and costs money.

    set RESOLVE_STUDIO_MCP_MODEL_EVAL=1
    Anthropic:  pip install anthropic, then ant auth login or ANTHROPIC_API_KEY
                python -m tests.evals.tool_selection --limit 200 --part held_out      (283 held-out questions, 45 about motion)
    OpenRouter: set OPENROUTER_API_KEY (only in the environment, never in a file)
                python -m tests.evals.tool_selection --via openrouter --model <model id> --limit 200 --part held_out

Resolve is not touched: the tools answer from the fake Resolve of the tests, and every change stays a dry run.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from .retrieval import QUERIES

HERE = Path(__file__).parent
MODEL = "claude-opus-5-5"
PRICE = {"in": 4.0, "out": 20.0, "read": 0.2, "write": 5.0}  # dollars for a million tokens, December 2026
SWITCH = "RESOLVE_STUDIO_MCP_MODEL_EVAL"
SEARCH = {"capabilities", "guide"}
LOOK = SEARCH | {"status", "state_snapshot", "routes", "api_describe", "activate_toolset"}  # and every tool marked read-only (run fills it in)


class Stopped(Exception):
    """The service said no more (money or key limit): the questions done so far are kept."""


def wanted_tools(wanted: list[str]) -> set[str]:
    """Only tools: a task stands for its tool, a thing of the catalog for the tool that uses it (named beside it)."""
    from resolve_studio_mcp.search import tasks

    by_task = {f"task:{t['id']}": t["tool"] for t in tasks()}
    return {by_task.get(w, w) for w in wanted if ":" not in w or w in by_task}


def ask(client: Any, box: Any, tools: list[dict[str, Any]], system: str, question: str, turns: int = 6) -> dict[str, Any]:
    """One question. Append-only history: the model's blocks go back unchanged."""
    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    calls: list[dict[str, Any]] = []
    usage = {"in": 0, "out": 0, "read": 0, "write": 0}
    stop = ""
    for _ in range(turns):
        r = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium"},
            cache_control={"type": "ephemeral"},
            system=system,
            tools=tools,
            messages=messages,
        )
        usage["in"] += r.usage.input_tokens
        usage["out"] += r.usage.output_tokens
        usage["read"] += r.usage.cache_read_input_tokens or 0
        usage["write"] += r.usage.cache_creation_input_tokens or 0
        stop = r.stop_reason
        if stop != "tool_use":
            break
        messages.append({"role": "assistant", "content": r.content})
        answers = []
        for block in r.content:
            if block.type != "tool_use":
                continue
            args = {**block.input}
            if "dry_run" in args:
                args["dry_run"] = True  # nothing is ever carried out
                args.pop("confirm_token", None)
            try:
                data = box.envelope(block.name, **args)
            except Exception as exc:  # the schema said no, or there is no such tool
                data = {"ok": False, "error": {"code": "BAD_ARGUMENTS", "message": str(exc)[:300]}}
            calls.append({"tool": block.name, "ok": bool(data["ok"]), "code": (data.get("error") or {}).get("code", "")})
            text = json.dumps({k: v for k, v in data.items() if not k.startswith("_")}, ensure_ascii=False)[:6000]
            answers.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": not data["ok"]})
        messages.append({"role": "user", "content": answers})
        if any(c["tool"] not in LOOK for c in calls):
            break  # it has chosen
    return {"calls": calls, "usage": usage, "stop": stop}


class OpenRouter:
    """The same questions through OpenRouter (OpenAI-style tools). Standard library only; the key comes from the environment."""

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, model: str) -> None:
        self.model = model
        self.key = os.environ.get("OPENROUTER_API_KEY", "")
        if not self.key:
            raise SystemExit("Set OPENROUTER_API_KEY in the environment first.")

    def post(self, body: dict[str, Any]) -> dict[str, Any]:
        import urllib.error
        import urllib.request

        data = json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json", "X-Title": "resolve-studio-mcp tool eval"}
        for wait in (5, 15, 45, 0):
            try:
                with urllib.request.urlopen(urllib.request.Request(self.URL, data=data, headers=headers), timeout=180) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                text = exc.read().decode("utf-8", "replace")[:500]
                if exc.code in (429, 502, 503) and wait:
                    time.sleep(wait)
                    continue
                if exc.code in (402, 403):
                    raise Stopped(f"OpenRouter said {exc.code}: {text[:200]}") from None
                raise SystemExit(f"OpenRouter said {exc.code}: {text}") from None
        raise SystemExit("OpenRouter did not answer.")


def openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"type": "function", "function": {"name": t["name"], "description": t["description"][:4000], "parameters": t["input_schema"]}} for t in tools
    ]


def ask_openrouter(client: OpenRouter, box: Any, tools: list[dict[str, Any]], system: str, question: str, turns: int = 8) -> dict[str, Any]:
    """One question through OpenRouter. The cost comes from OpenRouter's own usage numbers."""
    # the tools and the system text are the same for every question: one cache mark on the system text keeps them cached (Anthropic models)
    head = {"role": "system", "content": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]}
    messages: list[dict[str, Any]] = [head, {"role": "user", "content": question}]
    calls: list[dict[str, Any]] = []
    usage = {"in": 0, "out": 0, "read": 0, "write": 0, "dollars": 0.0}
    stop = ""
    for _ in range(turns):
        body = {
            "model": client.model,
            "messages": messages,
            "tools": openai_tools(tools),
            "tool_choice": "auto",
            "max_tokens": 1000,
            "usage": {"include": True},
        }
        r = client.post(body)
        if "choices" not in r or r.get("error"):  # an error can come inside a normal answer
            raise SystemExit(f"OpenRouter answer without choices: {str(r)[:500]}")
        u = r.get("usage") or {}
        usage["in"] += int(u.get("prompt_tokens") or 0)
        usage["out"] += int(u.get("completion_tokens") or 0)
        usage["read"] += int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        usage["dollars"] += float(u.get("cost") or 0.0)
        msg = r["choices"][0]["message"]
        stop = r["choices"][0].get("finish_reason") or ""
        wanted = msg.get("tool_calls") or []
        if not wanted:
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": wanted})
        for call in wanted:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
                if not isinstance(args, dict):
                    raise ValueError("the arguments are not an object")
                if "dry_run" in args:
                    args["dry_run"] = True  # nothing is ever carried out
                    args.pop("confirm_token", None)
                data = box.envelope(name, **args)
            except Exception as exc:  # broken JSON, the schema said no, or there is no such tool
                data = {"ok": False, "error": {"code": "BAD_ARGUMENTS", "message": str(exc)[:300]}}
            calls.append({"tool": name, "ok": bool(data["ok"]), "code": (data.get("error") or {}).get("code", "")})
            text = json.dumps({k: v for k, v in data.items() if not k.startswith("_")}, ensure_ascii=False)[:6000]
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": text})
        if any(c["tool"] not in LOOK for c in calls):
            break  # it has chosen
    return {"calls": calls, "usage": usage, "stop": stop}


def judge(calls: list[dict[str, Any]], wanted: set[str]) -> dict[str, bool]:
    chosen = [c["tool"] for c in calls if c["tool"] not in LOOK]
    # a question about the server itself is answered by one of the looking tools
    right = any(t in wanted for t in chosen) or (not chosen and any(c["tool"] in wanted for c in calls))
    return {
        "wrong_tool": not right,
        "invalid_params": any(c["code"] == "BAD_ARGUMENTS" for c in calls),
        "did_not_search": not any(c["tool"] in SEARCH for c in calls),
    }


def cost(rows: list[dict[str, Any]]) -> float:
    """OpenRouter says the cost itself; for Anthropic it is counted from the tokens."""
    return sum(r["usage"]["dollars"] if "dollars" in r["usage"] else sum(r["usage"][k] * PRICE[k] / 1e6 for k in PRICE) for r in rows)


def run(client: Any, part: str, limit: int, most: float) -> dict[str, Any]:
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.index import CapabilityIndex
    from tests.conftest import Box

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        box = Box(Path(tmp), CapabilityIndex.load(Config.from_env().data_dir / "index"), enable_ui=False, enable_script=False)
        listed = asyncio.run(box.server.list_tools())
        tools = [{"name": t.name, "description": t.description or "", "input_schema": t.inputSchema} for t in sorted(listed, key=lambda t: t.name)]
        LOOK.update(t.name for t in listed if t.annotations and t.annotations.readOnlyHint)  # looking around is not choosing
        for question, wanted, kind in QUERIES[part][:limit]:
            asking = ask_openrouter if isinstance(client, OpenRouter) else ask
            try:
                row = asking(client, box, tools, box.server.instructions or "", question)
            except Stopped as exc:
                print(f"Stopped after {len(rows)} questions: {exc}")
                break
            rows.append({"question": question, "kind": kind, **row, **judge(row["calls"], wanted_tools(wanted))})
            print(f"{'  ' if not rows[-1]['wrong_tool'] else 'X '}{question} -> {[c['tool'] for c in row['calls']]}", flush=True)
            if cost(rows) > most:
                print(f"Stopped: {cost(rows):.2f} dollars are more than --max-dollars {most}.")
                break
        box.rt.conn.shutdown()
    n = max(1, len(rows))
    rates = {k: round(sum(r[k] for r in rows) / n, 3) for k in ("wrong_tool", "invalid_params", "did_not_search")}
    rates["calls_per_task"] = round(sum(len(r["calls"]) for r in rows) / n, 2)
    return {
        "on": time.strftime("%Y-%m-%d"),
        "model": getattr(client, "model", MODEL),
        "part": part,
        "n": len(rows),
        **rates,
        "dollars": round(cost(rows), 2),
        "failing": [r for r in rows if r["wrong_tool"] or r["invalid_params"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--part", default="held_out", choices=["tune", "held_out", "fresh"])
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--max-dollars", type=float, default=5.0)
    ap.add_argument("--via", default="anthropic", choices=["anthropic", "openrouter"])
    ap.add_argument("--model", default="", help="OpenRouter model id, for example the one named in docs/EVAL_REPORT.md")
    a = ap.parse_args()
    if os.environ.get(SWITCH) != "1":
        print(f"This is off. It sends questions to a model service and costs money. To allow it: set {SWITCH}=1")
        return 1
    if a.via == "openrouter":
        if not a.model:
            print("Name the model: --model <OpenRouter model id>")
            return 1
        client: Any = OpenRouter(a.model)
    else:
        import anthropic

        client = anthropic.Anthropic()
    result = run(client, a.part, a.limit, a.max_dollars)
    out = HERE / "model_results"
    out.mkdir(exist_ok=True)  # not in git: transcripts
    (out / f"{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in result.items() if k != "failing"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
