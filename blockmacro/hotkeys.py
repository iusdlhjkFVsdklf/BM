"""Global hotkeys: F8 mouse position, F9 run, F10 stop."""
from __future__ import annotations

import threading
from typing import Callable

from .interpreter import MacroError
from .runner import Runner, RunnerBusy
from .storage import AUTOSAVE, Storage

MouseReader = Callable[[str], "tuple[int, int] | None"]


def _autosave_target(storage: Storage) -> str:
    try:
        return storage.load_macro(AUTOSAVE)["settings"]["target_window"].strip()
    except (FileNotFoundError, ValueError, KeyError):
        return ""


def dispatch(key: str, runner: Runner, storage: Storage, mouse_reader: MouseReader) -> None:
    if key == "f10":
        runner.stop()
    elif key == "f9":
        if runner.state in ("running", "paused"):
            return
        try:
            runner.start(storage.load_macro(AUTOSAVE))
        except MacroError as exc:
            runner.log(exc.message, "error")
        except RunnerBusy:
            return
        except FileNotFoundError:
            runner.log("Nothing to run yet: build a macro in the editor first", "error")
        except Exception as exc:  # never let a hotkey crash the listener
            runner.log(f"Could not start: {exc}", "error")
    elif key == "f8":
        title = _autosave_target(storage)
        if not title:
            runner.log("Pick a target window first", "warning")
            return
        try:
            pos = mouse_reader(title)
        except Exception as exc:
            runner.log(f"Could not read mouse position: {exc}", "warning")
            return
        if pos is None:
            runner.log(f"Window '{title}' is not open", "warning")
        else:
            runner.log(f"Mouse at x={pos[0]}, y={pos[1]} in '{title}'")


def on_key(key: str, runner: Runner, storage: Storage, mouse_reader: MouseReader) -> threading.Thread:
    """Handle a hotkey on its own thread. pynput calls us inside Windows' low-level keyboard
    hook; if the hook is slow, Windows silently removes it and the hotkeys (F10!) stop working."""
    thread = threading.Thread(target=dispatch, args=(key, runner, storage, mouse_reader), daemon=True)
    thread.start()
    return thread


def start_listener(runner: Runner, storage: Storage, mouse_reader: MouseReader):
    from pynput import keyboard  # imported here: needs a desktop session

    names = {keyboard.Key.f8: "f8", keyboard.Key.f9: "f9", keyboard.Key.f10: "f10"}

    def on_press(key):
        name = names.get(key)
        if name:
            on_key(name, runner, storage, mouse_reader)

    listener = keyboard.Listener(on_press=on_press)
    listener.daemon = True
    listener.start()
    return listener
