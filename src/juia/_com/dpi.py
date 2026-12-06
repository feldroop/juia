"""Process-wide DPI awareness.

Windows virtualizes screen coordinates for DPI-unaware processes: such a process
sees every display as if it were at 96 DPI, so UI Automation, ``GetCursorPos`` /
``SetCursorPos`` and GDI all return or interpret *logical* coordinates.  On a
multi-monitor setup with different scale factors those virtualized coordinates
do not line up with the physical pixels the user sees, and mixing physical UIA
points with virtualized input coordinates makes clicks land in the wrong place.

The CPython ``python.exe`` manifest declares no DPI awareness, so a juia script
starts DPI-unaware.  juia therefore switches the **process** to Per-Monitor V2
awareness when it is imported (the same approach as pywinauto).  From then on all
juia geometry -- UIA bounding rectangles and clickable points, screenshot
regions, GDI drawing and synthesized mouse positions -- is in physical pixels.

This is a process-wide, one-shot setting: Windows requires it to be applied
before the process creates its first window.  Importing juia is the earliest
point we control, but if the host process already created a window (or already
chose a different mode), the switch cannot be applied.  In that case a warning
is logged, because coordinates may be virtualized on scaled displays.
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
# truncate on 64-bit (same lesson as the GDI handles in ``_com/gdi.py``).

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
    """Return the process DPI awareness (0/1/2), or ``None`` if it cannot be read.

    Prefers ``shcore.GetProcessDpiAwareness`` (process-wide); falls back to
    ``GetAwarenessFromDpiAwarenessContext`` on the calling thread's context.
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

    ``SetProcessDpiAwarenessContext`` (Windows 10 1703+) is preferred;
    ``SetProcessDpiAwareness`` (Windows 8.1+) is the fallback; the legacy
    ``SetProcessDPIAware`` (Vista+) only gives system awareness, which is not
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

    Called automatically when :mod:`juia` is imported.  Must run before the
    process creates its first window; if that is not possible (the host already
    chose an awareness mode or created a window first), a ``WARNING`` is logged
    and the process keeps its current mode.  Never raises.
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
