"""Low-level GDI screen drawing (``ctypes``).

This is the single place that talks to ``gdi32``/``user32`` for drawing directly
on the screen. It is a debugging aid -- the drawing is ephemeral (it persists
until the affected screen region is repainted) and works for *any* UIA element
(only a bounding rectangle or point is needed; no window handle is required).

Everything above this layer works with the typed helpers here and never touches
``ctypes`` directly.
"""

import ctypes
from ctypes import wintypes
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

# Pen styles (a subset; the full LOGBRUSH-based brush API is not needed here).
# See https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-createpen
PS_SOLID = 0

# Stock objects: using a stock object avoids the need to create/delete it --
# ``GetStockObject`` returns a shared handle that must NOT be deleted.
# See https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-getstockobject
NULL_BRUSH = 5  # HOLLOW_BRUSH -- transparent fill (for outline rectangles).
NULL_PEN = 8  # transparent pen (for filled shapes with no border).

# -- Function signatures -----------------------------------------------------
# GDI handles (HGDIOBJ, HDC, HPEN) are pointer-sized; default restype (c_int)
# would truncate on 64-bit, so we set c_void_p explicitly (same lesson as the
# DPI context handle in ``_com/dpi.py``).

_gdi32.CreatePen.argtypes = (wintypes.INT, wintypes.INT, wintypes.COLORREF)
_gdi32.CreatePen.restype = wintypes.HPEN

_gdi32.CreateSolidBrush.argtypes = (wintypes.COLORREF,)
_gdi32.CreateSolidBrush.restype = wintypes.HBRUSH

_gdi32.GetStockObject.argtypes = (wintypes.INT,)
_gdi32.GetStockObject.restype = wintypes.HGDIOBJ

_gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
_gdi32.SelectObject.restype = wintypes.HGDIOBJ

_gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
_gdi32.DeleteObject.restype = wintypes.BOOL

_gdi32.Rectangle.argtypes = (
    wintypes.HDC,
    wintypes.INT,
    wintypes.INT,
    wintypes.INT,
    wintypes.INT,
)
_gdi32.Rectangle.restype = wintypes.BOOL

_gdi32.Ellipse.argtypes = (
    wintypes.HDC,
    wintypes.INT,
    wintypes.INT,
    wintypes.INT,
    wintypes.INT,
)
_gdi32.Ellipse.restype = wintypes.BOOL

_user32.GetDC.argtypes = (wintypes.HWND,)
_user32.GetDC.restype = wintypes.HDC

_user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
_user32.ReleaseDC.restype = wintypes.INT


def _with_dc(draw_fn: Callable[[int], None]) -> None:
    """Get a shared screen DC, call ``draw_fn(dc)``, and always release the DC.

    Raises ``ctypes.WinError`` if ``GetDC`` fails.
    """
    dc = _user32.GetDC(None)
    if not dc:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        draw_fn(dc)
    finally:
        _user32.ReleaseDC(None, dc)


def draw_rectangle(
    left: int,
    top: int,
    right: int,
    bottom: int,
    color: int,
    thickness: int = 2,
) -> None:
    """Draw a hollow outline rectangle directly on the screen.

    Uses a shared screen DC (``GetDC(NULL)``), selects a solid pen of the given
    ``color`` and ``thickness``, selects the stock ``NULL_BRUSH`` (hollow -- no
    interior fill), and draws with GDI ``Rectangle``.

    All GDI resources are cleaned up in a ``finally`` block (pen deleted; DC
    released), so nothing leaks even if the draw call fails.

    ``color`` is a Win32 ``COLORREF`` (``0x00BBGGRR``).
    """

    def _do(dc: int) -> None:
        pen = _gdi32.CreatePen(PS_SOLID, thickness, color)
        if not pen:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            _gdi32.SelectObject(dc, _gdi32.GetStockObject(NULL_BRUSH))
            _gdi32.SelectObject(dc, pen)
            if not _gdi32.Rectangle(dc, left, top, right, bottom):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _gdi32.DeleteObject(pen)

    _with_dc(_do)


def draw_ellipse(
    left: int,
    top: int,
    right: int,
    bottom: int,
    color: int,
) -> None:
    """Draw a filled ellipse directly on the screen.

    Uses a solid brush of the given ``color`` for the fill, and selects the stock
    ``NULL_PEN`` (no outline). When the bounding box is square this draws a
    filled circle -- the intended use for marking a click point.

    All GDI resources are cleaned up in a ``finally`` block (brush deleted; DC
    released), so nothing leaks even if the draw call fails.

    ``color`` is a Win32 ``COLORREF`` (``0x00BBGGRR``).
    """

    def _do(dc: int) -> None:
        brush = _gdi32.CreateSolidBrush(color)
        if not brush:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            _gdi32.SelectObject(dc, brush)
            _gdi32.SelectObject(dc, _gdi32.GetStockObject(NULL_PEN))
            if not _gdi32.Ellipse(dc, left, top, right, bottom):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _gdi32.DeleteObject(brush)

    _with_dc(_do)
