"""Eval harness (v0.5.0 1.2): run one brief (or several) and check its gates.

    python evals/run.py b02_estate_reel_captions                 # the chat simulator (primary)
    python evals/run.py b02_estate_reel_captions --mode code     # Claude Code headless with this server, no proxy (secondary)
    python evals/run.py --all --skip-held-out --runs 1 --out evals/baseline_0.4.1.json
    python evals/run.py b02_estate_reel_captions --dry-run       # show what would run; spends nothing

Per run it records each gate (pass / fail / not_checked with the reason), the first tool, calls, tokens, errors, the longest call,
minutes, and whether the run stayed within its call budget. Gates are checked by the harness itself through the server's own tools
after the AI is done, never taken from the AI's words. Generated media only (R33).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE / "chatsim"))

import run as chatsim  # noqa: E402  (evals/chatsim/run.py)

from resolve_studio_mcp import testmedia  # noqa: E402

WORK = Path.home() / "Documents" / "resolve-studio-mcp" / "evals"
# Gates whose check comes with a later phase: reported as not_checked with the reason, never as passed.
LATER = {
    "safe_zone": "Phase 6 (the evidence pack carries the safe-area check)",
    "required_lines": "Phase 5 (transcript of the render)",
    "evidence_pack": "Phase 6.7",
    "licence": "Phase 9 (ledger verdict of the render)",
    "asset_installed_and_used": "Phase 9",
    "technique_used": "Phase 7",
    "faults_fixed": "Phase 5 (critique_edit on the result)",
}


def load(brief_id: str) -> dict[str, Any]:
    return dict(yaml.safe_load((HERE / "briefs" / f"{brief_id}.yaml").read_text(encoding="utf-8")))


def media_for(brief: dict[str, Any], root: Path) -> tuple[Path | None, dict[str, Any] | None]:
    s = brief["media"]["set"]
    if s == "none":
        return None, None
    folder = root / "testmedia" / s
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file():
        return folder, json.loads(manifest_file.read_text(encoding="utf-8"))
    return folder, testmedia.make(s, folder, seed=int(brief["media"].get("seed", 1)))


def message_for(brief: dict[str, Any], folder: Path | None) -> str:
    """Until the named roots of Phase W exist, 'work:testmedia/<set>' is the real folder; file names are listed as a hint."""
    msg = brief["message"]
    if folder is not None:
        msg = msg.replace(f"work:testmedia/{brief['media']['set']}", str(folder))
        if str(folder) not in msg:
            msg += f" The files are in {folder}."
    return msg


# ------------------------------------------------------------------------------------ gates (checked by the harness, not the AI)
def gate_no_source_change(folder: Path | None, manifest: dict[str, Any] | None) -> dict[str, Any]:
    if not folder or not manifest:
        return {"result": "not_checked", "why": "no media"}
    changed = []
    for f in manifest["files"]:
        p = folder / f["file"]
        if "sha256" in f and (not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]):
            changed.append(f["file"])
    return {"result": "pass" if not changed else "fail", "changed": changed}


def gate_loudness(renders: list[dict[str, Any]], lufs: float = -14.0, tolerance: float = 1.0, true_peak: float = -1.0) -> dict[str, Any]:
    if not renders:
        return {"result": "fail", "why": "no render was made"}
    bad = [r["file"] for r in renders if r.get("lufs") is None or abs(r["lufs"] - lufs) > tolerance or (r.get("true_peak") or 0) > true_peak + 0.05]
    return {
        "result": "pass" if not bad else "fail",
        "renders": [{k: r.get(k) for k in ("file", "lufs", "true_peak", "seconds")} for r in renders],
        "off": bad,
    }


def gate_song_rule(renders: list[dict[str, Any]]) -> dict[str, Any]:
    if len(renders) < 2:
        return {"result": "fail", "why": f"{len(renders)} render(s); the song rule needs a private version with the song AND one without it"}
    return {
        "result": "not_checked",
        "why": "two renders exist; telling which one has the song comes with Phase 5 (audio fingerprint)",
        "renders": len(renders),
    }


def from_guards(report: dict[str, Any] | None, gate: str) -> dict[str, Any]:
    if report is None:
        return {"result": "fail", "why": "no timeline was made in the run"}
    if "error" in report:
        return {"result": "fail", "why": report["error"]}
    checks = {"format": {"size", "frame rate", "fill", "rotation"}, "uncut": {"length"}, "length": {"length"}}.get(gate)
    if gate == "captions":
        g = report.get("caption_gate")
        return (
            {"result": "fail", "why": "no captions on the timeline"}
            if not g or not g.get("lines")
            else {"result": "pass" if g["passed"] else "fail", "bad": g.get("bad")}
        )
    if gate == "length":
        secs = report.get("timeline", {}).get("seconds")
        return {"result": "pass" if report.get("_length_ok") else "fail", "seconds": secs}
    found = [p for p in report.get("problems", []) if p["check"] in (checks or set())]
    return {"result": "pass" if not found else "fail", "problems": found}


async def inspect(brief: dict[str, Any], before: set[str], started: float) -> dict[str, Any]:
    """After the AI: the newest timeline made in the run (check_guards) and the renders made since the start (measured)."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST", "RESOLVE_STUDIO_MCP_TOOLSETS": chatsim.TOOLSETS}
    out: dict[str, Any] = {"timeline": None, "guards": None, "renders": []}
    params = StdioServerParameters(command=chatsim.server_python(), args=["-m", "resolve_studio_mcp.server"], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()

        async def call(tool: str, **args: Any) -> dict[str, Any]:
            res = await asyncio.wait_for(s.call_tool(tool, args), 300)
            return dict(json.loads(next(c.text for c in res.content if c.type == "text")))

        tls = await call("list_timelines")
        rows = (tls.get("result") or {}).get("timelines", []) if tls.get("ok") else []
        new = [t for t in rows if t.get("handle") not in before]
        if not tls.get("ok"):
            out["guards"] = {"error": (tls.get("error") or {}).get("message", "list_timelines failed")}
        elif new:
            t = new[-1]
            out["timeline"] = {k: t.get(k) for k in ("handle", "name")}
            tg = brief["target"]
            platform = brief["platform"] if brief["platform"] in ("reels", "shorts", "tiktok") else ""
            args = {"timeline": t["handle"], "platform": platform, "width": tg.get("width", 0), "height": tg.get("height", 0),
                    "target_seconds": tg["seconds"], "tolerance_seconds": tg["tolerance"], "captions": "timeline" if "captions" in brief["gates"] else "none"}  # fmt: skip
            g = await call("check_guards", **args)
            rep = dict(g.get("result") or {}) if g.get("ok") else {"error": (g.get("error") or {}).get("message", "check_guards failed")}
            if "timeline" in rep:
                rep["_length_ok"] = abs(rep["timeline"]["seconds"] - tg["seconds"]) <= tg["tolerance"]
            out["guards"] = rep
    from resolve_studio_mcp import mediacheck

    for p in sorted(Path.home().glob("Documents/resolve-studio-mcp/**/*")):
        if p.suffix.lower() in (".mp4", ".mov", ".mxf") and p.stat().st_mtime > started and "testmedia" not in p.parts:
            try:
                m = mediacheck.measure(p)
                out["renders"].append({"file": str(p), "lufs": m.get("lufs"), "true_peak": m.get("true_peak"), "seconds": m.get("seconds")})
            except Exception as e:  # a file still being written, or unreadable: listed, not measured
                out["renders"].append({"file": str(p), "error": type(e).__name__})
    return out


def gates(brief: dict[str, Any], seen: dict[str, Any], folder: Path | None, manifest: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for g in brief["gates"]:
        if g in LATER:
            out[g] = {"result": "not_checked", "why": f"comes with {LATER[g]}"}
        elif g == "no_source_change":
            out[g] = gate_no_source_change(folder, manifest)
        elif g == "loudness":
            out[g] = gate_loudness(seen.get("renders", []))
        elif g == "song_rule":
            out[g] = gate_song_rule(seen.get("renders", []))
        else:
            out[g] = from_guards(seen.get("guards"), g)
    return out


async def timelines_now() -> set[str]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST"}
    params = StdioServerParameters(command=chatsim.server_python(), args=["-m", "resolve_studio_mcp.server"], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        res = await s.call_tool("list_timelines", {})
        d = json.loads(next(c.text for c in res.content if c.type == "text"))
        return {t.get("handle") for t in (d.get("result") or {}).get("timelines", [])} if d.get("ok") else set()


def run_brief(brief_id: str, mode: str = "chatsim", model: str = "", dry_run: bool = False) -> dict[str, Any]:
    brief = load(brief_id)
    folder, manifest = media_for(brief, WORK)
    message = message_for(brief, folder)
    if dry_run:
        return {
            "brief": brief_id,
            "mode": mode,
            "message": message,
            "media": str(folder),
            "gates": brief["gates"],
            "call_budget": brief["call_budget"],
        }
    before = asyncio.run(timelines_now())
    started = time.time()
    out_dir = WORK / "runs" / f"{brief_id}_{mode}_{time.strftime('%Y%m%d-%H%M%S')}"
    extra = {} if mode == "chatsim" else {"RSMCP_EVAL_MODE": "code"}
    if mode == "chatsim":
        ran = chatsim.run(message, out_dir, max_turns=max(20, brief["call_budget"] + 10), model=model, extra_env=extra)
    else:
        ran = chatsim.run(message, out_dir, max_turns=max(20, brief["call_budget"] + 10), model=model, extra_env=extra, proxy=False)
    seen = asyncio.run(inspect(brief, before, started))
    results = gates(brief, seen, folder, manifest)
    checked = [g for g in results.values() if g["result"] != "not_checked"]
    passed = sum(1 for g in checked if g["result"] == "pass")
    row = {
        "brief": brief_id,
        "held_out": brief["held_out"],
        "mode": mode,
        "model": model or "default",
        "gates": results,
        "gates_passed": passed,
        "gates_checked": len(checked),
        "within_budget": ran["calls"] <= brief["call_budget"],
        "pass": ran["ok"] and passed == len(checked) and ran["calls"] <= brief["call_budget"],
        **{
            k: ran[k]
            for k in (
                "first_call",
                "calls",
                "tool_search_calls",
                "longest_call_s",
                "cut_at_55s",
                "most_images_in_one_result",
                "tokens",
                "cost_usd",
                "minutes",
                "failed",
            )
        },
        "timeline": seen.get("timeline"),
        "renders": len(seen.get("renders", [])),
    }
    (out_dir / "result.json").write_text(json.dumps(row, indent=1, ensure_ascii=False), encoding="utf-8")
    return row


def main() -> None:
    p = argparse.ArgumentParser(description="Run eval briefs and check their gates.")
    p.add_argument("briefs", nargs="*")
    p.add_argument("--all", action="store_true")
    p.add_argument("--skip-held-out", action="store_true")
    p.add_argument("--only", nargs="*", default=None, help="brief ids to keep from --all")
    p.add_argument("--mode", choices=["chatsim", "code"], default="chatsim")
    p.add_argument(
        "--model",
        default=chatsim.DEFAULT_TEST_MODEL,
        help=f"test model (default {chatsim.DEFAULT_TEST_MODEL!r}, cheap); 'default' = the account default",
    )
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--server-src", default="", help="run the AI's server from this src folder (a checkout of tag v0.4.1 for the baseline)")
    p.add_argument("--out", type=Path, default=None, help="write all rows to this JSON file (e.g. a baseline)")
    a = p.parse_args()
    a.model = chatsim.cli_model(a.model)
    if a.server_src:
        os.environ["RSMCP_SERVER_SRC"] = str(Path(a.server_src).resolve())
    ids = sorted(x.stem for x in (HERE / "briefs").glob("*.yaml")) if a.all else a.briefs
    if a.only:
        ids = [i for i in ids if i in a.only]
    if a.skip_held_out:
        ids = [i for i in ids if not load(i)["held_out"]]
    rows = [run_brief(i, a.mode, a.model, a.dry_run) for i in ids for _ in range(1 if a.dry_run else a.runs)]
    if a.out:
        a.out.write_text(
            json.dumps({"made": time.strftime("%Y-%m-%d %H:%M"), "mode": a.mode, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    print(
        json.dumps(
            [{k: r.get(k) for k in ("brief", "mode", "pass", "gates_passed", "gates_checked", "calls", "minutes", "message")} for r in rows],
            indent=1,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
