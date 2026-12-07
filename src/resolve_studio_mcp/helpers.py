"""Staged helpers (v0.5.0 W.8): small Python helpers the AI proposes, the person approves, and the worker runs.

A helper is a PURE data transform: it gets JSON in (the server reads any files for it) and returns JSON (the server writes any
files). It has no file, network, process or system access at all, which the scan enforces with an ALLOW-list:
  - imports only from SAFE_MODULES; no open/eval/exec/compile/__import__/getattr/setattr/globals/vars/input/breakpoint;
  - no names or attributes with double underscores (no escapes through object internals);
  - it must define run(data) -> dict.
Proposed helpers go to helpers/pending/<name>.py with their sha256; the person approves (class 4) and the server copies the exact
bytes to helpers/approved/<name>@<sha12>/ and helpers.lock.json. Any edit = a new hash = a new approval. The runner checks the
hash before every run.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .errors import ResolveError, need

SAFE_MODULES = {"math", "json", "re", "statistics", "collections", "itertools", "functools", "dataclasses", "typing", "datetime",
                "csv", "string", "textwrap", "fractions", "decimal", "bisect", "heapq", "operator", "unicodedata", "difflib"}  # fmt: skip
FORBIDDEN_CALLS = {"open", "eval", "exec", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "locals", "vars",
                   "input", "breakpoint", "memoryview", "help", "exit", "quit"}  # fmt: skip
NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
MAX_BYTES = 50_000


def scan(source: str) -> list[str]:
    """Problems found in a helper's source; empty = it may be shown to the person for approval."""
    if len(source.encode("utf-8")) > MAX_BYTES:
        return [f"longer than {MAX_BYTES} bytes"]
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return [f"not valid Python: {e.msg} (line {e.lineno})"]
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [f"import {a.name}: only {', '.join(sorted(SAFE_MODULES))}" for a in node.names if a.name.split(".")[0] not in SAFE_MODULES]
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in SAFE_MODULES or node.level:
                out.append(f"from {node.module} import ...: not allowed")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
            out.append(f"{node.func.id}() is not allowed (line {node.lineno})")
        elif isinstance(node, ast.Name) and node.id.startswith("__") and node.id not in ("__name__",):
            out.append(f"{node.id} is not allowed (line {node.lineno})")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            out.append(f".{node.attr} is not allowed (line {node.lineno})")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            out.append(f"global/nonlocal is not allowed (line {node.lineno})")
    if not any(isinstance(n, ast.FunctionDef) and n.name == "run" for n in tree.body):
        out.append("the helper must define run(data) -> dict")
    return out


def sha(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


class Helpers:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.lock_file = folder / "helpers.lock.json"

    def locked(self) -> dict[str, Any]:
        return json.loads(self.lock_file.read_text(encoding="utf-8")) if self.lock_file.is_file() else {}

    def propose(self, name: str, source: str, purpose: str) -> dict[str, Any]:
        need(NAME.match(name), "BAD_ARGUMENTS", "name: 3-41 characters of a-z, 0-9 and _, starting with a letter.")
        problems = scan(source)
        if problems:
            raise ResolveError(
                "BAD_ARGUMENTS", f"The helper was refused: {'; '.join(problems[:6])}.", "Rewrite it as a pure data transform (JSON in, JSON out)."
            )
        pending = self.folder / "pending"
        pending.mkdir(parents=True, exist_ok=True)
        digest = sha(source)
        (pending / f"{name}.py").write_text(source, encoding="utf-8")
        (pending / f"{name}.json").write_text(json.dumps({"name": name, "sha256": digest, "purpose": purpose[:300]}), encoding="utf-8")
        return {"name": name, "sha256": digest, "state": "pending", "next": f"helpers action=approve name={name} asks the person (class 4)"}

    def approve(self, name: str) -> dict[str, Any]:
        """Called only after the person approved the exact pending bytes (the broker's digest includes the sha256)."""
        pending = self.folder / "pending" / f"{name}.py"
        need(pending.is_file(), "NOT_FOUND", f"No pending helper {name}.")
        source = pending.read_text(encoding="utf-8")
        need(not scan(source), "BAD_ARGUMENTS", "The pending helper no longer passes the scan.")
        digest = sha(source)
        target = self.folder / "approved" / f"{name}@{digest[:12]}"
        target.mkdir(parents=True, exist_ok=True)
        (target / "helper.py").write_text(source, encoding="utf-8")
        lock = self.locked()
        lock[name] = {"sha256": digest, "path": str(target / "helper.py")}
        self.lock_file.write_text(json.dumps(lock, indent=1), encoding="utf-8")
        pending.unlink()
        return {"name": name, "sha256": digest, "state": "approved"}

    def pending_sha(self, name: str) -> str:
        meta = self.folder / "pending" / f"{name}.json"
        need(meta.is_file(), "NOT_FOUND", f"No pending helper {name}.")
        return str(json.loads(meta.read_text(encoding="utf-8"))["sha256"])

    def list(self) -> dict[str, Any]:
        pend = sorted(p.stem for p in (self.folder / "pending").glob("*.py")) if (self.folder / "pending").is_dir() else []
        return {"approved": {k: v["sha256"][:12] for k, v in self.locked().items()}, "pending": pend}


def run_approved(lock_file: Path, name: str, data: dict[str, Any]) -> dict[str, Any]:
    """In the worker: check the hash, then run run(data) with nothing but the allowed modules."""
    lock = json.loads(lock_file.read_text(encoding="utf-8")) if lock_file.is_file() else {}
    need(name in lock, "NOT_FOUND", f"{name} is not an approved helper.")
    source = Path(lock[name]["path"]).read_text(encoding="utf-8")
    need(sha(source) == lock[name]["sha256"], "PATH_NOT_ALLOWED", f"{name} changed after it was approved: refused.")
    need(not scan(source), "PATH_NOT_ALLOWED", f"{name} no longer passes the scan.")
    import builtins

    safe_builtins = {k: getattr(builtins, k) for k in dir(builtins) if not k.startswith("_") and k not in FORBIDDEN_CALLS}

    def importer(n: str, *a: Any, **k: Any) -> Any:
        if n.split(".")[0] not in SAFE_MODULES:
            raise ImportError(f"{n} is not allowed")
        return __import__(n, *a, **k)

    safe_builtins["__import__"] = importer
    space: dict[str, Any] = {"__builtins__": safe_builtins, "__name__": "helper"}
    exec(compile(source, f"helper:{name}", "exec"), space)  # noqa: S102 - only an approved, scanned, hash-checked helper
    result = space["run"](data)
    need(isinstance(result, dict), "CALL_FAILED", "run(data) must return a dict.")
    json.dumps(result)  # must be plain data
    return result


if __name__ == "__main__":
    import sys

    lock_file, name, data_file = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    try:
        print(
            json.dumps({"ok": True, "result": run_approved(lock_file, name, json.loads(data_file.read_text(encoding="utf-8")))}, ensure_ascii=False)
        )
    except Exception as e:  # noqa: BLE001 - the server reads this line and says what failed
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}))
