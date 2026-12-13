import subprocess
import sys
import time

import numpy as np
import pytest

from blockmacro import target, winapi
from blockmacro.env import WindowGone, WindowNotFound
from blockmacro.target import BackgroundInput, WindowScreen, match_window
from blockmacro.winapi import NotSupportedError, key_lparam, make_lparam, wheel_wparam

W = winapi


def test_match_window_prefers_exact():
    wins = [(1, "Notepad++ - a.txt"), (2, "notepad"), (3, "Untitled - Notepad")]
    assert match_window(wins, "Notepad") == 2
    assert match_window(wins, "untitled") == 3
    assert match_window(wins, "") is None
    assert match_window(wins, "  ") is None
    assert match_window(wins, "Chrome") is None


def test_make_lparam():
    assert make_lparam(10, 20) == (20 << 16) | 10
    assert make_lparam(-1, 0) == 0xFFFF


def test_key_lparam():
    assert key_lparam(0x1E, False) == 1 | (0x1E << 16)
    assert key_lparam(0x1E, True) == 1 | (0x1E << 16) | (1 << 30) | (1 << 31)


def test_wheel_wparam():
    assert wheel_wparam(-1) == ((-120) & 0xFFFF) << 16
    assert wheel_wparam(2) == 240 << 16


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_win32_calls_raise_off_windows():
    with pytest.raises(NotSupportedError):
        winapi.list_windows()
    winapi.enable_dpi_awareness()  # no-op, must not raise


# ---- Background input against a recording stand-in for Win32 -----------------

@pytest.fixture
def fake_win(monkeypatch):
    posts = []
    state = {"exists": True, "minimized": False}
    monkeypatch.setattr(W, "window_exists", lambda h: state["exists"])
    monkeypatch.setattr(W, "is_minimized", lambda h: state["minimized"])
    monkeypatch.setattr(W, "client_size", lambda h: (400, 300))
    monkeypatch.setattr(W, "child_at", lambda h, x, y: (h + 1, x - 5, y - 5))
    monkeypatch.setattr(W, "client_to_screen", lambda h, x, y: (x + 100, y + 200))
    monkeypatch.setattr(W, "scan_code", lambda vk: vk + 1000)
    monkeypatch.setattr(W, "cursor_pos", lambda: (7, 8))
    monkeypatch.setattr(W, "post", lambda h, m, wp, lp: posts.append((h, m, wp, lp)))
    return posts, state


def test_background_click_sequence(fake_win):
    posts, _ = fake_win
    b = BackgroundInput(10)
    b.move(50, 60)
    b.click("left", 1)
    lp = make_lparam(45, 55)
    assert posts == [(11, W.WM_MOUSEMOVE, 0, lp), (11, W.WM_LBUTTONDOWN, W.MK_LBUTTON, lp), (11, W.WM_LBUTTONUP, 0, lp)]
    assert b.position() == (50, 60)


def test_background_double_right_click(fake_win):
    posts, _ = fake_win
    b = BackgroundInput(10)
    b.click("right", 2)
    msgs = [p[1] for p in posts]
    assert msgs == [W.WM_RBUTTONDOWN, W.WM_RBUTTONUP, W.WM_RBUTTONDBLCLK, W.WM_RBUTTONUP]


def test_background_drag_holds_button_in_move(fake_win):
    posts, _ = fake_win
    b = BackgroundInput(10)
    b.button_down("left")
    b.move(20, 20)
    b.button_up("left")
    assert posts[1] == (11, W.WM_MOUSEMOVE, W.MK_LBUTTON, make_lparam(15, 15))
    assert posts[2][1] == W.WM_LBUTTONUP


def test_background_keys_go_to_last_clicked_child(fake_win):
    posts, _ = fake_win
    b = BackgroundInput(10)
    b.press("a")
    # before any click, keys go to the child at the window centre (child_at stub returns hwnd+1)
    assert posts == [(11, W.WM_KEYDOWN, 0x41, key_lparam(0x41 + 1000, False)),
                     (11, W.WM_KEYUP, 0x41, key_lparam(0x41 + 1000, True))]


def test_background_type_text_and_newline(fake_win):
    posts, _ = fake_win
    BackgroundInput(10).type_text("hé\n")
    assert [(p[1], p[2]) for p in posts] == [(W.WM_CHAR, ord("h")), (W.WM_CHAR, ord("é")), (W.WM_CHAR, 13)]


def test_background_type_text_surrogates(fake_win):
    posts, _ = fake_win
    BackgroundInput(10).type_text("😀")
    assert [p[2] for p in posts] == [0xD83D, 0xDE00]


def test_background_hotkey_order(fake_win):
    posts, _ = fake_win
    BackgroundInput(10).hotkey(["ctrl", "c"])
    assert [(p[1], p[2]) for p in posts] == [(W.WM_KEYDOWN, 0x11), (W.WM_KEYDOWN, 0x43),
                                             (W.WM_KEYUP, 0x43), (W.WM_KEYUP, 0x11)]


def test_background_scroll_uses_screen_coords(fake_win):
    posts, _ = fake_win
    b = BackgroundInput(10)
    b.move(1, 2)
    posts.clear()
    b.scroll(-2)
    assert posts == [(11, W.WM_MOUSEWHEEL, wheel_wparam(-2), make_lparam(101, 202))]


def test_background_window_closed(fake_win):
    _, state = fake_win
    b = BackgroundInput(10)
    state["exists"] = False
    with pytest.raises(WindowGone, match="closed"):
        b.click()


def test_window_screen_gone_and_minimized(fake_win, monkeypatch):
    _, state = fake_win
    monkeypatch.setattr(W, "capture_window", lambda h: np.ones((3, 4, 3), np.uint8))
    s = WindowScreen(10, "background")
    assert s.grab().shape == (3, 4, 3)
    state["minimized"] = True
    with pytest.raises(WindowGone, match="minimized"):
        s.grab()
    state["exists"] = False
    with pytest.raises(WindowGone, match="closed"):
        s.grab()


def test_make_env_not_found(monkeypatch):
    monkeypatch.setattr(W, "list_windows", lambda: [(1, "Other")])
    with pytest.raises(WindowNotFound):
        target.make_env({"input_mode": "background", "target_window": "Notepad"})


def test_make_env_background(fake_win, monkeypatch):
    monkeypatch.setattr(W, "list_windows", lambda: [(42, "Untitled - Notepad")])
    env = target.make_env({"input_mode": "background", "target_window": "Notepad"})
    assert isinstance(env.input, BackgroundInput) and env.input.hwnd == 42
    assert isinstance(env.screen, WindowScreen) and env.screen.mode == "background"


def test_mouse_in_window(monkeypatch):
    monkeypatch.setattr(W, "list_windows", lambda: [(42, "Game")])
    monkeypatch.setattr(W, "cursor_pos", lambda: (300, 400))
    monkeypatch.setattr(W, "screen_to_client", lambda h, x, y: (x - 100, y - 100))
    assert target.mouse_in_window("Game") == (200, 300)
    assert target.mouse_in_window("Nope") is None


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_notepad_background_typing_and_capture():
    # Only touch a Notepad window this test opened: never the user's own documents.
    before = {h for h, _ in winapi.list_windows()}
    subprocess.Popen(["notepad.exe"])
    hwnd = None
    for _ in range(100):
        new = [(h, t) for h, t in winapi.list_windows() if h not in before]
        hwnd = match_window(new, "Notepad")
        if hwnd:
            break
        time.sleep(0.1)
    assert hwnd, "Notepad did not open"
    try:
        b = BackgroundInput(hwnd)
        b.type_text("hello")
        img = WindowScreen(hwnd, "background").grab()
        w, h = winapi.client_size(hwnd)
        assert img.shape[:2] == (h, w)
        assert img.max() > 8
    finally:
        b.hotkey(["ctrl", "a"])  # clear what we typed so closing doesn't ask to save
        b.press("delete")
        time.sleep(0.3)
        winapi.post(hwnd, 0x0010, 0, 0)  # WM_CLOSE


# ---- review fixes: foreground release, minimized windows ---------------------------

class FakePDI:
    def __init__(self):
        self.calls = []
        self.FAILSAFE = True
        self.PAUSE = 0.1

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self.calls.append((name, a, k))


@pytest.fixture
def fg(fake_win, monkeypatch):
    pdi = FakePDI()
    monkeypatch.setitem(sys.modules, "pydirectinput", pdi)
    fronts = []
    monkeypatch.setattr(W, "is_foreground", lambda h: False)
    monkeypatch.setattr(W, "bring_to_front", lambda h: fronts.append(h))
    return pdi, fronts, fake_win[1]


def test_foreground_release_after_window_closed(fg):
    from blockmacro.input_backends import TrackingInput
    pdi, _, state = fg
    t = TrackingInput(target.ForegroundInput(10))
    t.key_down("w")
    t.button_down("left")
    state["exists"] = False
    pdi.calls.clear()
    t.release_all()
    assert ("keyUp", ("w",), {}) in pdi.calls
    assert ("mouseUp", (), {"button": "left"}) in pdi.calls


def test_foreground_release_does_not_steal_focus(fg):
    pdi, fronts, _ = fg
    f = target.ForegroundInput(10)
    f.key_up("w")
    f.button_up("left")
    assert fronts == []


def test_foreground_minimized_fails_instead_of_restoring(fg):
    _, fronts, state = fg
    f = target.ForegroundInput(10)
    state["minimized"] = True
    with pytest.raises(WindowGone, match="minimized"):
        f.press("a")
    assert fronts == []


def test_background_minimized_fails(fake_win):
    posts, state = fake_win
    b = BackgroundInput(10)
    state["minimized"] = True
    with pytest.raises(WindowGone, match="minimized"):
        b.click()
    assert posts == []


def test_background_release_allowed_when_minimized(fake_win):
    posts, state = fake_win
    b = BackgroundInput(10)
    b.key_down("shift")
    state["minimized"] = True
    b.key_up("shift")
    assert posts[-1][1] == W.WM_KEYUP


@pytest.mark.parametrize("visible, cloak, title, pid, expected", [
    (True, 0, "Game", 5, True),
    (True, 2, "Game", 5, True),    # on another virtual desktop (cloaked by the shell)
    (True, 1, "Game", 5, False),   # hidden by its own app (background UWP frames)
    (False, 0, "Game", 5, False),
    (True, 0, "   ", 5, False),
    (True, 0, "BlockMacro", 99, False),  # our own console
])
def test_listable(visible, cloak, title, pid, expected):
    assert W.listable(visible, cloak, title, pid, own_pid=99) is expected
