"""Which tools does a real model take? OFF by default: it sends the questions to Anthropic and costs money.

    pip install anthropic
    set RESOLVE_STUDIO_MCP_MODEL_EVAL=1     (and ant auth login, or ANTHROPIC_API_KEY)
    python -m tests.evals.tool_selection --limit 200 --part held_out      (283 held-out questions, 45 of them about motion)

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
LOOK = SEARCH | {"status", "state_snapshot", "routes", "api_describe", "activate_toolset"}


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


def judge(calls: list[dict[str, Any]], wanted: set[str]) -> dict[str, bool]:
    chosen = [c["tool"] for c in calls if c["tool"] not in LOOK]
    # a question about the server itself is answered by one of the looking tools
    right = any(t in wanted for t in chosen) or (not chosen and any(c["tool"] in wanted for c in calls))
    return {"wrong_tool": not right, "invalid_params": any(c["code"] == "BAD_ARGUMENTS" for c in calls), "did_not_search": not any(c["tool"] in SEARCH for c in calls)}


def cost(rows: list[dict[str, Any]]) -> float:
    return sum(r["usage"][k] * PRICE[k] / 1e6 for r in rows for k in PRICE)


def run(client: Any, part: str, limit: int, most: float) -> dict[str, Any]:
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.index import CapabilityIndex
    from tests.conftest import Box

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        box = Box(Path(tmp), CapabilityIndex.load(Config.from_env().data_dir / "index"), enable_ui=False, enable_script=False)
        listed = asyncio.run(box.server.list_tools())
        tools = [{"name": t.name, "description": t.description or "", "input_schema": t.inputSchema} for t in sorted(listed, key=lambda t: t.name)]
        for question, wanted, kind in QUERIES[part][:limit]:
            row = ask(client, box, tools, box.server.instructions or "", question)
            rows.append({"question": question, "kind": kind, **row, **judge(row["calls"], wanted_tools(wanted))})
            print(f"{'  ' if not rows[-1]['wrong_tool'] else 'X '}{question} -> {[c['tool'] for c in row['calls']]}", flush=True)
            if cost(rows) > most:
                print(f"Stopped: {cost(rows):.2f} dollars are more than --max-dollars {most}.")
                break
        box.rt.conn.shutdown()
    n = max(1, len(rows))
    rates = {k: round(sum(r[k] for r in rows) / n, 3) for k in ("wrong_tool", "invalid_params", "did_not_search")}
    rates["calls_per_task"] = round(sum(len(r["calls"]) for r in rows) / n, 2)
    return {"on": time.strftime("%Y-%m-%d"), "model": MODEL, "part": part, "n": len(rows), **rates, "dollars": round(cost(rows), 2), "failing": [r for r in rows if r["wrong_tool"] or r["invalid_params"]]}


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--part", default="held_out", choices=["tune", "held_out", "fresh"])
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--max-dollars", type=float, default=5.0)
    a = ap.parse_args()
    if os.environ.get(SWITCH) != "1":
        print(f"This is off. It sends questions to Anthropic and costs money. To allow it: set {SWITCH}=1")
        return 1
    import anthropic

    result = run(anthropic.Anthropic(), a.part, a.limit, a.max_dollars)
    out = HERE / "model_results"
    out.mkdir(exist_ok=True)  # not in git: transcripts
    (out / f"{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in result.items() if k != "failing"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
