"""How often does the search give a right answer? python -m tests.evals.retrieval [--save]

--save adds the result to tests/evals/history.jsonl, with the commit it belongs to.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
QUERIES = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))


def right(hit: dict[str, Any], wanted: list[str]) -> bool:
    """A hit is right if it names a wanted tool, or is the wanted task or catalog entry."""
    tools = {hit["tool"]} if "tool" in hit else set(hit.get("tools", []))
    kind = str(hit.get("kind") or hit["id"].split(":", 1)[0])
    names = {f"{kind}:{hit.get('name')}", f"{kind}:{hit.get('tool_id')}", hit["id"]}
    return bool((tools | names) & set(wanted))


def ranks(index: Any, part: str) -> list[tuple[str, str, int]]:
    """(question, kind, place of the first right answer; 0 = not in the first eight)."""
    out = []
    for question, wanted, kind in QUERIES[part]:
        index.skip = question.lower() if part == "tune" else ""  # a practice question is an example too: it must not answer itself
        hits = index.search(question, 8)
        out.append((question, kind, next((n for n, h in enumerate(hits, 1) if right(h, wanted)), 0)))
    index.skip = ""
    return out


def score(rows: list[tuple[str, str, int]]) -> dict[str, float]:
    r, n = [x[2] for x in rows], max(1, len(rows))
    return {"n": len(rows), "top1": sum(x == 1 for x in r) / n, "top5": sum(0 < x <= 5 for x in r) / n, "mrr": sum(1 / x for x in r if x) / n}


def by_kind(rows: list[tuple[str, str, int]]) -> dict[str, dict[str, float]]:
    return {k: score([r for r in rows if r[1] == k]) for k in sorted({r[1] for r in rows})}


def write_examples() -> None:
    """The practice questions are the examples of the search."""
    path = HERE.parents[1] / "src/resolve_studio_mcp/data/notes/examples.json"
    d = json.loads(path.read_text(encoding="utf-8"))

    def dump(x: Any) -> str:
        return json.dumps(x, ensure_ascii=False)

    phrases = ",\n".join(f"{dump(k)}: {dump(v)}" for k, v in sorted(d["phrases"].items()))
    asked = ",\n".join(dump([q, w]) for q, w, *_ in QUERIES["tune"])
    path.write_text(
        '{\n"about": ' + dump(d["about"]) + ',\n"phrases": {\n' + phrases + '\n},\n"asked": [\n' + asked + "\n]\n}\n", encoding="utf-8", newline="\n"
    )


def leaks() -> list[tuple[str, str, str]]:
    """Search phrases that are nearer to a held-out question than to any practice question: they would make the score a lie."""
    from resolve_studio_mcp.docpages import notes
    from resolve_studio_mcp.search import query_words

    def near(phrase: str, part: str) -> tuple[float, str]:
        a = set(query_words(phrase))
        return max((len(a & b) / max(1, len(a | b)), q[0]) for q in QUERIES[part] for b in [set(query_words(q[0]))])

    out = []
    data = json.loads((HERE.parents[1] / "src/resolve_studio_mcp/data/notes/examples.json").read_text(encoding="utf-8"))
    for tool, say in [*((t, n.get("say", ())) for t, n in notes("tools").items()), *data["phrases"].items()]:
        for phrase in say:
            (h, question), (u, _) = near(phrase, "held_out"), near(phrase, "tune")
            if h >= 0.5 and h > u:
                out.append((tool, phrase, question))
    return out


def line(name: str, s: dict[str, float]) -> str:
    return f"| {name} | {s['n']} | {s['top1']:.3f} | {s['top5']:.3f} | {s['mrr']:.3f} |"


def main() -> int:
    if "--examples" in sys.argv:
        write_examples()
        return 0
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.embed import Meaning
    from resolve_studio_mcp.index import CapabilityIndex

    config = Config.from_env()
    found: dict[str, Any] = {}
    for name in ("without Resolve's files", "with Resolve's files", "with the search model"):
        index = CapabilityIndex({}) if name.startswith("without") else CapabilityIndex.load(config.data_dir / "index")
        if name == "with the search model":
            index.meaning = Meaning.of(config)
            if index.meaning is None:
                continue
            index.search("start", 1)
            index.meaning.ready.wait(60)
        elif name.startswith("with Resolve") and not index.available:
            continue
        found[name] = {p: score(ranks(index, p)) for p in QUERIES if p != "about"}
        print(f"\n{name}\n| Part | Questions | Top 1 | Top 5 | MRR |\n|---|---|---|---|---|")
        for p, s in found[name].items():
            print(line(p, s))
        if name == "with the search model":
            for k, s in by_kind(ranks(index, "held_out")).items():
                print(line(f"held_out: {k}", s))
            index.meaning.stop()
        elif "--wrong" in sys.argv and name.startswith("with Resolve"):
            for q, k, place in ranks(index, "tune"):
                if place != 1:
                    print(f"   {place} [{k}] {q} -> {[h['id'] for h in index.search(q, 3)]}")
    if "--save" in sys.argv:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False, cwd=HERE).stdout.strip()
        with (HERE / "history.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(
                json.dumps(
                    {
                        "commit": commit,
                        "on": time.strftime("%Y-%m-%d"),
                        **{n: {p: {k: round(v, 3) for k, v in s.items()} for p, s in d.items()} for n, d in found.items()},
                    }
                )
                + "\n"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
