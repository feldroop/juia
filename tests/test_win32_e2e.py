"""Real-HWND tests for juia.win32 (no UIA and no third-party application)."""

import ctypes
import os
import threading
import uuid
from ctypes import wintypes

import pytest

from juia import WaitConfig, poll, win32

pytestmark = pytest.mark.e2e

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_WS_OVERLAPPEDWINDOW = 0x00CF0000
_WS_VISIBLE = 0x10000000
_WM_TIMER = 0x0113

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
_kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class _ThreadWindow:
    """A tiny top-level standard Edit window on its own message-pump thread."""

    def __init__(self, title: str) -> None:
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(title,), daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise AssertionError("native test window did not start")
        if hasattr(self, "_error"):
            raise self._error

    def _run(self, title: str) -> None:
        try:
            hwnd = _user32.CreateWindowExW(
                0,
                "Edit",
                title,
                _WS_OVERLAPPEDWINDOW | _WS_VISIBLE,
                100,
                100,
                320,
                90,
                None,
                None,
                _kernel32.GetModuleHandleW(None),
                None,
            )
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self._hwnd: int = int(hwnd)
            # Thread timers wake GetMessage so shutdown does not depend on the
            # window still existing (or on WM_QUIT arriving).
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
            if _user32.IsWindow(hwnd):
                _user32.DestroyWindow(hwnd)
            _user32.KillTimer(None, timer)
        except BaseException as exc:
            self._error = exc
            self._ready.set()

    def dispose(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        assert not self._thread.is_alive(), "native test window thread did not stop"


def _find(title: str) -> list[win32.NativeWindow]:
    return win32.find_windows(
        process_id=os.getpid(), class_name="Edit", text=title, is_visible=True
    )


def test_real_window_properties_text_messages_and_close() -> None:
    title = f"juia-native-e2e-{uuid.uuid4().hex}"
    host = _ThreadWindow(title)
    try:
        found = _find(title)
        assert len(found) == 1
        window = found[0]

        assert window.handle == host._hwnd
        assert window.text == title
        assert window.class_name == "Edit"
        assert window.control_id == 0
        assert window.process_id == os.getpid()
        assert window.is_visible is True
        assert window.is_enabled is True
        assert window.rectangle.left == 100
        assert window.rectangle.top == 100
        assert window.rectangle.width >= 320
        assert window.rectangle.height >= 90

        window.set_text(title + "-changed")
        assert window.text == title + "-changed"
        assert [w.handle for w in _find(title + "-changed")] == [window.handle]

        assert window.send_message(0x0000) == 0  # WM_NULL: valid zero result

        window.close()

        def handle_gone() -> bool:
            try:
                _ = window.text
            except win32.NativeWindowNotAvailableError:
                return True
            return False

        gone = poll(
            handle_gone,
            bool,
            wait=WaitConfig(timeout=2.0, interval=0.05),
        )
        assert gone.satisfied
        assert _find(title + "-changed") == []
    finally:
        host.dispose()
