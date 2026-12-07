"""Helpers for typed recipes that need more than one program call (v0.5.0 W.3). Our own code, never the AI's: the worker runs

    python -I -m resolve_studio_mcp.recipe_helpers <action> <args.json>

and the last line printed is the JSON answer. Actions: loudnorm (two passes + limiter rounds, like master_audio) and worker (the
analysis worker in the tools Python: scenes, beats, transcribe), whose answer is also written to the recipe's out file.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def loudnorm(a: dict[str, Any]) -> dict[str, Any]:
    from . import mediacheck
    from .toolsets.ingest import loudness_of

    src, out, target, ceiling = Path(a["in"]), Path(a["out"]), float(a["lufs"]), float(a["true_peak"])
    m = loudness_of(src, target, ceiling)
    video = src.suffix.lower() in (".mp4", ".mov", ".m4v", ".mkv", ".mxf")
    linear = m["input_tp"] + (target - m["input_i"]) <= ceiling
    graph = (
        f"loudnorm=I={target}:TP={ceiling}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear={'true' if linear else 'false'},aresample=48000"
    )
    codec = ["-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-map", "0:v:0?", "-map", "0:a:0"] if video else ["-c:a", "pcm_s24le", "-map", "0:a:0"]
    ff = mediacheck.program("ffmpeg")
    mediacheck.run([ff, "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(src), "-af", graph, *codec, str(out)])
    facts, rounds = mediacheck.measure(out), 0
    while rounds < 2 and facts["lufs"] is not None and facts["lufs"] < target - 0.5:
        rounds += 1
        tmp = out.with_name(f"{out.stem}_r{rounds}{out.suffix}")
        limit = 10 ** ((ceiling - 0.6) / 20)
        chain = f"volume={target - facts['lufs'] + 0.2:.2f}dB,alimiter=limit={limit:.4f}:attack=1:release=60:level=false,aresample=48000"
        mediacheck.run([ff, "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(out), "-af", chain, *codec, str(tmp)])
        tmp.replace(out)
        facts = mediacheck.measure(out)
    ok = facts["lufs"] is not None and abs(facts["lufs"] - target) <= 1.0 and (facts["true_peak"] or 0) <= ceiling + 0.1
    return {"file": str(out), "lufs": facts["lufs"], "true_peak": facts["true_peak"], "rounds": rounds, "verify": "verified" if ok else "mismatch"}


def worker(a: dict[str, Any]) -> dict[str, Any]:
    """The analysis worker (media_worker.py) in the tools Python; its answer goes to the recipe's out file."""
    from . import mediatools
    from .config import Config

    args = {k: v for k, v in a.items() if k not in ("action", "out", "python")}
    args["path"] = a["in"]
    file = Path(a["out"]).with_suffix(".args.json")
    file.write_text(json.dumps(args), encoding="utf-8")
    python = a.get("python") or mediatools.tools_python(Config.from_env())
    res = subprocess.run(
        [python, "-I", str(mediatools.WORKER), a["action"], str(file)], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    file.unlink(missing_ok=True)
    line = next((x for x in reversed(res.stdout.splitlines()) if x.startswith("{")), "")
    if res.returncode or not line:
        raise SystemExit(f"{a['action']} failed: {(res.stderr or res.stdout)[-600:]}")
    answer = json.loads(line)
    Path(a["out"]).write_text(json.dumps(answer, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"file": a["out"], "keys": sorted(answer)[:20]}


ACTIONS = {"loudnorm": loudnorm, "worker": worker}


def main(argv: list[str]) -> int:
    action, file = argv[1], Path(argv[2])
    answer = ACTIONS[action](json.loads(file.read_text(encoding="utf-8")))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
