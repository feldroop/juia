"""Low-level Win32 message helpers (``ctypes``).

This is the single place that talks to ``user32`` for window-message probing
currently just the ``SendMessageTimeout`` responsiveness check used by
:meth:`juia.element.Element.wait_until_responsive`.

Everything above this layer works with the typed helpers here and never touches
``ctypes`` directly.
"""

import ctypes
from ctypes import wintypes

_user32 = ctypes.WinDLL("user32", use_last_error=True)

# The no-op message -- sending it via SendMessageTimeout is the canonical way
# to check whether a window's thread is pumping its message queue.
# See https://learn.microsoft.com/windows/win32/winmsg/wm-null
WM_NULL = 0x0000

# SendMessageTimeout flags (a subset). See WinUser.h SendMessageTimeoutFlags.
# * SMTO_NORMAL -- block for the full timeout, then return.
# * SMTO_ABORTIFHUNG -- return immediately if the target thread appears hung.
# * SMTO_BLOCK -- block the caller from processing its own messages while waiting.
# * SMTO_NOTIMEOUTIFNOTHUNG -- ignore the timeout as long as the thread isn't hung.
# juia uses SMTO_NORMAL (matching FlaUI): a genuine bounded responsiveness probe.
SMTO_NORMAL = 0x0000
SMTO_BLOCK = 0x0001
SMTO_ABORTIFHUNG = 0x0002
SMTO_NOTIMEOUTIFNOTHUNG = 0x0008

# SendMessageTimeout returns a pointer-sized value (PDWORD_PTR). ``wintypes``
# does not expose ``ULONG_PTR`` directly; ``c_size_t`` is pointer-sized on both
# 32- and 64-bit Windows and is the standard ctypes choice for this. Using the
# default ``c_int`` restype would truncate on 64-bit (same lesson as the GDI
# handles in ``_com/gdi.py`` and the DPI context handle in ``_com/dpi.py``).
# A non-zero return means the window processed the message within the timeout;
# zero means it timed out or failed.
_ULONG_PTR = ctypes.c_size_t

_user32.SendMessageTimeoutW.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(_ULONG_PTR),
)
_user32.SendMessageTimeoutW.restype = _ULONG_PTR


def send_message_timeout(
    hwnd: int,
    msg: int,
    wparam: int,
    lparam: int,
    flags: int,
    timeout_ms: int,
) -> int:
    """Send ``msg`` to ``hwnd`` via ``SendMessageTimeout`` and return the result.

    Returns a non-zero value if the window processed the message within
    ``timeout_ms``; zero if it timed out or the call failed. The caller decides
    how to interpret the result.

    ``flags`` is a combination of the ``SMTO_*`` constants.
    """
    result = _ULONG_PTR(0)
    ret = _user32.SendMessageTimeoutW(
        hwnd, msg, wparam, lparam, flags, timeout_ms, ctypes.byref(result)
    )
    return int(ret)
