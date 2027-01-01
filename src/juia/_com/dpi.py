"""Process-wide DPI awareness.

Switches the process to Per-Monitor V2 awareness at import. The setting is
process-wide and one-shot, so it must be applied before any window is created.
The call never raises. It logs a warning unless the process is per-monitor
aware afterwards: a host-chosen non-per-monitor mode is kept, and the legacy
fallback yields only system awareness and still warns.

See `docs/decisions/dpi-awareness.md` for implementation notes.
"""

import ctypes
import logging
from ctypes import wintypes

_log = logging.getLogger(__name__)

_user32 = ctypes.WinDLL("user32", use_last_error=True)

# DPI_AWARENESS_CONTEXT pseudo-handle for Per-Monitor V2 (Windows 10 1703+).
# See https://learn.microsoft.com/windows/win32/hidpi/dpi-awareness-context
_PER_MONITOR_AWARE_V2 = -4

# PROCESS_DPI_AWARENESS values (shcore) and the values returned by
# GetAwarenessFromDpiAwarenessContext.  Per-Monitor V1 and V2 both map to 2.
DPI_AWARENESS_UNAWARE = 0
DPI_AWARENESS_SYSTEM_AWARE = 1
DPI_AWARENESS_PER_MONITOR_AWARE = 2

_AWARENESS_NAMES = {
    DPI_AWARENESS_UNAWARE: "DPI-unaware",
    DPI_AWARENESS_SYSTEM_AWARE: "system-DPI-aware",
    DPI_AWARENESS_PER_MONITOR_AWARE: "per-monitor-DPI-aware",
}

# -- Function signatures -----------------------------------------------------
# DPI contexts and handles are pointer-sized; the default c_int restype would
# truncate on 64-bit (same lesson as the GDI handles in `_com/gdi.py`).

_SetProcessDpiAwarenessContext = getattr(_user32, "SetProcessDpiAwarenessContext", None)
if _SetProcessDpiAwarenessContext is not None:
    _SetProcessDpiAwarenessContext.restype = wintypes.BOOL
    _SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]

_SetProcessDPIAware = getattr(_user32, "SetProcessDPIAware", None)
if _SetProcessDPIAware is not None:
    _SetProcessDPIAware.restype = wintypes.BOOL
    _SetProcessDPIAware.argtypes = []

_GetThreadDpiAwarenessContext = getattr(_user32, "GetThreadDpiAwarenessContext", None)
if _GetThreadDpiAwarenessContext is not None:
    _GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    _GetThreadDpiAwarenessContext.argtypes = []

_GetAwarenessFromDpiAwarenessContext = getattr(_user32, "GetAwarenessFromDpiAwarenessContext", None)
if _GetAwarenessFromDpiAwarenessContext is not None:
    _GetAwarenessFromDpiAwarenessContext.restype = ctypes.c_int
    _GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]

try:
    _shcore = ctypes.WinDLL("shcore", use_last_error=True)
except OSError:  # pragma: no cover - shcore exists on Windows 8.1+
    _shcore = None

_SetProcessDpiAwareness = getattr(_shcore, "SetProcessDpiAwareness", None)
if _SetProcessDpiAwareness is not None:
    _SetProcessDpiAwareness.restype = wintypes.HRESULT
    _SetProcessDpiAwareness.argtypes = [ctypes.c_int]

_GetProcessDpiAwareness = getattr(_shcore, "GetProcessDpiAwareness", None)
if _GetProcessDpiAwareness is not None:
    _GetProcessDpiAwareness.restype = wintypes.HRESULT
    _GetProcessDpiAwareness.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]

# The switch is applied at most once per process (import-time, or via an
# explicit call from a host that imports juia lazily).
_enabled = False


def _current_awareness() -> int | None:
    """Return the process DPI awareness (0/1/2), or `None` if it cannot be read.

    Prefers `shcore.GetProcessDpiAwareness` (process-wide); falls back to
    `GetAwarenessFromDpiAwarenessContext` on the calling thread's context.
    """
    if _GetProcessDpiAwareness is not None:
        awareness = ctypes.c_int()
        if _GetProcessDpiAwareness(None, ctypes.byref(awareness)) == 0:
            return int(awareness.value)
    if (
        _GetAwarenessFromDpiAwarenessContext is not None
        and _GetThreadDpiAwarenessContext is not None
    ):
        context = _GetThreadDpiAwarenessContext()
        return int(_GetAwarenessFromDpiAwarenessContext(context))
    return None


def _try_set_process_awareness() -> bool:
    """Try the modern-to-legacy DPI APIs in order; return whether one succeeded.

    `SetProcessDpiAwarenessContext` (Windows 10 1703+) is preferred;
    `SetProcessDpiAwareness` (Windows 8.1+) is the fallback; the legacy
    `SetProcessDPIAware` (Vista+) only gives system awareness, which is not
    enough for mixed-DPI setups, so the warning below still applies.
    """
    if _SetProcessDpiAwarenessContext is not None and _SetProcessDpiAwarenessContext(
        ctypes.c_void_p(_PER_MONITOR_AWARE_V2)
    ):
        return True
    if (
        _SetProcessDpiAwareness is not None
        and _SetProcessDpiAwareness(DPI_AWARENESS_PER_MONITOR_AWARE) == 0
    ):
        return True
    return _SetProcessDPIAware is not None and bool(_SetProcessDPIAware())


def enable_process_dpi_awareness() -> None:
    """Switch the process to Per-Monitor V2 DPI awareness (idempotent).

    Called automatically when `juia` is imported. Must run before the process
    creates its first window. Never raises. On the first call, a `WARNING` is
    logged when the process is not per-monitor aware afterwards (the host
    already chose a mode, a window existed first, or only the legacy
    system-aware fallback succeeded). Subsequent calls return immediately.
    """
    global _enabled
    if _enabled:
        return
    _enabled = True

    if not _try_set_process_awareness():
        _log.debug("no process DPI awareness API call succeeded; checking actual state")

    awareness = _current_awareness()
    if awareness == DPI_AWARENESS_PER_MONITOR_AWARE:
        _log.debug("process DPI awareness is per-monitor")
        return

    state = _AWARENESS_NAMES.get(awareness, "of unknown DPI awareness")
    _log.warning(
        "Could not enable per-monitor DPI awareness (process is %s). On monitors "
        "with different scaling, UIA coordinates, screenshots and mouse/GDI input "
        "may not agree. DPI awareness must be set before any window is created: "
        "import juia before creating windows, or declare Per-Monitor V2 in the host "
        "manifest.",
        state,
    )
