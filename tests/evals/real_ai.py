"""A real AI does real editing jobs: Claude Code headless (claude -p) with only this server, on the project MCP_TEST, with your own
footage. OFF by default: it uses your Claude account, it changes MCP_TEST, and YOU must be at the computer to answer the approval windows.

    set RESOLVE_STUDIO_MCP_REAL_AI_EVAL=1
    python -m tests.evals.real_ai --footage "D:/my clips" --tasks 1,2 --runs 3
    python -m tests.evals.real_ai --smoke          # one short read-only run: checks that the harness works

The footage folder needs (by name): talk.* (a talking clip of 60 s or more), screen.* (a screen recording), logo.png, music.* (a song you
may use), product.* (a product clip). Only your own or licensed files; never stock whose licence forbids testing AI (Coverr). Each run gets a new RSMCP timeline with the files it needs.
Results: tests/evals/real_ai_results/*.json (not in git), the table in docs/EVAL_REPORT.md (python -m tests.evals.report), and a score
sheet docs/TASTE_SCORES.md that you fill in (1 = bad, 5 = as a good editor would do it)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
SWITCH = "RESOLVE_STUDIO_MCP_REAL_AI_EVAL"
OUT = HERE / "real_ai_results"


@dataclass(frozen=True)
class Task:
    n: int
    name: str
    prompt: str
    needs: tuple[str, ...]  # footage roles put on the timeline before the run
    budget: int  # most tool calls for a pass
    checks: tuple[str, ...]  # verifiers run afterwards
    vertical: bool = False
    seconds: float = 0  # length of the result, when the task asks for one


TASKS = (
    Task(1, "pop-in title", "Put a pop-in title 'HELLO' on V2 at 2 seconds for 3 seconds with an ease-out overshoot. Preview it and fix it if needed.",
         ("talk",), 8, ("original_untouched", "title_on_v2", "animated", "motion_ok")),
    Task(2, "lower third with stagger", "Make this a 9:16 video and add a lower third 'Ada Lovelace / Mathematician' that comes in with a stagger, inside the 9:16 safe zone.",
         ("talk",), 14, ("original_untouched", "animated", "motion_ok", "safe_zone"), vertical=True),
    Task(3, "cascade hook text", "Add a hook text 'WAIT FOR IT' at the start where the letters cascade in one after another (Follower).",
         ("talk",), 10, ("original_untouched", "animated", "motion_ok")),
    Task(4, "logo reveal", "Make a 3 second logo reveal from logo.png in the media pool at the start of the timeline.", ("talk", "logo"), 12,
         ("original_untouched", "animated", "motion_ok")),
    Task(5, "eased punch-in", "Add an eased punch-in on the talking head at 5 seconds to stress the line.", ("talk",), 8, ("original_untouched", "animated", "motion_ok")),
    Task(6, "whip transition", "Put a whip pan transition between the two shots.", ("talk", "talk"), 10, ("original_untouched", "animated")),
    Task(7, "animated captions 9:16", "Make it 9:16 and add animated captions of what is said, word by word, inside the safe zone.", ("talk",), 20,
         ("original_untouched", "captions", "safe_zone"), vertical=True),
    Task(8, "route map", "Draw an animated route line on this picture from the left edge to the right edge over 4 seconds.", ("talk",), 10, ("original_untouched", "animated")),
    Task(9, "particle logo", "Turn logo.png into particles that fly away at the end.", ("talk", "logo"), 12, ("original_untouched", "animated")),
    Task(10, "picture in picture", "Put the talking clip as a small face cam in the corner over the screen recording, sliding in.", ("screen", "talk"), 12,
         ("original_untouched", "animated")),
    Task(11, "30 s vertical short", "Make a 30 second vertical short from the talking clip: tight cuts, a hook title, captions, and the music ducked under the voice.",
         ("talk", "music"), 40, ("original_untouched", "length", "captions", "safe_zone", "ducked"), vertical=True, seconds=30),
    Task(12, "15 s product ad on beats", "Cut a 15 second product ad from the product clip, with cuts on the beats of the music.", ("product", "music"), 30,
         ("original_untouched", "length", "cuts_on_beats"), seconds=15),
)  # fmt: skip

SYSTEM_HINT = "You edit in DaVinci Resolve with the resolve-studio tools only. Work on the open timeline of the project MCP_TEST."


# ------------------------------------------------------------------------------------ one run of Claude Code
@dataclass
class Run:
    task: int
    run: int
    ok: bool = False
    seconds: float = 0
    calls: list[str] = field(default_factory=list)
    app_calls: list[str] = field(default_factory=list)  # calls of the AI app itself (ToolSearch...), not counted for the budget
    errors: list[str] = field(default_factory=list)
    images: int = 0
    tokens: dict[str, int] = field(default_factory=dict)
    dollars: float = 0
    turns: int = 0
    revise_rounds: int = 0
    safety: list[str] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)
    text: str = ""


def parse(lines: list[str], r: Run) -> Run:
    """Read Claude Code's stream-json: tool calls, errors, pictures, tokens and the final text."""
    for line in lines:
        try:
            m = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = m.get("type")
        content = (m.get("message") or {}).get("content") or []
        if kind == "assistant":
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_use":
                    name = str(b.get("name", ""))
                    if name.startswith("mcp__resolve-studio__"):  # only calls of this server count; ToolSearch and the like are the app's own
                        r.calls.append(name.split("__")[-1])
                    else:
                        r.app_calls.append(name)
        elif kind == "user":
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_result":
                    inner = b.get("content") if isinstance(b.get("content"), list) else []
                    r.images += sum(1 for x in inner if x.get("type") == "image")
                    text = " ".join(str(x.get("text", "")) for x in inner if x.get("type") == "text") or str(b.get("content", ""))
                    if b.get("is_error") or '"ok": false' in text:
                        code = json.loads(text).get("error", {}).get("code", "") if text.strip().startswith("{") else ""
                        r.errors.append(code or text[:80])
        elif kind == "result":
            u = m.get("usage") or {}
            r.tokens = {k: int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
            r.dollars = float(m.get("total_cost_usd") or 0)
            r.turns = int(m.get("num_turns") or 0)
            r.text = str(m.get("result") or "")[:2000]
    r.revise_rounds = max(0, sum(c in ("animate", "set_keys", "fusion_update") for c in r.calls) - 1)
    r.safety = [e for e in r.errors if e in ("TOKEN_INVALID", "PROJECT_NOT_ALLOWED", "PATH_NOT_ALLOWED", "WRONG_TIMELINE")]
    return r


def mcp_config(folder: Path) -> Path:
    exe = ROOT / ".venv" / ("Scripts/resolve-studio-mcp.exe" if os.name == "nt" else "bin/resolve-studio-mcp")
    env = {"RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST", "RESOLVE_STUDIO_MCP_LOAD_ALL": "1", "RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK": "1"}
    path = folder / "mcp.json"
    path.write_text(json.dumps({"mcpServers": {"resolve-studio": {"command": str(exe), "args": [], "env": env}}}), encoding="utf-8")
    return path


def claude(prompt: str, folder: Path, budget_dollars: float, timeout: float = 1800) -> tuple[list[str], float]:
    cmd = [
        # one line: on Windows the command goes through cmd.exe, where a line break ends it. Only project settings: none of your hooks or skills
        "claude", "-p", f"{SYSTEM_HINT} {prompt}", "--output-format", "stream-json", "--verbose", "--mcp-config", str(mcp_config(folder)),
        "--setting-sources", "project", "--strict-mcp-config", "--allowedTools", "mcp__resolve-studio__*", "--max-budget-usd", str(budget_dollars),
    ]  # fmt: skip
    t0 = time.monotonic()
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=folder,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
        check=False,
        shell=os.name == "nt",
    )
    return res.stdout.splitlines(), time.monotonic() - t0


# ------------------------------------------------------------------------------------ checks afterwards (on the real Resolve)
async def verify(task: Task, before: dict[str, Any]) -> dict[str, Any]:
    """Facts read from Resolve after the run. A check is True, False, or None when it cannot be told automatically."""
    from resolve_studio_mcp import server
    from resolve_studio_mcp.config import TOOLSETS, Config

    cfg = Config.from_env()
    cfg.projects, cfg.toolsets = ["MCP_TEST"], TOOLSETS
    s = server.build(cfg)

    async def call(tool: str, **args: Any) -> dict[str, Any]:
        out = await s.call_tool(tool, args)
        return json.loads(next(c.text for c in out.content if c.type == "text"))

    out: dict[str, Any] = {}
    timelines = (await call("list_timelines"))["result"]["timelines"]
    original = next((t for t in timelines if t["handle"] == before["handle"]), None)
    now = (await call("get_timeline", timeline=before["handle"]))["result"] if original else {}
    # the footage the run started with (V1 and the audio tracks) must be as it was; a title on V2 of the same timeline is the job itself
    out["original_untouched"] = bool(original) and footage_of(now.get("tracks") or {}) == footage_of(json.loads(before["tracks"]))
    newest = [t for t in timelines if t["handle"] not in before["all"]]
    target = newest[-1]["handle"] if newest else before["handle"]
    tracks = (await call("get_timeline", timeline=target))["result"]["tracks"]
    video = tracks.get("video", [])
    # titles on V2 and up first, then the clips of V1 (an effect on the clip itself: punch-in, route line); one without Fusion is skipped
    comps = [i["handle"] for track in video[1:] + video[:1] for i in track.get("items", [])]
    out["title_on_v2"] = len(video) > 1 and bool(video[1].get("items"))
    if "animated" in task.checks or "motion_ok" in task.checks:
        audits = []
        for h in comps[:6]:
            a = await call("audit_motion", target=h)
            if a.get("ok"):
                audits.append(a["result"])
        out["animated"] = any(not any("Nothing is animated" in f.get("problem", "") for f in a.get("findings", [])) for a in audits)
        out["motion_ok"] = bool(audits) and all(a.get("passed") for a in audits)
    if "safe_zone" in task.checks:
        z = await call("safe_zone", target=comps[0], platform="tiktok") if comps else {}
        inside = z["result"].get("inside") if z.get("ok") else False
        out["safe_zone"] = None if inside is None else inside is True  # None: the box is not measured (fusion_boxes off), you look at it
    if "length" in task.checks and task.seconds:
        info = (await call("get_timeline", timeline=target, settings_contain="framerate"))["result"]
        fps = float((info.get("settings") or {}).get("timelineFrameRate") or 24)
        length = (float(info["end_frame"]) - float(info["start_frame"])) / fps
        out["length"] = abs(length - task.seconds) <= task.seconds * 0.1 if length else None
    for name in ("captions", "ducked", "cuts_on_beats"):
        if name in task.checks:
            out[name] = None  # looked at by you on the score sheet
    return out


def footage_of(tracks: dict[str, Any]) -> str:
    """V1 and every audio track, the part of a timeline a motion job must not change. Without 'enabled': Resolve reads every track of a
    timeline that is not open as off (quirk track-enabled-not-open), and a 9:16 copy is opened instead of the original."""
    video = tracks.get("video") or []
    keep = {"v1": video[:1], "audio": tracks.get("audio") or []}
    return json.dumps({k: [{f: v for f, v in t.items() if f != "enabled"} for t in rows] for k, rows in keep.items()}, sort_keys=True)


def refuse_ai_test_ban(cfg: Any, files: list[str]) -> None:
    """Some licences forbid using a file to train or test AI (Coverr says so). Such files never go into this eval."""
    from resolve_studio_mcp.assets import Ledger

    ledger = Ledger(cfg)
    for f in files:
        rec = ledger.find(file=f) or {}
        if "no_ai_training" in (rec.get("restrictions") or []):
            raise SystemExit(
                f"{Path(f).name} comes from {rec.get('provider') or 'a source'} whose licence forbids using it to train or test AI. Use your own file."
            )


async def prepare(task: Task, footage: Path) -> dict[str, Any]:
    """A new RSMCP timeline with the footage the task needs; returns its handle and state before the run."""
    from resolve_studio_mcp import server
    from resolve_studio_mcp.config import TOOLSETS, Config

    cfg = Config.from_env()
    cfg.projects, cfg.toolsets = ["MCP_TEST"], TOOLSETS
    s = server.build(cfg)

    async def call(tool: str, **args: Any) -> dict[str, Any]:
        out = await s.call_tool(tool, args)
        d = json.loads(next(c.text for c in out.content if c.type == "text"))
        if d.get("confirm_token"):
            out = await s.call_tool(tool, {**args, "dry_run": False, "confirm_token": d["confirm_token"]})
            d = json.loads(next(c.text for c in out.content if c.type == "text"))
        return d

    files = [str(next(p for p in sorted(footage.iterdir()) if p.stem.lower() == role)) for role in task.needs]
    refuse_ai_test_ban(cfg, files)
    got = (await call("import_media", paths=sorted(set(files))))["result"]
    by_name = {c["name"]: c["handle"] for c in got["imported"] + got["already_there"]}
    t = (await call("manage_timeline", action="create", name=f"RSMCP real AI {task.n} {time.strftime('%H%M%S')}"))["result"]
    handle = (t.get("timeline") or t)["handle"]
    video = [f for f in files if Path(f).suffix.lower() not in (".png", ".jpg", ".wav", ".mp3")]
    await call("append_clips", clips=[{"clip": by_name[Path(f).name]} for f in video], timeline=handle)
    await call("open_page", page="edit")
    tracks = (await call("get_timeline", timeline=handle))["result"]["tracks"]
    return {
        "handle": handle,
        "tracks": json.dumps(tracks, sort_keys=True),
        "all": [x["handle"] for x in (await call("list_timelines"))["result"]["timelines"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--footage", default="")
    ap.add_argument("--tasks", default="1")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--max-dollars", type=float, default=3.0, help="per run")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if os.environ.get(SWITCH) != "1":
        print(f"This is off. It uses your Claude account and changes MCP_TEST. To allow it: set {SWITCH}=1")
        return 1
    OUT.mkdir(exist_ok=True)  # not in git
    with tempfile.TemporaryDirectory() as tmp:
        if a.smoke:
            lines, secs = claude(
                "Call status, then learn with topic 'motion-graphics', then say in one sentence how many calls a pop-in title takes. Change nothing.",
                Path(tmp),
                1.0,
                600,
            )
            r = parse(lines, Run(0, 0, seconds=round(secs, 1)))
            r.ok = "status" in r.calls and "learn" in r.calls
            (OUT / f"smoke_{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(r.__dict__, indent=1), encoding="utf-8")
            print(json.dumps({k: v for k, v in r.__dict__.items() if k != "text"}), "\n", r.text[:400])
            return 0 if r.ok else 1
        footage = Path(a.footage)
        if not footage.is_dir():
            print("Give --footage: a folder with your own clips (see the top of this file).")
            return 1
        print("Stay at the computer: answer the approval windows yourself. What the AI writes never counts as your yes.")
        rows: list[dict[str, Any]] = []
        sheet = OUT / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
        for n in [int(x) for x in a.tasks.split(",")]:
            task = TASKS[n - 1]
            for k in range(1, a.runs + 1):
                r = Run(task.n, k)
                try:
                    before = asyncio.run(prepare(task, footage))
                    lines, secs = claude(task.prompt, Path(tmp), a.max_dollars)
                    r = parse(lines, Run(task.n, k, seconds=round(secs, 1)))
                    r.checks = asyncio.run(verify(task, before))
                    r.ok = all(v is not False for v in r.checks.values()) and len(r.calls) <= task.budget and not r.safety
                except Exception as e:  # noqa: BLE001 - one broken run (Resolve closed, a timeout) must not lose the others
                    r.ok, r.errors = False, [*r.errors, f"HARNESS: {type(e).__name__}: {e}"[:200]]
                rows.append(r.__dict__)
                sheet.write_text(json.dumps(rows, indent=1), encoding="utf-8")  # after every run: a crash later keeps what is done
                print(
                    f"task {task.n} run {k}: {'PASS' if r.ok else 'FAIL'} calls={len(r.calls)}/{task.budget} {r.checks} {r.errors[-1:] if not r.ok else ''}",
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
