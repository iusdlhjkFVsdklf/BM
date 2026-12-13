"""Runs one macro at a time on a background thread, with stop, pause and a live log."""
from __future__ import annotations

import threading
from collections import deque
from typing import Callable

from .env import EnvFactory, TargetEnv, WindowGone, WindowNotFound
from .input_backends import TrackingInput
from .interpreter import (Context, MacroError, StopMacro, StopRequested, find_start,
                          run_workspace)
from .storage import Storage, validate_macro

LOG_LIMIT = 500


class RunnerBusy(Exception):
    pass


class Runner:
    def __init__(self, storage: Storage, env_factory: EnvFactory, slice_seconds: float = 0.05,
                 keep_awake: Callable[[bool], None] | None = None):
        self.storage = storage
        self.keep_awake = keep_awake  # keeps the screen on while a macro runs (Windows)
        self.env_factory = env_factory
        self.slice_seconds = slice_seconds
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._resume = threading.Event()
        self._resume.set()
        self._thread: threading.Thread | None = None
        self._tracking: TrackingInput | None = None
        self._log: deque[dict] = deque(maxlen=LOG_LIMIT)
        self._seq = 0
        self.state = "idle"
        self.block_id = ""
        self.error_block_id = ""
        self.error = ""
        self.last_settings: dict | None = None
        self.context: Context | None = None

    # ---- public API ---------------------------------------------------------

    def start(self, macro: dict) -> None:
        with self._lock:
            env = self._prepare(macro)
        self._thread = threading.Thread(target=self._run, args=(env, macro), daemon=True)
        self._thread.start()

    def run_blocking(self, macro: dict) -> None:
        with self._lock:
            env = self._prepare(macro)
        self._run(env, macro)

    def stop(self) -> None:
        self._stop.set()
        self._resume.set()

    def pause(self) -> None:
        with self._lock:
            if self.state == "running":
                self._resume.clear()
                self.state = "paused"
        if self.state == "paused":
            self.log("Paused")

    def resume(self) -> None:
        with self._lock:
            if self.state == "paused":
                self.state = "running"
                self._resume.set()
                resumed = True
            else:
                resumed = False
        if resumed:
            self.log("Resumed")

    def wait_until_done(self, timeout: float) -> bool:
        t = self._thread
        if t is None:
            return True
        t.join(timeout)
        return not t.is_alive()

    def log(self, text: str, level: str = "info") -> None:
        with self._lock:
            self._seq += 1
            self._log.append({"seq": self._seq, "level": level, "text": text})

    def status(self, since: int = 0) -> dict:
        with self._lock:
            return {
                "state": self.state,
                "block_id": self.block_id,
                "error_block_id": self.error_block_id,
                "error": self.error,
                "log": [e for e in self._log if e["seq"] > since],
                "last_seq": self._seq,
            }

    # ---- internals ------------------------------------------------------------

    def _prepare(self, macro: dict) -> TargetEnv:
        """Validate and build the environment. Caller holds the lock."""
        if self.state in ("running", "paused"):
            raise RunnerBusy("A macro is already running")
        validate_macro(macro)
        settings = macro["settings"]
        title = settings["target_window"].strip()
        if not title:
            raise MacroError("", "Pick a target window first")
        if find_start(macro["workspace"]) is None:
            raise MacroError("", "Add a 'when Run pressed' block")
        try:
            env = self.env_factory(settings)
        except WindowNotFound:
            raise MacroError("", f"Window '{title}' is not open") from None
        self._stop.clear()
        self._resume.set()
        self.state = "running"
        self.block_id = ""
        self.error_block_id = ""
        self.error = ""
        self.last_settings = dict(settings)
        return env

    def _checkpoint(self, block_id: str) -> None:
        if block_id:
            self.block_id = block_id
        if self._stop.is_set():
            raise StopRequested()
        while not self._resume.is_set():
            self._resume.wait(self.slice_seconds)
            if self._stop.is_set():
                raise StopRequested()

    def _set_awake(self, on: bool) -> None:
        if self.keep_awake is None:
            return
        try:
            self.keep_awake(on)
        except Exception:  # never let power settings break a run
            pass

    def _run(self, env: TargetEnv, macro: dict) -> None:
        tracking = TrackingInput(env.input)
        self._tracking = tracking
        ctx = Context(
            input=tracking,
            screen=env.screen,
            storage=self.storage,
            checkpoint=self._checkpoint,
            log=self.log,
            sleep_slice=self.slice_seconds,
        )
        self.context = ctx
        self.log(f"Running in '{macro['settings']['target_window']}' ({macro['settings']['input_mode']} mode)")
        state, message, level, error_block = "idle", "Macro finished", "info", ""
        self._set_awake(True)
        try:
            run_workspace(ctx, macro["workspace"])
        except (StopRequested, StopMacro):
            state, message = "stopped", "Macro stopped"
        except MacroError as exc:
            state, message, level = "error", exc.message, "error"
            error_block = exc.block_id or self.block_id
        except WindowGone as exc:
            state, message, level, error_block = "error", str(exc), "error", self.block_id
        except Exception as exc:  # unexpected bug: still stop cleanly
            state, message, level = "error", f"Unexpected error: {exc}", "error"
            error_block = self.block_id
        finally:
            tracking.release_all()
            self._tracking = None
            self._set_awake(False)
        with self._lock:
            self.state = state
            self.error = message if state == "error" else ""
            self.error_block_id = error_block
            self._resume.set()
        self.log(message, level)
