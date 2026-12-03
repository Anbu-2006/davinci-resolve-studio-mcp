"""Search by meaning, optional: a small local model in the Python of the analysis packages. Without it the search uses words only."""

from __future__ import annotations

import json
import logging
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any

from .config import Config
from .errors import ResolveError
from .mediacheck import FLAGS
from .search import KIND, Entry, Search, query_words, synonym_roots

log = logging.getLogger(__name__)
MODEL = "potion-base-8M"  # minishlab, MIT licence, 30 MB
K = 60  # reciprocal rank fusion
SHARE = 1.0
UNSURE = 0.5  # only then: the best hit has less than this part of the question's words
WAIT = 2.0


def model_folder(config: Config) -> Path:
    return config.data_dir / "models" / MODEL


def text_of(e: Entry) -> str:
    h = e.hit
    parts = [h.get("task") or h.get("name") or h.get("feature") or h.get("title") or h.get("method") or h.get("tool") or "", h.get("what", "")]
    return " ".join([*map(str, parts), *(" ".join(sorted(p)) for p in e.phrases[1:8])])[:400]


def covered(e: Entry, query: str) -> float:
    """Which part of the question's words the entry has, synonyms included."""
    wanted = set(query_words(query))
    same = synonym_roots()
    return sum(w in e.count or ("~" + same[w] if w in same else w) in e.count for w in wanted) / max(1, len(wanted))


class Meaning:
    """The worker starts with the first question; until it is ready the search uses words only."""

    def __init__(self, python: Path, model: Path) -> None:
        self.python, self.model = python, model
        self.proc: subprocess.Popen[str] | None = None
        self.answers: queue.Queue[dict[str, Any]] = queue.Queue()
        self.entries: list[Entry] = []
        self.ready = threading.Event()
        self.dead = False
        self.lock = threading.Lock()

    @classmethod
    def of(cls, config: Config) -> Meaning | None:
        from .mediatools import tools_python

        folder = model_folder(config)
        try:
            return cls(Path(tools_python(config)), folder) if (folder / "model.safetensors").is_file() else None
        except ResolveError:  # the analysis packages are not installed
            return None

    def start(self, entries: list[Entry]) -> None:
        self.entries = entries
        try:
            worker = str(Path(__file__).with_name("embed_worker.py"))
            self.proc = subprocess.Popen(
                [str(self.python), "-I", worker, str(self.model)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                creationflags=FLAGS,
            )
        except OSError:
            self.dead = True
            return
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        proc = self.proc
        assert proc is not None and proc.stdin is not None and proc.stdout is not None
        try:
            proc.stdin.write(json.dumps({"texts": [text_of(e) for e in self.entries]}) + "\n")
            proc.stdin.flush()
            for line in proc.stdout:
                data = json.loads(line)
                if "ready" in data:
                    self.ready.set()
                else:
                    self.answers.put(data)
        except (OSError, ValueError):
            log.debug("search by meaning stopped", exc_info=True)
        self.dead = True
        self.ready.clear()

    def near(self, query: str, limit: int) -> list[tuple[int, float]]:
        with self.lock:
            if self.dead or not self.ready.is_set() or self.proc is None or self.proc.stdin is None:
                return []
            try:
                self.proc.stdin.write(json.dumps({"query": query[:500], "limit": limit}) + "\n")
                self.proc.stdin.flush()
                return [(int(n), float(p)) for n, p in self.answers.get(timeout=WAIT)["best"]]
            except (OSError, ValueError, queue.Empty):
                self.stop()
                return []

    def merge(self, query: str, by_words: list[tuple[float, Entry]], searcher: Search, limit: int, kinds: tuple[str, ...]) -> list[tuple[float, Entry]]:
        if self.proc is None and not self.dead:
            self.start(searcher.entries)
        if by_words and covered(by_words[0][1], query) >= UNSURE:  # measured: mixing always makes good answers worse
            return by_words[:limit]
        near = [(n, p) for n, p in self.near(query, 200) if self.entries[n].kind in kinds]
        if not near:
            return by_words[:limit]
        # the same preference for tasks and tools as in the search by words
        near.sort(key=lambda x: -x[1] * KIND[self.entries[x[0]].kind] ** 0.5)
        points: dict[int, float] = {}
        place = {id(e): n for n, e in enumerate(self.entries)}
        for rank, (_, e) in enumerate(by_words, 1):
            points[place[id(e)]] = 1 / (K + rank)
        for rank, (n, _) in enumerate(near[:50], 1):
            points[n] = points.get(n, 0.0) + SHARE / (K + rank)
        best = sorted(points.items(), key=lambda x: -x[1])[:limit]
        return [(p * K, self.entries[n]) for n, p in best]

    def stop(self) -> None:
        self.dead = True
        self.ready.clear()
        if self.proc is not None:
            self.proc.kill()
