"""Example questions and what answers them. A new question is compared with them: first by words, and by meaning if the small model is there."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from functools import cache
from importlib import resources
from typing import Any

from .search import Entry, query_words, synonym_roots, tasks

# How much the examples count next to the words of the entry itself (1.0 = the best hit by words). Measured with tests/evals.
BY_WORDS, BY_MEANING = (1.5, 2), (2.0, 2)  # (weight, power)


@cache
def pairs() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """(question, answers). An answer is the id of an entry: task:..., tool:..., or kind:name of something in the catalog."""
    from .docpages import notes

    data: dict[str, Any] = json.loads(resources.files("resolve_studio_mcp.data").joinpath("notes/examples.json").read_text(encoding="utf-8"))
    out = [(q, tuple(a if ":" in a else f"tool:{a}" for a in answers)) for q, answers in data["asked"]]
    out += [(p, (a,)) for a, phrases in data["phrases"].items() for p in phrases]
    out += [(p, (f"tool:{tool}",)) for tool, n in notes("tools").items() for p in n.get("say", ())]
    out += [(p, (f"task:{t['id']}",)) for t in tasks() for p in (*t["say"], t["what"])]
    return tuple(out)


def _count(text: str) -> Counter[str]:
    out: Counter[str] = Counter()
    root = synonym_roots()
    for w in query_words(text):
        out[w] += 1.0  # type: ignore[assignment]
        if w in root:
            out["~" + root[w]] += 0.6  # type: ignore[assignment]
    return out


class Examples:
    def __init__(self) -> None:
        self.pairs = pairs()
        counts = [_count(q) for q, _ in self.pairs]
        self.df = Counter(k for c in counts for k in c)
        self.places: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for n, c in enumerate(counts):
            for k, x in self._vector(c).items():
                self.places[k].append((n, x))

    def _vector(self, count: Counter[str]) -> dict[str, float]:
        v = {k: n * math.log(1 + len(self.pairs) / (1 + self.df.get(k, 0))) for k, n in count.items()}
        length = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / length for k, x in v.items()}

    def by_words(self, question: str) -> list[tuple[int, float]]:
        points: dict[int, float] = defaultdict(float)
        for k, x in self._vector(_count(question)).items():
            for n, y in self.places.get(k, ()):
                points[n] += x * y
        return list(points.items())

    def answers(self, near: list[tuple[int, float]], sharp: int, skip: str = "") -> dict[str, float]:
        """Points from 0 to about 1 for each answer: its three nearest examples, the nearest one most. skip: an example to leave out (for the measurement)."""
        best: dict[str, list[float]] = defaultdict(list)
        for n, p in near:
            question, answers = self.pairs[n]
            if p > 0 and question.lower() != skip:
                for a in answers:
                    best[a].append(p)
        return {a: sum(x**sharp for x in sorted(p, reverse=True)[:3]) ** (1 / sharp) for a, p in best.items()}


def names(e: Entry) -> set[str]:
    """Every id an example may use for this entry."""
    h = e.hit
    kind = str(h.get("kind") or h["id"].split(":", 1)[0])
    return {h["id"], f"{kind}:{h.get('name')}", f"{kind}:{h.get('tool_id')}"}


def mix(
    by_words: list[tuple[float, Entry]], answers: dict[str, float], how: tuple[float, int], at: dict[str, Entry], kinds: tuple[str, ...], limit: int
) -> list[tuple[float, Entry]]:
    top = by_words[0][0] if by_words else 1.0
    points = {id(e): (p / top, e) for p, e in by_words}
    for a, p in answers.items():
        e = at.get(a)
        if e is not None and e.kind in kinds:
            points[id(e)] = (points.get(id(e), (0.0, e))[0] + how[0] * p ** how[1], e)
    out = sorted(points.values(), key=lambda x: (-x[0], ":photo/" in x[1].key, x[1].key))
    return [(p * 10, e) for p, e in out[:limit]]
