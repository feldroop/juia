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
_WS_CHILD = 0x40000000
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
    """A tiny top-level standard window on its own message-pump thread."""

    def __init__(
        self,
        title: str,
        *,
        class_name: str = "Edit",
        children: tuple[tuple[str, str, int], ...] = (),
    ) -> None:
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(title, class_name, children), daemon=True
        )
        self._thread.start()
        if not self._ready.wait(5):
            raise AssertionError("native test window did not start")
        if hasattr(self, "_error"):
            raise self._error

    def _run(
        self,
        title: str,
        class_name: str,
        children: tuple[tuple[str, str, int], ...],
    ) -> None:
        try:
            instance = _kernel32.GetModuleHandleW(None)
            hwnd = _user32.CreateWindowExW(
                0,
                class_name,
                title,
                _WS_OVERLAPPEDWINDOW | _WS_VISIBLE,
                100,
                100,
                320,
                90,
                None,
                None,
                instance,
                None,
            )
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self._hwnd: int = int(hwnd)
            for child_class, child_text, control_id in children:
                child = _user32.CreateWindowExW(
                    0,
                    child_class,
                    child_text,
                    _WS_CHILD | _WS_VISIBLE,
                    10,
                    10,
                    120,
                    24,
                    hwnd,
                    control_id,
                    instance,
                    None,
                )
                if not child:
                    raise ctypes.WinError(ctypes.get_last_error())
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

        gone = poll(
            lambda: not window.is_alive,
            bool,
            wait=WaitConfig(timeout=2.0, interval=0.05),
        )
        assert gone.satisfied
        assert _find(title + "-changed") == []
    finally:
        host.dispose()


def test_real_child_windows_are_found_and_manipulated() -> None:
    title = f"juia-native-children-{uuid.uuid4().hex}"
    host = _ThreadWindow(
        title,
        class_name="Static",
        children=(("Edit", "Filename", 101), ("Button", "Enable feature", 102)),
    )
    try:
        found = win32.find_windows(
            process_id=os.getpid(), class_name="Static", text=title, is_visible=True
        )
        assert len(found) == 1
        parent = found[0]

        edits = win32.find_windows(within=parent, class_name="Edit", control_id=101)
        assert len(edits) == 1
        edit = edits[0]
        assert edit.text == "Filename"
        assert edit.class_name == "Edit"
        assert edit.control_id == 101
        assert edit.process_id == os.getpid()
        assert edit.is_visible is True

        edit.set_text("changed")
        assert edit.text == "changed"
        assert [w.handle for w in win32.find_windows(within=parent, text="changed")] == [
            edit.handle
        ]

        buttons = win32.find_windows(within=parent, class_name="Button", text="Enable feature")
        assert len(buttons) == 1
        assert buttons[0].control_id == 102
        assert buttons[0].send_message(0x00F0) == 0  # BM_GETCHECK
    finally:
        host.dispose()
