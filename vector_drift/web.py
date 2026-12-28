"""Browser (pygbag / WebAssembly) compatibility helpers.

Desktop pygame builds never call :func:`install`.  On ``sys.platform ==
"emscripten"`` the browser entry point calls it before importing the rest of
the game to adapt four things the web runtime handles differently:

* ``Path.home()`` is a memory-only filesystem: the ``~/.vector_drift`` save
  directory is snapshotted to ``localStorage`` and restored on startup.
* Real threads are unavailable in pygbag's single-threaded WASM build: the
  background arrow-layer builder and the offline PSO solver run on the main
  thread with small, bounded budgets instead of spawning threads/processes.
* Raw TCP sockets (LAN Match) and blocking HTTP (Supabase cloud) do not work
  in the browser, so the affected menu buttons are hidden on the web.
* Borderless fullscreen and Windows DPI/IME calls are not used.

Everything here is plain Python and can be imported and tested on desktop:
:func:`is_web` is simply ``False`` there and :func:`install` is a no-op.
"""

from __future__ import annotations

import base64
import dataclasses
import inspect
import logging
import os
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

IS_WEB = sys.platform == "emscripten"
STORAGE_KEY = "vector-drift/saves-v1"
#: Keep the snapshot well below the usual 5 MB localStorage quota.
MAX_SNAPSHOT_BYTES = 2_500_000
#: Browser-only caps for the offline AI solver (Reveal on random/custom maps).
WEB_SOLVER_MAX_SIMULATIONS = 1500
WEB_SOLVER_TIME_BUDGET_S = 1.5

_installed = False
_threads_available = True


def is_web() -> bool:
    """True when running inside pygbag's WebAssembly runtime."""
    return IS_WEB


def save_dir() -> Path:
    """Directory that holds all local saves and settings."""
    return Path.home() / ".vector_drift"


def _local_storage():
    """The browser's localStorage, or None when unavailable (desktop/private mode)."""
    if not IS_WEB:
        return None
    try:
        import platform
        return platform.window.localStorage
    except Exception:  # noqa: BLE001 - never fail a frame for missing storage
        return None


def snapshot_saves() -> dict[str, str]:
    """Read the save directory as ``{filename: base64}`` for localStorage."""
    folder = save_dir()
    files: dict[str, str] = {}
    total = 0
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name)
    except OSError:
        return files
    for path in entries:
        if not path.is_file() or path.name.endswith(".tmp"):
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        # The play log can grow to 10 MB; it is diagnostic only and never
        # uploaded, so skip it rather than filling the browser's quota.
        if path.name.startswith("play_log") or total + len(raw) > MAX_SNAPSHOT_BYTES:
            continue
        files[path.name] = base64.b64encode(raw).decode("ascii")
        total += len(raw)
    return files


def restore_saves() -> int:
    """Restore snapshotted saves from localStorage into the memory filesystem.

    Returns the number of files restored.  Existing local files are not
    overwritten (the snapshot is taken at startup, before the game writes).
    """
    storage = _local_storage()
    if storage is None:
        return 0
    try:
        raw = storage.getItem(STORAGE_KEY)
        if not raw:
            return 0
        import json
        data = json.loads(str(raw))
    except Exception:  # noqa: BLE001 - corrupt storage must not break startup
        log.warning("could not read browser saves", exc_info=True)
        return 0
    if not isinstance(data, dict):
        return 0
    folder = save_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return 0
    restored = 0
    for name, encoded in data.items():
        if not isinstance(name, str) or "/" in name or "\\" in name or name.startswith("."):
            continue
        try:
            path = folder / name
            if not path.exists():
                path.write_bytes(base64.b64decode(encoded))
                restored += 1
        except Exception:  # noqa: BLE001 - one bad entry must not stop the rest
            log.warning("could not restore browser save %s", name, exc_info=True)
    return restored


def sync_saves() -> bool:
    """Persist the current save directory to localStorage.  Never raises."""
    storage = _local_storage()
    if storage is None:
        return False
    try:
        import json
        storage.setItem(STORAGE_KEY, json.dumps(snapshot_saves(), separators=(",", ":")))
        return True
    except Exception:  # noqa: BLE001 - quota exceeded / private mode
        log.warning("could not persist browser saves", exc_info=True)
        return False


def _check_threads() -> bool:
    # Never call Thread.start() on emscripten: without -pthread the CPython
    # runtime can block forever in the thread-ready wait instead of raising.
    if IS_WEB:
        return "gthread" in (getattr(threading, "__file__", "") or "")
    try:
        probe = threading.Thread(target=lambda: None, daemon=True)
        probe.start()
        probe.join(timeout=0.1)
        return True
    except (RuntimeError, OSError):
        return False


def _patch_threads():
    """Run short background jobs inline when the WASM build has no threads."""
    global _threads_available
    _threads_available = _check_threads()
    if _threads_available:
        return

    def _inline_start(self):
        if self._target is None:
            return
        self._target(*self._args, **self._kwargs)

    threading.Thread.start = _inline_start

    # BackgroundBuilder._run() waits forever on an Event, so it cannot be
    # started inline.  Build its requested layer directly in request().
    from . import background

    def _inline_request(self, key, job):
        with self._lock:
            if self._stopped or key in self._asked:
                return
            self._asked.add(key)
            self._next_token += 1
            token = self._next_token
            self._tokens[key] = token
        try:
            result = self._build(job)
        except Exception:  # noqa: BLE001 - a bad job must not kill the game
            log.warning("background job %r failed", key, exc_info=True)
            result = None
        with self._lock:
            if not self._stopped and self._tokens.get(key) == token:
                self._done[key] = result

    background.BackgroundBuilder.request = _inline_request

    # The offline PSO solver must not spawn worker processes; cap its budget
    # so a Reveal on a random/custom level stays responsive in the tab.
    from .solver import pso

    def _web_pso_init(self, config=None):
        cfg = config or pso.PSOConfig()
        cfg = dataclasses.replace(
            cfg,
            n_workers=1,
            max_simulations=min(cfg.max_simulations, WEB_SOLVER_MAX_SIMULATIONS),
            time_budget_s=WEB_SOLVER_TIME_BUDGET_S if cfg.time_budget_s is None
            else min(cfg.time_budget_s, WEB_SOLVER_TIME_BUDGET_S),
        )
        self._config = cfg

    pso.PSOSolver.__init__ = _web_pso_init

    # SolverJob.start() runs the (now single-process, bounded) solve inline so
    # callers can keep polling job.running / job.result as on desktop.
    from .solver import runner

    def _inline_job_start(self, on_complete=None, daemon=True):
        self._on_complete = on_complete
        try:
            kwargs = dict(self.kwargs)
            if "cancel_event" in inspect.signature(self.solver.solve).parameters:
                kwargs["cancel_event"] = self._cancel
            self.result = self.solver.solve(self.level, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - surface to caller
            self.error = exc
        finally:
            self._finished.set()
            if self._on_complete is not None and self.result is not None:
                try:
                    self._on_complete(self.result)
                except Exception:
                    pass
        return self

    runner.SolverJob.start = _inline_job_start


def install() -> None:
    """Apply browser adaptations.  Idempotent; a no-op outside pygbag."""
    global _installed
    if not IS_WEB or _installed:
        return
    _installed = True
    # The browser canvas already fits the viewport; avoid borderless fullscreen
    # and desktop DPI scaling decisions.
    os.environ.setdefault("VECTOR_DRIFT_WINDOWED", "1")
    os.environ.setdefault("VECTOR_DRIFT_SCALE", "1")
    restore_saves()
    _patch_threads()


def register_unload_sync() -> None:
    """Best-effort save sync on tab close / hide / reload (pygbag only)."""
    if not IS_WEB:
        return
    try:
        import platform
        platform.window.addEventListener("beforeunload", lambda _e: sync_saves())
        platform.document.addEventListener("visibilitychange",
                                           lambda _e: sync_saves())
    except Exception:  # noqa: BLE001 - optional
        pass
