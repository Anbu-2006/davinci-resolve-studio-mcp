"""Connection to a running DaVinci Resolve Studio through its own scripting library.

* Every Resolve call runs on ONE worker thread (the bridge is not thread-safe).
* If Resolve is not running, the scripting library is not even loaded.
* Each call has a time limit; a call that overruns marks the connection busy until it returns.
* The connection is checked again before use, so restarting Resolve just works.
"""

from __future__ import annotations

import asyncio
import concurrent.futures as cf
import importlib.machinery
import importlib.util
import logging
import os
import platform
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .bootstrap import python_problem
from .config import Config
from .errors import ResolveError
from .indexer import default_paths

log = logging.getLogger(__name__)
AppFactory = Callable[[], Any]
_PROBE_INTERVAL = 3.0
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def resolve_process_running() -> bool | None:
    """True/False if it can be determined, None otherwise. Reads the process list only."""
    system = platform.system()
    try:
        if system == "Windows":
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH", "/FO", "CSV"],
                capture_output=True,
                text=True,
                timeout=10,
                stdin=subprocess.DEVNULL,
                creationflags=_FLAGS,
            ).stdout
            return "resolve.exe" in out.lower()
        name = "Resolve" if system == "Darwin" else "resolve"
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None


def load_fusionscript(lib: Path) -> Any:
    problem = python_problem()
    if problem:
        raise ResolveError("PYTHON_ABI", problem)
    if not lib.is_file():
        raise ResolveError("LIBRARY_NOT_FOUND", f"Resolve's scripting library was not found at {lib}.")
    if platform.system() == "Windows":
        try:
            os.add_dll_directory(str(lib.parent))
        except OSError:
            pass
    loader = importlib.machinery.ExtensionFileLoader("fusionscript", str(lib))
    spec = importlib.util.spec_from_loader("fusionscript", loader)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    try:
        loader.exec_module(module)
    except ImportError as exc:
        raise ResolveError("PYTHON_ABI", f"{lib.name} could not be loaded by Python {sys.version.split()[0]}: {exc}") from exc
    return module


def default_app_factory() -> AppFactory:
    cache: dict[str, Any] = {}

    def factory() -> Any:
        if resolve_process_running() is False:
            return None
        lib = Path(os.environ.get("RESOLVE_SCRIPT_LIB") or default_paths()["lib"])
        if "module" not in cache:
            cache["module"] = load_fusionscript(lib)
        return cache["module"].scriptapp("Resolve")

    return factory


class Absent:
    """Stands for Resolve while it is closed. Using it raises the reason, as the normal connection would have."""

    def __init__(self, error: ResolveError) -> None:
        self.error = error

    def __bool__(self) -> bool:
        return False

    def __getattr__(self, name: str) -> Any:
        raise self.error


class Connection:
    def __init__(self, config: Config, app_factory: AppFactory | None = None) -> None:
        self.config = config
        self._default = app_factory is None
        self._factory = app_factory or default_app_factory()
        self._executor = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="resolve-worker")
        self._app: Any = None
        self._last_probe = 0.0
        self._busy: dict[str, Any] | None = None
        self._lock = threading.Lock()
        self.product: str | None = None
        self.version: str | None = None
        self.generation = 0  # goes up each time a (new) Resolve is connected

    # ------------------------------------------------------------ on the worker thread
    def _ensure_app(self) -> Any:
        now = time.monotonic()
        if self._app is not None:
            if now - self._last_probe < _PROBE_INTERVAL:
                return self._app
            try:
                if self._app.GetVersionString():
                    self._last_probe = now
                    return self._app
            except Exception:  # noqa: BLE001 - Resolve was closed or restarted
                log.info("connection to Resolve lost; reconnecting")
            self._app = None
        app = self._factory()
        if app is None:
            if self._default and resolve_process_running() is False:
                raise ResolveError("RESOLVE_NOT_RUNNING", "DaVinci Resolve is not running.")
            raise ResolveError("SCRIPTING_UNAVAILABLE", "Resolve does not answer its scripting interface.")
        product = str(app.GetProductName() or "")
        if "studio" not in product.lower():
            raise ResolveError("NOT_STUDIO", f"Connected to '{product}', which cannot be controlled from outside.")
        self._app, self.product, self.version = app, product, str(app.GetVersionString() or "")
        self._last_probe = now
        self.generation += 1
        log.info("connected to %s %s", self.product, self.version)
        return app

    # ------------------------------------------------------------ caller side
    def _maybe_app(self) -> Any:
        """The app, or an Absent that keeps the reason (for tools that also work while Resolve is closed)."""
        try:
            return self._ensure_app()
        except ResolveError as exc:
            return Absent(exc)

    def _submit(self, fn: Callable[[Any], Any], offline: bool = False) -> cf.Future:
        with self._lock:
            if self._busy is not None:
                raise ResolveError("RESOLVE_BUSY", f"'{self._busy['call']}' is still running ({time.monotonic() - self._busy['t0']:.0f} s).")
            return self._executor.submit(lambda: fn(self._maybe_app() if offline else self._ensure_app()))

    def _mark_busy(self, fut: cf.Future, label: str) -> None:
        with self._lock:
            self._busy = {"call": label, "t0": time.monotonic()}

        def clear(_f: cf.Future) -> None:
            with self._lock:
                self._busy = None

        fut.add_done_callback(clear)

    def _timeout(self, label: str, seconds: float) -> ResolveError:
        return ResolveError("TIMEOUT", f"Resolve did not finish '{label}' within {seconds:.0f} s; it may still be working on it.")

    def call(self, fn: Callable[[Any], Any], label: str = "call", timeout: float | None = None) -> Any:
        """Blocking call (setup, integration test, unit tests)."""
        limit = timeout or self.config.call_timeout
        fut = self._submit(fn)
        try:
            return fut.result(timeout=limit)
        except cf.TimeoutError as exc:
            if not fut.cancel():
                self._mark_busy(fut, label)
            raise self._timeout(label, limit) from exc

    async def acall(self, fn: Callable[[Any], Any], label: str = "call", timeout: float | None = None, offline: bool = False) -> Any:
        """Same, without blocking the MCP event loop. A cancelled request leaves the connection usable."""
        limit = timeout or self.config.call_timeout
        fut = self._submit(fn, offline)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(fut), timeout=limit)
        except asyncio.TimeoutError as exc:
            if not fut.done():
                self._mark_busy(fut, label)
            raise self._timeout(label, limit) from exc
        except asyncio.CancelledError:
            if not fut.done() and not fut.cancel():
                self._mark_busy(fut, label)
            raise

    def busy_info(self) -> dict[str, Any] | None:
        with self._lock:
            return None if self._busy is None else {"call": self._busy["call"], "seconds": round(time.monotonic() - self._busy["t0"], 1)}

    def reset(self) -> None:
        self._app, self._last_probe = None, 0.0

    def launch(self) -> dict[str, Any]:
        if not self.config.allow_launch:
            raise ResolveError(
                "FEATURE_DISABLED",
                "Starting Resolve from here is turned off.",
                "Start Resolve yourself, or set RESOLVE_STUDIO_MCP_ALLOW_LAUNCH=1 and restart the server.",
            )
        if resolve_process_running():
            return {"launched": False, "reason": "already running"}
        app_dir = default_paths()["app"]
        exe = {"Windows": app_dir / "Resolve.exe", "Darwin": app_dir / "Contents" / "MacOS" / "Resolve"}.get(
            platform.system(), app_dir / "bin" / "resolve"
        )
        if not exe.exists():
            raise ResolveError("NOT_FOUND", f"Resolve was not found at {exe}.", "Install DaVinci Resolve Studio.")
        # Windows ends everything a server started when the AI app closes it. Explorer starts Resolve on its own, so it stays open.
        cmd = ["explorer.exe", str(exe)] if platform.system() == "Windows" else [str(exe)]
        subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=platform.system() != "Windows"
        )
        end = time.monotonic() + 15
        while resolve_process_running() is False and time.monotonic() < end:
            time.sleep(0.5)
        if resolve_process_running() is False:
            raise ResolveError("CALL_FAILED", "Resolve did not start within 15 seconds.", "Start Resolve yourself.")
        return {"launched": True, "path": str(exe), "next": "Wait until Resolve is ready (about a minute), then call status."}

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
