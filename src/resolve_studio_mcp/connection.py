"""Connection to a running DaVinci Resolve Studio through its documented scripting library.

* Locates ``fusionscript`` (Windows/macOS/Linux defaults, env overrides) and loads it with
  ``importlib.machinery.ExtensionFileLoader`` - the same mechanism Blackmagic's ``DaVinciResolveScript`` module uses.
* Every Resolve call runs on ONE worker thread (the bridge is not thread-safe).
* A watchdog bounds each call; a call that overruns marks the connection busy until it returns.
* Never launches Resolve unless explicitly allowed.
"""

from __future__ import annotations

import asyncio
import concurrent.futures as cf
import importlib.machinery
import importlib.util
import os
import platform
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import errors as E
from .config import Config
from .indexer import default_paths

AppFactory = Callable[[], Any]
_PROBE_INTERVAL = 5.0


def resolve_process_running() -> bool | None:
    """True/False if it can be determined, None otherwise. Read-only process listing."""
    system = platform.system()
    try:
        if system == "Windows":
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH"], capture_output=True,
                                 text=True, timeout=10).stdout
            return "Resolve.exe" in out
        name = "Resolve" if system == "Darwin" else "resolve"
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None


def load_fusionscript(lib: Path) -> Any:
    if not lib.is_file():
        raise E.ResolveStudioError(E.LIBRARY_NOT_FOUND, f"Resolve scripting library not found: {lib}",
                                   fix="Install DaVinci Resolve Studio, or set RESOLVE_SCRIPT_LIB to fusionscript.dll/.so.")
    if platform.system() == "Windows" and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(lib.parent))
        except OSError:
            pass
    loader = importlib.machinery.ExtensionFileLoader("fusionscript", str(lib))
    spec = importlib.util.spec_from_loader("fusionscript", loader)
    if spec is None:
        raise E.ResolveStudioError(E.LIBRARY_NOT_FOUND, f"Cannot create a module spec for {lib}")
    module = importlib.util.module_from_spec(spec)
    try:
        loader.exec_module(module)
    except ImportError as exc:
        hint = ""
        if sys.version_info >= (3, 13):
            hint = " Python 3.13+ may not match Resolve's scripting library; use Python 3.10-3.12."
        raise E.ResolveStudioError(E.PYTHON_ABI, f"Could not load {lib.name}: {exc}.{hint}",
                                   fix="Run the server with a 64-bit Python 3.10-3.12 (uvx --python 3.12 ...).") from exc
    return module


def default_app_factory() -> AppFactory:
    paths = default_paths()
    lib = Path(os.environ.get("RESOLVE_SCRIPT_LIB") or paths["lib"])

    def factory() -> Any:
        module = load_fusionscript(lib)
        return module.scriptapp("Resolve")

    return factory


class Connection:
    def __init__(self, config: Config, app_factory: AppFactory | None = None) -> None:
        self.config = config
        self._factory = app_factory or default_app_factory()
        self._executor = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="resolve-worker")
        self._app: Any = None
        self._last_probe = 0.0
        self._busy: dict[str, Any] | None = None
        self._lock = threading.Lock()
        self.product: str | None = None
        self.version: str | None = None

    # ---------------------------------------------------------------- worker side (runs on the worker thread)
    def _ensure_app(self) -> Any:
        now = time.monotonic()
        if self._app is not None and now - self._last_probe < _PROBE_INTERVAL:
            return self._app
        if self._app is not None:
            try:
                if self._app.GetVersionString():
                    self._last_probe = now
                    return self._app
            except Exception:  # noqa: BLE001 - stale bridge object
                pass
            self._app = None
        app = self._factory()
        if app is None:
            running = resolve_process_running()
            if running is False:
                raise E.ResolveStudioError(E.RESOLVE_NOT_RUNNING, "DaVinci Resolve is not running.",
                                           fix="Start DaVinci Resolve Studio and open a project.", retryable=True)
            raise E.ResolveStudioError(
                E.SCRIPTING_UNAVAILABLE,
                "DaVinci Resolve is running but does not answer the scripting API.",
                fix=("Use DaVinci Resolve Studio (external scripting is Studio-only since 21.1) and set "
                     "Preferences > System > General > 'External scripting using' = Local, then restart Resolve."),
                retryable=True)
        product = str(app.GetProductName() or "")
        if "studio" not in product.lower():
            raise E.ResolveStudioError(E.NOT_STUDIO, f"Connected to '{product}', not DaVinci Resolve Studio.",
                                       fix="This server needs DaVinci Resolve Studio 21.x.")
        self._app = app
        self.product = product
        self.version = str(app.GetVersionString() or "")
        self._last_probe = now
        return app

    def _run(self, fn: Callable[[Any], Any]) -> Any:
        return fn(self._ensure_app())

    # ---------------------------------------------------------------- caller side
    def _submit(self, fn: Callable[[Any], Any], label: str) -> cf.Future:
        with self._lock:
            if self._busy is not None:
                busy = dict(self._busy)
                busy["running_for_s"] = round(time.monotonic() - busy.pop("_t0"), 1)
                raise E.ResolveStudioError(E.RESOLVE_BUSY, "A previous Resolve call is still running.",
                                           fix="Wait for it to finish (see status), or dismiss any dialog open in Resolve.",
                                           retryable=True, busy=busy)
            fut = self._executor.submit(self._run, fn)
        return fut

    def _mark_busy(self, fut: cf.Future, label: str) -> None:
        with self._lock:
            self._busy = {"call": label, "_t0": time.monotonic()}

        def clear(_f: cf.Future) -> None:
            with self._lock:
                self._busy = None

        fut.add_done_callback(clear)

    def call(self, fn: Callable[[Any], Any], label: str = "call", timeout: float | None = None) -> Any:
        """Blocking call (setup CLI, live harness, tests)."""
        fut = self._submit(fn, label)
        try:
            return fut.result(timeout=timeout or self.config.call_timeout)
        except cf.TimeoutError as exc:
            self._mark_busy(fut, label)
            raise E.ResolveStudioError(E.TIMEOUT, f"Resolve did not answer '{label}' within "
                                       f"{timeout or self.config.call_timeout:.0f} s.",
                                       fix="A modal dialog in Resolve can block scripting; check the Resolve window.",
                                       retryable=True) from exc

    async def acall(self, fn: Callable[[Any], Any], label: str = "call", timeout: float | None = None) -> Any:
        """Non-blocking call for MCP tool handlers (keeps the event loop responsive)."""
        fut = self._submit(fn, label)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(fut), timeout=timeout or self.config.call_timeout)
        except asyncio.TimeoutError as exc:
            if not fut.done():
                self._mark_busy(fut, label)
            raise E.ResolveStudioError(E.TIMEOUT, f"Resolve did not answer '{label}' within "
                                       f"{timeout or self.config.call_timeout:.0f} s.",
                                       fix="A modal dialog in Resolve can block scripting; check the Resolve window.",
                                       retryable=True) from exc

    def busy_info(self) -> dict[str, Any] | None:
        with self._lock:
            if self._busy is None:
                return None
            return {"call": self._busy["call"], "running_for_s": round(time.monotonic() - self._busy["_t0"], 1)}

    def reset(self) -> None:
        self._app = None
        self._last_probe = 0.0

    def launch(self) -> dict[str, Any]:
        if not self.config.allow_launch:
            raise E.ResolveStudioError(E.FEATURE_DISABLED, "Launching Resolve is disabled.",
                                       fix="Set RESOLVE_STUDIO_MCP_ALLOW_LAUNCH=1 to allow status(action='launch').")
        if resolve_process_running():
            return {"launched": False, "reason": "already running"}
        app_dir = default_paths()["app"]
        exe = {"Windows": app_dir / "Resolve.exe", "Darwin": app_dir / "Contents" / "MacOS" / "Resolve"}.get(
            platform.system(), app_dir / "bin" / "resolve")
        if not exe.exists():
            raise E.ResolveStudioError(E.NOT_FOUND, f"Resolve executable not found: {exe}")
        subprocess.Popen([str(exe)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"launched": True, "path": str(exe)}

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
