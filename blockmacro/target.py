"""The real target window: finding it, capturing it, and sending it input."""
from __future__ import annotations

import time

import numpy as np

from . import winapi as W
from .env import TargetEnv, WindowGone, WindowNotFound
from .keys import VK_CODES, check_key

GONE = "The target window was closed"
MINIMIZED = "The target window is minimized; restore it to continue"

_BUTTON_MSGS = {
    "left": (W.WM_LBUTTONDOWN, W.WM_LBUTTONUP, W.WM_LBUTTONDBLCLK, W.MK_LBUTTON),
    "right": (W.WM_RBUTTONDOWN, W.WM_RBUTTONUP, W.WM_RBUTTONDBLCLK, W.MK_RBUTTON),
    "middle": (W.WM_MBUTTONDOWN, W.WM_MBUTTONUP, W.WM_MBUTTONDBLCLK, W.MK_MBUTTON),
}


def match_window(windows: list[tuple[int, str]], query: str) -> int | None:
    q = (query or "").strip().lower()
    if not q:
        return None
    for hwnd, title in windows:
        if title.strip().lower() == q:
            return hwnd
    for hwnd, title in windows:
        if q in title.lower():
            return hwnd
    return None


def list_window_titles() -> list[str]:
    return sorted({title for _, title in W.list_windows()}, key=str.lower)


class WindowScreen:
    def __init__(self, hwnd: int, mode: str):
        self.hwnd = hwnd
        self.mode = mode

    def grab(self) -> np.ndarray:
        if not W.window_exists(self.hwnd):
            raise WindowGone(GONE)
        if W.is_minimized(self.hwnd):
            raise WindowGone(MINIMIZED)
        if self.mode == "background":
            return W.capture_window(self.hwnd)
        import mss  # foreground: grab the window's area of the screen

        left, top = W.client_to_screen(self.hwnd, 0, 0)
        w, h = W.client_size(self.hwnd)
        with mss.mss() as sct:
            shot = sct.grab({"left": left, "top": top, "width": max(1, w), "height": max(1, h)})
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])


class BackgroundInput:
    """Posts messages straight to the window; the real mouse and keyboard are untouched."""

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        self.pos = (0, 0)
        self._held_mask = 0
        self._key_target: int | None = None

    def _check(self, allow_minimized: bool = False) -> None:
        if not W.window_exists(self.hwnd):
            raise WindowGone(GONE)
        if not allow_minimized and W.is_minimized(self.hwnd):
            raise WindowGone(MINIMIZED)

    def _mouse(self, msg: int, wparam: int) -> int:
        child, cx, cy = W.child_at(self.hwnd, *self.pos)
        W.post(child, msg, wparam, W.make_lparam(cx, cy))
        return child

    def _keys_to(self) -> int:
        if self._key_target is None or not W.window_exists(self._key_target):
            w, h = W.client_size(self.hwnd)
            self._key_target = W.child_at(self.hwnd, w // 2, h // 2)[0]
        return self._key_target

    def move(self, x, y):
        self._check()
        self.pos = (int(x), int(y))
        self._mouse(W.WM_MOUSEMOVE, self._held_mask)

    def button_down(self, button):
        self._check()
        down, _, _, mask = _BUTTON_MSGS[button]
        self._held_mask |= mask
        self._key_target = self._mouse(down, self._held_mask)

    def button_up(self, button):
        self._check(allow_minimized=True)  # releasing must always work
        _, up, _, mask = _BUTTON_MSGS[button]
        self._held_mask &= ~mask
        self._mouse(up, self._held_mask)

    def click(self, button="left", clicks=1):
        self._check()
        down, up, dbl, mask = _BUTTON_MSGS[button]
        self._key_target = self._mouse(down, self._held_mask | mask)
        self._mouse(up, self._held_mask)
        if clicks >= 2:
            self._mouse(dbl, self._held_mask | mask)
            self._mouse(up, self._held_mask)

    def _key(self, key: str, up: bool) -> None:
        vk = VK_CODES[check_key(key)]
        W.post(self._keys_to(), W.WM_KEYUP if up else W.WM_KEYDOWN, vk, W.key_lparam(W.scan_code(vk), up))

    def key_down(self, key):
        self._check()
        self._key(key, False)

    def key_up(self, key):
        self._check(allow_minimized=True)  # releasing must always work
        self._key(key, True)

    def press(self, key):
        self._check()
        self._key(key, False)
        self._key(key, True)

    def hotkey(self, keys):
        self._check()
        for k in keys:
            self._key(k, False)
        for k in reversed(keys):
            self._key(k, True)

    def type_text(self, text):
        self._check()
        target = self._keys_to()
        data = str(text).replace("\r\n", "\n").replace("\n", "\r").encode("utf-16-le")
        for i in range(0, len(data), 2):
            W.post(target, W.WM_CHAR, int.from_bytes(data[i:i + 2], "little"), 1)

    def scroll(self, clicks):
        self._check()
        child, _, _ = W.child_at(self.hwnd, *self.pos)
        sx, sy = W.client_to_screen(self.hwnd, *self.pos)
        W.post(child, W.WM_MOUSEWHEEL, W.wheel_wparam(clicks), W.make_lparam(sx, sy))

    def position(self):
        return self.pos

    def real_cursor_on_screen(self):
        return W.cursor_pos()


class ForegroundInput:
    """Real low-level input (SendInput scan codes) with the window brought to the front."""

    def __init__(self, hwnd: int):
        import pydirectinput  # Windows only (pydirectinput-rgx)

        pydirectinput.FAILSAFE = False  # BlockMacro has its own fail-safe
        pydirectinput.PAUSE = 0
        self.pdi = pydirectinput
        self.hwnd = hwnd

    def _front(self) -> None:
        if not W.window_exists(self.hwnd):
            raise WindowGone(GONE)
        if W.is_minimized(self.hwnd):
            raise WindowGone(MINIMIZED)
        if not W.is_foreground(self.hwnd):
            W.bring_to_front(self.hwnd)
            time.sleep(0.05)

    def move(self, x, y):
        self._front()
        sx, sy = W.client_to_screen(self.hwnd, int(x), int(y))
        self.pdi.moveTo(sx, sy)

    def click(self, button="left", clicks=1):
        self._front()
        self.pdi.click(button=button, clicks=int(clicks), interval=0.05)

    def button_down(self, button):
        self._front()
        self.pdi.mouseDown(button=button)

    def button_up(self, button):
        # No _front(): SendInput state is system-wide, so a release must work even if the
        # window is gone, and must not pull the window back in front on Stop.
        self.pdi.mouseUp(button=button)

    def key_down(self, key):
        self._front()
        self.pdi.keyDown(check_key(key))

    def key_up(self, key):
        self.pdi.keyUp(check_key(key))  # no _front(): see button_up

    def press(self, key):
        self._front()
        self.pdi.press(check_key(key))

    def hotkey(self, keys):
        self._front()
        self.pdi.hotkey(*[check_key(k) for k in keys])

    def type_text(self, text):
        self._front()
        W.send_unicode_text(str(text))

    def scroll(self, clicks):
        self._front()
        self.pdi.scroll(int(clicks))

    def position(self):
        return W.screen_to_client(self.hwnd, *W.cursor_pos())

    def real_cursor_on_screen(self):
        return W.cursor_pos()


def find_hwnd(title: str) -> int | None:
    return match_window(W.list_windows(), title)


def make_env(settings: dict) -> TargetEnv:
    title = str(settings.get("target_window", ""))
    hwnd = find_hwnd(title)
    if hwnd is None:
        raise WindowNotFound(title)
    mode = settings.get("input_mode", "background")
    if mode == "foreground":
        W.bring_to_front(hwnd)
        return TargetEnv(ForegroundInput(hwnd), WindowScreen(hwnd, "foreground"))
    return TargetEnv(BackgroundInput(hwnd), WindowScreen(hwnd, "background"))


def mouse_in_window(title: str) -> tuple[int, int] | None:
    hwnd = find_hwnd(title)
    if hwnd is None:
        return None
    return W.screen_to_client(hwnd, *W.cursor_pos())
