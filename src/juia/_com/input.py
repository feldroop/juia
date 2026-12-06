"""Low-level Win32 input synthesis (``ctypes``).

This is the single place that talks to ``user32`` for *synthesized input* (mouse
and, later, keyboard). It uses the modern ``SendInput`` API -- not the deprecated
``mouse_event`` -- and batches events so a down/up pair is injected atomically
(nothing, not the real user nor another injector, can interleave between them).

Everything above this layer works with the typed helpers here and never touches
``ctypes`` directly.
"""

import ctypes
from ctypes import wintypes
from typing import NoReturn

_user32 = ctypes.WinDLL("user32", use_last_error=True)


def _raise_win_error(action: str) -> NoReturn:
    """Raise an ``OSError`` for the last Win32 error, prefixed with the action."""
    cause = ctypes.WinError(ctypes.get_last_error())
    raise OSError(f"{action} failed: {cause}") from cause


# -- SendInput structures ----------------------------------------------------
# See https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput

_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1

# MOUSEINPUT.dwFlags
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

# KEYBDINPUT.dwFlags
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

# GetSystemMetrics indices we use.
_SM_SWAPBUTTON = 23

#: One "notch" of the mouse wheel, per the Win32 convention.
WHEEL_DELTA = 120


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    )


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    )


class _INPUT(ctypes.Structure):
    class _VALUE(ctypes.Union):
        _fields_ = (
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
        )

    _anonymous_ = ("value",)
    _fields_ = (
        ("type", wintypes.DWORD),
        ("value", _VALUE),
    )


_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
_user32.SetCursorPos.restype = wintypes.BOOL
_user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
_user32.GetCursorPos.restype = wintypes.BOOL
_user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
_user32.GetSystemMetrics.restype = ctypes.c_int
_user32.GetDoubleClickTime.argtypes = ()
_user32.GetDoubleClickTime.restype = wintypes.UINT
_user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
_user32.VkKeyScanW.restype = wintypes.SHORT


def _mouse_input(flags: int, data: int = 0) -> _INPUT:
    event = _INPUT()
    event.type = _INPUT_MOUSE
    event.mi = _MOUSEINPUT(dx=0, dy=0, mouseData=data, dwFlags=flags, time=0, dwExtraInfo=None)
    return event


def _keyboard_input(vk: int, scan: int = 0, flags: int = 0) -> _INPUT:
    """Build a keyboard ``INPUT`` struct.

    ``vk`` is the virtual-key code (set to 0 when sending a Unicode packet).
    ``scan`` is the scan code, or the UTF-16 code point when ``KEYEVENTF_UNICODE``
    is set. ``flags`` is a combination of ``KEYEVENTF_*`` values.
    """
    event = _INPUT()
    event.type = _INPUT_KEYBOARD
    event.ki = _KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    return event


def send_keyboard_events(events: list[_INPUT]) -> None:
    """Inject a batch of keyboard events atomically via ``SendInput``.

    Sending them in one call guarantees the OS delivers them contiguously -- e.g.
    a modifier down / key down / key up / modifier up chord cannot be split by
    other input.

    Raises :class:`OSError` if the injection is blocked (e.g. by UIPI).
    """
    if not events:
        return
    array_type = _INPUT * len(events)
    array = array_type(*events)
    sent = _user32.SendInput(len(events), array, ctypes.sizeof(_INPUT))
    if sent != len(events):
        _raise_win_error(f"SendInput for {len(events)} keyboard event(s)")


def vk_key_scan(character: str) -> int:
    """Translate ``character`` to a (virtual-key, shift-state) packed value.

    Returns the low byte (virtual-key code) in the low byte and the modifier
    bitmask in the high byte, or ``-1`` (``0xFFFF``) if the current keyboard
    layout cannot produce the character. Mirrors the Win32 ``VkKeyScanW`` return.
    """
    return int(_user32.VkKeyScanW(character))


def send_mouse_events(events: list[tuple[int, int]]) -> None:
    """Inject a batch of mouse events atomically via ``SendInput``.

    ``events`` is a list of ``(flags, data)`` pairs (``data`` is the wheel/x-button
    payload, usually ``0``). Sending them in one call guarantees the OS delivers
    them contiguously -- e.g. a button down/up pair cannot be split by other input.

    Raises :class:`OSError` if the injection is blocked (e.g. by a higher-integrity
    window), so callers never silently miss an input.
    """
    if not events:
        return
    array_type = _INPUT * len(events)
    array = array_type(*(_mouse_input(flags, data) for flags, data in events))
    sent = _user32.SendInput(len(events), array, ctypes.sizeof(_INPUT))
    if sent != len(events):
        _raise_win_error(f"SendInput for {len(events)} mouse event(s)")


def get_cursor_pos() -> tuple[int, int]:
    """Return the current cursor position in screen pixels."""
    point = wintypes.POINT()
    if not _user32.GetCursorPos(ctypes.byref(point)):
        _raise_win_error("GetCursorPos")
    return point.x, point.y


def set_cursor_pos(x: int, y: int) -> None:
    """Move the cursor to ``(x, y)`` in screen pixels (no retry)."""
    if not _user32.SetCursorPos(x, y):
        _raise_win_error(f"SetCursorPos({x}, {y})")


def buttons_swapped() -> bool:
    """Whether the system has the left/right mouse buttons swapped (left-handed)."""
    return _user32.GetSystemMetrics(_SM_SWAPBUTTON) != 0


def double_click_time() -> float:
    """The system double-click interval, in seconds."""
    return _user32.GetDoubleClickTime() / 1000.0
