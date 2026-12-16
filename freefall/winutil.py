"""Small Windows helpers. Every function is a harmless no-op on other systems."""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011


def _user32():
    import ctypes

    return ctypes.windll.user32


def foreground_hwnd() -> int:
    if not IS_WINDOWS:
        return 0
    return int(_user32().GetForegroundWindow() or 0)


def window_title(hwnd: int) -> str:
    if not IS_WINDOWS or not hwnd:
        return ""
    import ctypes

    u = _user32()
    length = u.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    u.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def foreground_window_title() -> str:
    return window_title(foreground_hwnd())


def set_foreground(hwnd: int) -> None:
    if IS_WINDOWS and hwnd:
        try:
            _user32().SetForegroundWindow(hwnd)
        except Exception:
            pass


def toplevel_hwnd(tk_window) -> int:
    """The real window handle behind a Tk window."""
    if not IS_WINDOWS:
        return 0
    tk_window.update_idletasks()
    return int(_user32().GetParent(tk_window.winfo_id()) or tk_window.winfo_id())


def make_click_through(hwnd: int) -> None:
    """Mouse clicks pass straight through the window to whatever is below."""
    if not IS_WINDOWS or not hwnd:
        return
    u = _user32()
    style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
    u.SetWindowLongW(
        hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    )


def exclude_from_capture(hwnd: int) -> bool:
    """Hide the window from screenshots (Windows 10 2004 or later).

    Claude then never sees our own overlay drawings.
    """
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        return bool(_user32().SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False
