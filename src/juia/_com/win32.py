"""Low-level Win32 window helpers (``ctypes``).

This is the single place that talks to ``user32`` for window discovery,
properties, messages and activation. The public ``juia.win32`` module wraps
these primitives as :class:`~juia.win32.NativeWindow`.

Everything above this layer works with the typed helpers here and never touches
``ctypes`` directly. No helper in this module calls UIA.
"""

import ctypes
import time
from ctypes import wintypes
from typing import NoReturn

_user32 = ctypes.WinDLL("user32", use_last_error=True)


def _raise_win_error(action: str) -> NoReturn:
    """Raise ``OSError`` for the last Win32 error, prefixed with the action."""
    cause = ctypes.WinError(ctypes.get_last_error())
    raise OSError(f"{action} failed: {cause}") from cause


# -- Messaging ---------------------------------------------------------------

# The no-op message -- sending it via SendMessageTimeout is the canonical way
# to check whether a window's thread is pumping its message queue.
# See https://learn.microsoft.com/windows/win32/winmsg/wm-null
WM_NULL = 0x0000

# The close request posted by the window manager when a user clicks the title-bar
# X or presses Alt+F4. Posting it asks the application to shut down gracefully
# (running its own handlers and any "save changes?" prompts) rather than having
# its process terminated.
# See https://learn.microsoft.com/windows/win32/winmsg/wm-close
WM_CLOSE = 0x0010

WM_SETTEXT = 0x000C
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E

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

_ERROR_TIMEOUT = 1460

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
_user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_user32.PostMessageW.restype = wintypes.BOOL


def send_message(
    hwnd: int,
    msg: int,
    wparam: int,
    lparam: int,
    timeout_ms: int,
) -> int:
    """Send ``msg`` with a bounded wait and return the window's result.

    Raises :class:`TimeoutError` when the target does not process the message
    within ``timeout_ms`` and :class:`OSError` for other delivery failures.
    """
    result = _ULONG_PTR(0)
    action = f"SendMessageTimeoutW(0x{msg:X}) to hwnd=0x{hwnd:X}"
    ok = _user32.SendMessageTimeoutW(
        hwnd, msg, wparam, lparam, SMTO_NORMAL, timeout_ms, ctypes.byref(result)
    )
    if not ok:
        error = ctypes.get_last_error()
        if error == _ERROR_TIMEOUT:
            raise TimeoutError(f"{action} timed out after {timeout_ms} ms")
        _raise_win_error(action)
    return int(result.value)


def post_message(hwnd: int, msg: int, wparam: int, lparam: int) -> None:
    """Post ``msg`` without waiting; raises ``OSError`` if it cannot be queued."""
    if not _user32.PostMessageW(hwnd, msg, wparam, lparam):
        _raise_win_error(f"PostMessageW(0x{msg:X}) to hwnd=0x{hwnd:X}")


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


def post_close(hwnd: int) -> bool:
    """Post a graceful ``WM_CLOSE`` to ``hwnd``.

    Returns ``True`` if the message was queued. ``PostMessage`` does not wait for
    the window to process it, and fails if the caller lacks the rights (e.g. a
    lower-integrity process messaging a higher-integrity one -- UIPI).
    """
    try:
        post_message(hwnd, WM_CLOSE, 0, 0)
    except OSError:
        return False
    return True


# -- Window properties -------------------------------------------------------

# A malformed/hostile window must not make us allocate an arbitrary buffer.
_MAX_WINDOW_TEXT = 1_048_576

_user32.IsWindow.argtypes = (wintypes.HWND,)
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsWindowVisible.argtypes = (wintypes.HWND,)
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.IsWindowEnabled.argtypes = (wintypes.HWND,)
_user32.IsWindowEnabled.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetDlgCtrlID.argtypes = (wintypes.HWND,)
_user32.GetDlgCtrlID.restype = ctypes.c_int
_user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
_user32.GetWindowTextLengthW.restype = ctypes.c_int
_user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_user32.GetWindowTextW.restype = ctypes.c_int


def is_window(hwnd: int) -> bool:
    """Whether ``hwnd`` currently identifies a window."""
    return bool(_user32.IsWindow(hwnd))


def is_window_visible(hwnd: int) -> bool:
    """Whether the window and all its ancestors have ``WS_VISIBLE``."""
    return bool(_user32.IsWindowVisible(hwnd))


def is_window_enabled(hwnd: int) -> bool:
    """Whether the window itself is enabled (ancestors are not considered)."""
    return bool(_user32.IsWindowEnabled(hwnd))


def window_process_id(hwnd: int) -> int:
    """Return the id of the process owning ``hwnd``."""
    pid = wintypes.DWORD()
    if not _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        _raise_win_error(f"GetWindowThreadProcessId(hwnd=0x{hwnd:X})")
    return int(pid.value)


def window_control_id(hwnd: int) -> int:
    """Return the control identifier of ``hwnd`` (``0`` if it has none)."""
    return int(_user32.GetDlgCtrlID(hwnd))


def window_class_name(hwnd: int) -> str:
    """Return the window class name."""
    buffer = ctypes.create_unicode_buffer(257)
    if not _user32.GetClassNameW(hwnd, buffer, len(buffer)):
        _raise_win_error(f"GetClassNameW(hwnd=0x{hwnd:X})")
    return buffer.value


def window_rectangle(hwnd: int) -> tuple[int, int, int, int]:
    """Return the ``GetWindowRect`` bounds as ``(left, top, right, bottom)``."""
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        _raise_win_error(f"GetWindowRect(hwnd=0x{hwnd:X})")
    return (rect.left, rect.top, rect.right, rect.bottom)


def window_caption(hwnd: int) -> str:
    """Read a window's caption without sending messages (safe cross-process)."""
    length = _user32.GetWindowTextLengthW(hwnd)
    size = min(max(length, 0), _MAX_WINDOW_TEXT) + 1
    buffer = ctypes.create_unicode_buffer(size)
    _user32.GetWindowTextW(hwnd, buffer, size)
    return buffer.value


def window_text(hwnd: int, timeout_ms: int) -> str:
    """Read window/control text via bounded ``WM_GETTEXT`` within one timeout budget."""
    started = time.monotonic()
    length = send_message(hwnd, WM_GETTEXTLENGTH, 0, 0, timeout_ms)
    if length <= 0:
        return ""
    elapsed_ms = int((time.monotonic() - started) * 1000)
    remaining_ms = max(1, timeout_ms - elapsed_ms)
    size = min(length, _MAX_WINDOW_TEXT) + 1
    buffer = ctypes.create_unicode_buffer(size)
    send_message(hwnd, WM_GETTEXT, size, ctypes.addressof(buffer), remaining_ms)
    return buffer.value


def set_window_text(hwnd: int, text: str, timeout_ms: int) -> None:
    """Set window/control text via a bounded, system-marshalled ``WM_SETTEXT``."""
    buffer = ctypes.create_unicode_buffer(text)
    result = send_message(hwnd, WM_SETTEXT, 0, ctypes.addressof(buffer), timeout_ms)
    if not result:
        raise OSError(f"WM_SETTEXT was not accepted by hwnd=0x{hwnd:X}")


# -- Enumeration -------------------------------------------------------------

# Signature of the ``EnumWindows`` callback: ``BOOL CALLBACK(HWND, LPARAM)``.
_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_user32.EnumWindows.argtypes = (_WNDENUMPROC, wintypes.LPARAM)
_user32.EnumWindows.restype = wintypes.BOOL
_user32.EnumChildWindows.argtypes = (wintypes.HWND, _WNDENUMPROC, wintypes.LPARAM)
_user32.EnumChildWindows.restype = wintypes.BOOL


def all_top_level_window_handles() -> list[int]:
    """Return every top-level window handle in enumeration order."""
    handles: list[int] = []

    def _collect(hwnd: int, _lparam: int) -> bool:
        handles.append(int(hwnd))
        return True

    _user32.EnumWindows(_WNDENUMPROC(_collect), 0)
    return handles


def top_level_window_handles(pid: int) -> list[int]:
    """Return the visible top-level window handles owned by ``pid``.

    Wraps ``EnumWindows``: enumerates every top-level window, keeps the visible
    ones whose owning process is ``pid``. Message-only windows are not top-level
    and are therefore not enumerated.
    """
    handles: list[int] = []

    def _collect(hwnd: int, _lparam: int) -> bool:
        owner = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _user32.IsWindowVisible(hwnd):
            handles.append(int(hwnd))
        return True

    _user32.EnumWindows(_WNDENUMPROC(_collect), 0)
    return handles


def child_window_handles(parent_hwnd: int) -> list[int]:
    """Return all descendant window handles of ``parent_hwnd`` (not just direct children)."""
    handles: list[int] = []

    def _collect(hwnd: int, _lparam: int) -> bool:
        handles.append(int(hwnd))
        return True

    _user32.EnumChildWindows(parent_hwnd, _WNDENUMPROC(_collect), 0)
    return handles


# -- Activation --------------------------------------------------------------

# GetAncestor flags and ShowWindowAsync command used by NativeWindow.activate.
GA_ROOT = 2
SW_RESTORE = 9

_user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
_user32.GetAncestor.restype = wintypes.HWND
_user32.IsIconic.argtypes = (wintypes.HWND,)
_user32.IsIconic.restype = wintypes.BOOL
_user32.ShowWindowAsync.argtypes = (wintypes.HWND, ctypes.c_int)
_user32.ShowWindowAsync.restype = wintypes.BOOL
_user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
_user32.SetForegroundWindow.restype = wintypes.BOOL
_user32.GetForegroundWindow.argtypes = ()
_user32.GetForegroundWindow.restype = wintypes.HWND


def root_window(hwnd: int) -> int:
    """Return the root (top-level) ancestor of ``hwnd``, or ``0``."""
    return int(_user32.GetAncestor(hwnd, GA_ROOT) or 0)


def is_minimized(hwnd: int) -> bool:
    """Whether ``hwnd`` is minimized."""
    return bool(_user32.IsIconic(hwnd))


def restore_window(hwnd: int) -> bool:
    """Request restoring a minimized window with ``ShowWindowAsync(SW_RESTORE)``."""
    return bool(_user32.ShowWindowAsync(hwnd, SW_RESTORE))


def set_foreground_window(hwnd: int) -> bool:
    """Ask Windows to make ``hwnd`` the foreground window."""
    return bool(_user32.SetForegroundWindow(hwnd))


def get_foreground_window() -> int:
    """Return the current foreground window handle, or ``0``."""
    return int(_user32.GetForegroundWindow() or 0)
