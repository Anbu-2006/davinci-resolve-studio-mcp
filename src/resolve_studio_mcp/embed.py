"""Search by meaning, optional: a small local model in the Python of the analysis packages. Without it the search uses words only."""

from __future__ import annotations

import hashlib
import json
import logging
import queue
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import Config
from .errors import ResolveError
from .mediacheck import FLAGS

log = logging.getLogger(__name__)
MODEL = "bge-small-en-v1.5"  # BAAI, MIT licence, 34 MB
# One exact version, as ONNX (Xenova on huggingface.co), and the sha256 of its files.
SOURCE = "https://huggingface.co/Xenova/bge-small-en-v1.5/resolve/ea104dacec62c0de699686887e3f920caeb4f3e3/"
PARTS = {
    "onnx/model_quantized.onnx": "6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}
WAIT = 2.0


def model_folder(config: Config) -> Path:
    return config.data_dir / "models" / MODEL


def installed(config: Config) -> bool:
    return all((model_folder(config) / Path(name).name).is_file() for name in PARTS)


def download(config: Config, get: Callable[[str], bytes]) -> bool:
    """Only for the setup, after the person said yes. A file with another sha256 is not kept."""
    folder = model_folder(config)
    folder.mkdir(parents=True, exist_ok=True)
    for name, sha in PARTS.items():
        data = get(SOURCE + name)
        if hashlib.sha256(data).hexdigest() != sha:
            return False
        (folder / Path(name).name).write_bytes(data)
    return True


class Meaning:
    """The worker starts with the first question; until it is ready the search uses words only."""

    def __init__(self, python: Path, model: Path) -> None:
        self.python, self.model = python, model
        self.proc: subprocess.Popen[str] | None = None
        self.answers: queue.Queue[dict[str, Any]] = queue.Queue()
        self.texts: list[str] = []
        self.ready = threading.Event()
        self.dead = False
        self.lock = threading.Lock()

    @classmethod
    def of(cls, config: Config) -> Meaning | None:
        from .mediatools import tools_python

        folder = model_folder(config)
        try:
            return cls(Path(tools_python(config)), folder) if installed(config) else None
        except ResolveError:  # the analysis packages are not installed
            return None

    def start(self, texts: list[str]) -> None:
        self.texts = texts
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
            proc.stdin.write(json.dumps({"texts": self.texts}) + "\n")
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
        """(number of the text, how near) of the nearest ones; [] if the model is not there (yet)."""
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

    def stop(self) -> None:
        self.dead = True
        self.ready.clear()
        if self.proc is not None:
            self.proc.kill()
