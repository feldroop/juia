"""A tiny native Win32 window used by the ``win32_native_dialog`` example.

It creates a normal top-level window with three standard child controls (an
Edit, a check box and a Static label) on a background message-pump thread, so
the example needs no third-party application.
"""

import ctypes
import threading
from ctypes import wintypes
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from types import TracebackType

TOP_LEVEL_CLASS = "Static"
WINDOW_TITLE = "juia Win32 demo"
EDIT_ID = 101
CHECKBOX_ID = 102
STATUS_ID = 103

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_WS_EX_TOPMOST = 0x00000008
_WS_OVERLAPPEDWINDOW = 0x00CF0000
_WS_VISIBLE = 0x10000000
_WS_CHILD = 0x40000000
_WS_BORDER = 0x00800000
_WS_CLIPCHILDREN = 0x02000000
_ES_AUTOHSCROLL = 0x0080
_BS_AUTOCHECKBOX = 0x0003
_WM_TIMER = 0x0113
_SW_SHOW = 5
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_DEFAULT_DPI = 96

_user32.CreateWindowExW.argtypes = (
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HANDLE,
    wintypes.HANDLE,
    wintypes.LPVOID,
)
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.DestroyWindow.argtypes = (wintypes.HWND,)
_user32.DestroyWindow.restype = wintypes.BOOL
_user32.IsWindow.argtypes = (wintypes.HWND,)
_user32.IsWindow.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
)
_user32.GetMessageW.restype = wintypes.BOOL
_user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
_user32.TranslateMessage.restype = wintypes.BOOL
_user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
_user32.DispatchMessageW.restype = ctypes.c_ssize_t
_user32.SetTimer.argtypes = (wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID)
_user32.SetTimer.restype = ctypes.c_size_t
_user32.KillTimer.argtypes = (wintypes.HWND, ctypes.c_size_t)
_user32.KillTimer.restype = wintypes.BOOL
_user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
_user32.GetDpiForWindow.restype = wintypes.UINT
_user32.SetWindowPos.argtypes = (
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
_user32.SetWindowPos.restype = wintypes.BOOL
_user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
_user32.ShowWindow.restype = wintypes.BOOL
_kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class NativeDialog:
    """Context manager hosting the demo window until its ``with`` block ends."""

    def __init__(self) -> None:
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise RuntimeError("native demo window did not start")
        if self._error is not None:
            raise self._error

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        if self._thread.is_alive():
            raise RuntimeError("native demo window thread did not stop")

    def _run(self) -> None:
        parent = 0
        timer = 0
        try:
            instance = _kernel32.GetModuleHandleW(None)
            # Create hidden first so sizes can be scaled for the window's DPI
            # before it is shown.
            parent = self._create(
                _WS_EX_TOPMOST,
                TOP_LEVEL_CLASS,
                WINDOW_TITLE,
                _WS_OVERLAPPEDWINDOW | _WS_CLIPCHILDREN,
                0,
                0,
                100,
                100,
                None,
                0,
                instance,
            )
            dpi = int(_user32.GetDpiForWindow(parent)) or _DEFAULT_DPI

            def px(value: int) -> int:
                return round(value * dpi / _DEFAULT_DPI)

            self._create(
                0,
                "Edit",
                "Ada Lovelace",
                _WS_CHILD | _WS_VISIBLE | _WS_BORDER | _ES_AUTOHSCROLL,
                px(24),
                px(24),
                px(472),
                px(32),
                parent,
                EDIT_ID,
                instance,
            )
            self._create(
                0,
                "Button",
                "Enable feature",
                _WS_CHILD | _WS_VISIBLE | _BS_AUTOCHECKBOX,
                px(24),
                px(76),
                px(300),
                px(28),
                parent,
                CHECKBOX_ID,
                instance,
            )
            self._create(
                0,
                "Static",
                "Status: waiting",
                _WS_CHILD | _WS_VISIBLE,
                px(24),
                px(122),
                px(472),
                px(28),
                parent,
                STATUS_ID,
                instance,
            )
            if not _user32.SetWindowPos(
                parent,
                None,
                px(120),
                px(120),
                px(520),
                px(280),
                _SWP_NOZORDER | _SWP_NOACTIVATE,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            _user32.ShowWindow(parent, _SW_SHOW)
            # A thread timer wakes GetMessage so stopping does not depend on the
            # window still existing.
            timer = _user32.SetTimer(None, 0, 25, None)
            self._ready.set()
            msg = wintypes.MSG()
            while True:
                result = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result <= 0:
                    break
                if msg.message == _WM_TIMER and self._stop.is_set():
                    break
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        except BaseException as exc:
            self._error = exc
            self._ready.set()
        finally:
            if parent and _user32.IsWindow(parent):
                _user32.DestroyWindow(parent)
            if timer:
                _user32.KillTimer(None, timer)

    @staticmethod
    def _create(
        exstyle: int,
        class_name: str,
        title: str,
        style: int,
        x: int,
        y: int,
        width: int,
        height: int,
        parent: int | None,
        control_id: int,
        instance: int,
    ) -> int:
        hwnd = _user32.CreateWindowExW(
            exstyle,
            class_name,
            title,
            style,
            x,
            y,
            width,
            height,
            parent,
            control_id or None,
            instance,
            None,
        )
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        return int(hwnd)
