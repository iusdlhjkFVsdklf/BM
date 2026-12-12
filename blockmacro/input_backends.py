"""Input interface, a fake backend for tests, and a wrapper that tracks held keys."""
from __future__ import annotations

from typing import Protocol

BUTTONS = ("left", "right", "middle")


class InputBackend(Protocol):
    def move(self, x: int, y: int) -> None: ...
    def click(self, button: str = "left", clicks: int = 1) -> None: ...
    def button_down(self, button: str) -> None: ...
    def button_up(self, button: str) -> None: ...
    def key_down(self, key: str) -> None: ...
    def key_up(self, key: str) -> None: ...
    def press(self, key: str) -> None: ...
    def hotkey(self, keys: list[str]) -> None: ...
    def type_text(self, text: str) -> None: ...
    def scroll(self, clicks: int) -> None: ...
    def position(self) -> tuple[int, int]: ...
    def real_cursor_on_screen(self) -> tuple[int, int]: ...


class FakeInput:
    """Records every call; used in tests and fake mode."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.pos = (0, 0)
        self.real_cursor = (500, 500)

    def move(self, x, y):
        self.pos = (x, y)
        self.calls.append(("move", x, y))

    def click(self, button="left", clicks=1):
        self.calls.append(("click", button, clicks))

    def button_down(self, button):
        self.calls.append(("button_down", button))

    def button_up(self, button):
        self.calls.append(("button_up", button))

    def key_down(self, key):
        self.calls.append(("key_down", key))

    def key_up(self, key):
        self.calls.append(("key_up", key))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, keys):
        self.calls.append(("hotkey", tuple(keys)))

    def type_text(self, text):
        self.calls.append(("type_text", text))

    def scroll(self, clicks):
        self.calls.append(("scroll", clicks))

    def position(self):
        return self.pos

    def real_cursor_on_screen(self):
        return self.real_cursor


class TrackingInput:
    """Forwards to a backend and remembers held keys/buttons so they can be released."""

    def __init__(self, inner: InputBackend):
        self.inner = inner
        self.held_keys: set[str] = set()
        self.held_buttons: set[str] = set()

    def move(self, x, y):
        self.inner.move(x, y)

    def click(self, button="left", clicks=1):
        self.inner.click(button, clicks)

    def button_down(self, button):
        self.inner.button_down(button)
        self.held_buttons.add(button)

    def button_up(self, button):
        self.inner.button_up(button)
        self.held_buttons.discard(button)

    def key_down(self, key):
        self.inner.key_down(key)
        self.held_keys.add(key)

    def key_up(self, key):
        self.inner.key_up(key)
        self.held_keys.discard(key)

    def press(self, key):
        self.inner.press(key)

    def hotkey(self, keys):
        self.inner.hotkey(keys)

    def type_text(self, text):
        self.inner.type_text(text)

    def scroll(self, clicks):
        self.inner.scroll(clicks)

    def position(self):
        return self.inner.position()

    def real_cursor_on_screen(self):
        return self.inner.real_cursor_on_screen()

    def release_all(self) -> None:
        for key in list(self.held_keys):
            try:
                self.inner.key_up(key)
            except Exception:
                pass
            self.held_keys.discard(key)
        for button in list(self.held_buttons):
            try:
                self.inner.button_up(button)
            except Exception:
                pass
            self.held_buttons.discard(button)

    def failsafe_triggered(self) -> bool:
        try:
            x, y = self.inner.real_cursor_on_screen()
        except Exception:
            return False
        return x <= 0 and y <= 0
