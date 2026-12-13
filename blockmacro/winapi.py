"""Thin ctypes wrappers around the Win32 calls BlockMacro needs.

Pure helpers work everywhere. Every Win32 function raises NotSupportedError
off Windows, so the rest of the app still imports (and is tested) on Linux.
"""
from __future__ import annotations

import ctypes
import os
import sys

import numpy as np

IS_WINDOWS = sys.platform == "win32"

# Window messages
WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x0201, 0x0202, 0x0203
WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDBLCLK = 0x0204, 0x0205, 0x0206
WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDBLCLK = 0x0207, 0x0208, 0x0209
WM_MOUSEWHEEL = 0x020A
MK_LBUTTON, MK_RBUTTON, MK_MBUTTON = 0x0001, 0x0002, 0x0010

PW_CLIENTONLY, PW_RENDERFULLCONTENT = 0x1, 0x2
DWMWA_CLOAKED = 14
DWM_CLOAKED_APP = 0x1  # hidden by its own app (e.g. background UWP frames); 0x2 = another virtual desktop
ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x1, 0x2
CWP_SKIPINVISIBLE, CWP_SKIPTRANSPARENT = 0x1, 0x4
SW_RESTORE = 9
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
INPUT_KEYBOARD = 1


class NotSupportedError(RuntimeError):
    pass


def _require() -> None:
    if not IS_WINDOWS:
        raise NotSupportedError("This feature needs Windows")


# ---- pure helpers ---------------------------------------------------------------

def make_lparam(x: int, y: int) -> int:
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def key_lparam(scan: int, up: bool) -> int:
    lp = 1 | ((int(scan) & 0xFF) << 16)
    if up:
        lp |= (1 << 30) | (1 << 31)
    return lp


def wheel_wparam(clicks: int) -> int:
    return ((int(clicks) * 120) & 0xFFFF) << 16


# ---- Win32 bindings --------------------------------------------------------------

if IS_WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    HWND, HDC, HBITMAP = wintypes.HWND, wintypes.HDC, wintypes.HBITMAP
    LPARAM, WPARAM, UINT, BOOL, INT = wintypes.LPARAM, wintypes.WPARAM, wintypes.UINT, wintypes.BOOL, ctypes.c_int
    POINT, RECT = wintypes.POINT, wintypes.RECT
    ULONG_PTR = ctypes.c_size_t

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    WNDENUMPROC = ctypes.WINFUNCTYPE(BOOL, HWND, LPARAM)

    def _sig(fn, argtypes, restype):
        fn.argtypes = argtypes
        fn.restype = restype

    _sig(user32.EnumWindows, [WNDENUMPROC, LPARAM], BOOL)
    _sig(user32.IsWindowVisible, [HWND], BOOL)
    _sig(user32.IsWindow, [HWND], BOOL)
    _sig(user32.IsIconic, [HWND], BOOL)
    _sig(user32.GetWindowTextLengthW, [HWND], INT)
    _sig(user32.GetWindowTextW, [HWND, wintypes.LPWSTR, INT], INT)
    _sig(user32.GetWindowThreadProcessId, [HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
    _sig(user32.GetClientRect, [HWND, ctypes.POINTER(RECT)], BOOL)
    _sig(user32.ClientToScreen, [HWND, ctypes.POINTER(POINT)], BOOL)
    _sig(user32.ScreenToClient, [HWND, ctypes.POINTER(POINT)], BOOL)
    _sig(user32.GetCursorPos, [ctypes.POINTER(POINT)], BOOL)
    _sig(user32.GetForegroundWindow, [], HWND)
    _sig(user32.SetForegroundWindow, [HWND], BOOL)
    _sig(user32.BringWindowToTop, [HWND], BOOL)
    _sig(user32.ShowWindow, [HWND, INT], BOOL)
    _sig(user32.AttachThreadInput, [wintypes.DWORD, wintypes.DWORD, BOOL], BOOL)
    _sig(user32.ChildWindowFromPointEx, [HWND, POINT, UINT], HWND)
    _sig(user32.MapWindowPoints, [HWND, HWND, ctypes.POINTER(POINT), UINT], INT)
    _sig(user32.PostMessageW, [HWND, UINT, WPARAM, LPARAM], BOOL)
    _sig(user32.MapVirtualKeyW, [UINT, UINT], UINT)
    _sig(user32.SendInput, [UINT, ctypes.POINTER(INPUT), INT], UINT)
    _sig(user32.GetDC, [HWND], HDC)
    _sig(user32.ReleaseDC, [HWND, HDC], INT)
    _sig(user32.PrintWindow, [HWND, HDC, UINT], BOOL)
    _sig(gdi32.CreateCompatibleDC, [HDC], HDC)
    _sig(gdi32.CreateCompatibleBitmap, [HDC, INT, INT], HBITMAP)
    _sig(gdi32.SelectObject, [HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ)
    _sig(gdi32.DeleteObject, [wintypes.HGDIOBJ], BOOL)
    _sig(gdi32.DeleteDC, [HDC], BOOL)
    _sig(gdi32.GetDIBits, [HDC, HBITMAP, UINT, UINT, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), UINT], INT)
    _sig(kernel32.GetCurrentThreadId, [], wintypes.DWORD)
    _sig(kernel32.SetThreadExecutionState, [wintypes.DWORD], wintypes.DWORD)


def _h(hwnd: int) -> int:
    return int(hwnd)


# ---- Win32 functions ---------------------------------------------------------------

def enable_dpi_awareness() -> None:
    """Make screenshots, window sizes and mouse coordinates all use real pixels."""
    if not IS_WINDOWS:
        return
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            return
    except AttributeError:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except (AttributeError, OSError):
        pass
    try:
        user32.SetProcessDPIAware()
    except AttributeError:
        pass


def _cloak(hwnd) -> int:
    try:
        cloaked = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return cloaked.value
    except (AttributeError, OSError):
        return 0


def listable(visible: bool, cloak: int, title: str, pid: int, own_pid: int) -> bool:
    """Whether a top-level window belongs in the window list. Windows on other virtual desktops
    are cloaked by the shell and still count; windows hidden by their own app do not."""
    return bool(visible) and not (cloak & DWM_CLOAKED_APP) and bool(title.strip()) and pid != own_pid


def keep_awake(on: bool) -> None:
    """Keep the screen on and the PC awake (per thread: call from the thread that runs the macro)."""
    _require()
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED if on else ES_CONTINUOUS
    kernel32.SetThreadExecutionState(flags)


def list_windows() -> list[tuple[int, str]]:
    _require()
    result: list[tuple[int, str]] = []
    own_pid = os.getpid()

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if listable(True, _cloak(hwnd), buf.value, pid.value, own_pid):
            result.append((int(hwnd), buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return result


def window_exists(hwnd: int) -> bool:
    _require()
    return bool(user32.IsWindow(_h(hwnd)))


def is_minimized(hwnd: int) -> bool:
    _require()
    return bool(user32.IsIconic(_h(hwnd)))


def client_size(hwnd: int) -> tuple[int, int]:
    _require()
    rect = RECT()
    user32.GetClientRect(_h(hwnd), ctypes.byref(rect))
    return rect.right - rect.left, rect.bottom - rect.top


def client_to_screen(hwnd: int, x: int, y: int) -> tuple[int, int]:
    _require()
    pt = POINT(int(x), int(y))
    user32.ClientToScreen(_h(hwnd), ctypes.byref(pt))
    return pt.x, pt.y


def screen_to_client(hwnd: int, sx: int, sy: int) -> tuple[int, int]:
    _require()
    pt = POINT(int(sx), int(sy))
    user32.ScreenToClient(_h(hwnd), ctypes.byref(pt))
    return pt.x, pt.y


def cursor_pos() -> tuple[int, int]:
    _require()
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def is_foreground(hwnd: int) -> bool:
    _require()
    fg = user32.GetForegroundWindow()
    return bool(fg) and int(fg) == int(hwnd)


def bring_to_front(hwnd: int) -> None:
    """Restore and focus the window. Windows limits focus stealing, so attach to the
    current foreground thread's input queue while switching."""
    _require()
    h = _h(hwnd)
    if user32.IsIconic(h):
        user32.ShowWindow(h, SW_RESTORE)
    fg = user32.GetForegroundWindow()
    this_thread = kernel32.GetCurrentThreadId()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_thread and fg_thread != this_thread:
        attached = bool(user32.AttachThreadInput(this_thread, fg_thread, True))
    try:
        user32.BringWindowToTop(h)
        user32.SetForegroundWindow(h)
    finally:
        if attached:
            user32.AttachThreadInput(this_thread, fg_thread, False)


def capture_window(hwnd: int) -> np.ndarray:
    """BGR image of the window's client area, even when other windows cover it."""
    _require()
    h = _h(hwnd)
    w, ht = client_size(hwnd)
    if w <= 0 or ht <= 0:
        return np.zeros((1, 1, 3), np.uint8)
    hdc_win = user32.GetDC(h)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    bmp = gdi32.CreateCompatibleBitmap(hdc_win, w, ht)
    old = gdi32.SelectObject(hdc_mem, bmp)
    try:
        user32.PrintWindow(h, hdc_mem, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = w
        info.bmiHeader.biHeight = -ht  # top-down rows
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0  # BI_RGB
        buf = np.empty((ht, w, 4), np.uint8)
        gdi32.GetDIBits(hdc_mem, bmp, 0, ht, buf.ctypes.data, ctypes.byref(info), 0)
        return np.ascontiguousarray(buf[:, :, :3])
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(h, hdc_win)


def child_at(hwnd: int, x: int, y: int) -> tuple[int, int, int]:
    """Deepest visible child window under a client point, and the point in its coordinates."""
    _require()
    cur = _h(hwnd)
    pt = POINT(int(x), int(y))
    for _ in range(32):
        child = user32.ChildWindowFromPointEx(cur, pt, CWP_SKIPINVISIBLE | CWP_SKIPTRANSPARENT)
        if not child or int(child) == int(cur or 0):
            break
        user32.MapWindowPoints(cur, child, ctypes.byref(pt), 1)
        cur = child
    return int(cur), pt.x, pt.y


def post(hwnd: int, msg: int, wparam: int, lparam: int) -> None:
    _require()
    user32.PostMessageW(_h(hwnd), msg, wparam, lparam)


def scan_code(vk: int) -> int:
    _require()
    return int(user32.MapVirtualKeyW(vk, 0))


def send_unicode_text(text: str) -> None:
    """Type text into the focused window as Unicode characters (SendInput)."""
    _require()
    units = text.encode("utf-16-le")
    codes = [int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)]
    events = []
    for code in codes:
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.u.ki = KEYBDINPUT(0, code, flags, 0, 0)
            events.append(inp)
    if events:
        arr = (INPUT * len(events))(*events)
        user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
