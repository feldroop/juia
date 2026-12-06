"""Thread-level DPI awareness helpers.

Windows DPI scaling virtualizes screen coordinates for DPI-unaware processes: a
display at 250% scaling reports logical coordinates that are 2.5x smaller than the
physical pixels.  UIA's ``BoundingRectangle`` respects this — a DPI-unaware
process gets logical coordinates, while a per-monitor-aware process gets physical
ones.

``PIL.ImageGrab.grab`` sets **thread-level** per-monitor DPI awareness during the
capture (so it always captures at physical resolution), but the ``bbox``
coordinates we pass in are governed by the *calling thread's* DPI context at the
time we read them from UIA.  If the process is DPI-unaware, the bbox is logical
but the capture is physical — they don't match and the screenshot is misaligned.

The fix is :func:`per_monitor_dpi_aware`, a context manager that sets the
*current thread's* DPI awareness to per-monitor (V2) for its duration, then
restores the previous context.  This is thread-scoped (not process-wide) and has
no side effects on other threads or the host process's manifest.  It requires
``SetThreadDpiAwarenessContext`` (Windows 10 1607+); on older systems it is a
no-op (coordinates and capture are both at the same scale there anyway).
"""

import ctypes
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator

_user32 = ctypes.WinDLL("user32", use_last_error=True)

# DPI awareness context handles (opaque pointer-sized values).
# See https://learn.microsoft.com/windows/win32/hidpi/dpi-awareness-context
_PER_MONITOR_AWARE_V2 = -4

# SetThreadDpiAwarenessContext was added in Windows 10 1607.
# It returns the previous context (a HANDLE / pointer-sized value).
_SetThreadDpiAwarenessContext = getattr(_user32, "SetThreadDpiAwarenessContext", None)
if _SetThreadDpiAwarenessContext is not None:
    _SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    _SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]


@contextmanager
def per_monitor_dpi_aware() -> Generator[None]:
    """Set the current thread to per-monitor (V2) DPI awareness for its duration.

    On exit, the previous DPI awareness context is restored.  If
    ``SetThreadDpiAwarenessContext`` is unavailable (pre-Win10 1607), this is a
    no-op.
    """
    if _SetThreadDpiAwarenessContext is None:
        yield
        return
    old = _SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE_V2)
    try:
        yield
    finally:
        _SetThreadDpiAwarenessContext(old)
