"""Screen drawing for debugging (outline highlights).

A thin GDI-based drawing API modelled on pywinauto's ``draw_outline``, but with
typed parameters and proper GDI resource cleanup. It operates purely on screen
pixels; see :meth:`~juia.element.Element.draw_outline` for highlighting a UIA
element (which reads its bounding rectangle and calls in here).

Design notes:

* Uses ``GetDC(NULL)`` (a shared screen DC) rather than pywinauto's
  ``CreateDC("DISPLAY")`` -- lighter weight, same multi-monitor coverage.
* GDI resource cleanup is in a ``finally`` block (pen deleted, DC released) so
  nothing leaks even if the draw call fails. pywinauto's implementation leaks on
  exceptions.
* The ``NULL_BRUSH`` stock object is used so the rectangle is hollow (no fill) --
  this is a *highlight*, not an occlusion.
* The drawing is **ephemeral**: it persists until the screen region is repainted.
  This is an inherent limitation of drawing directly on the screen DC with GDI --
  there is no way to guarantee a minimum visible duration. The caller can
  ``time.sleep()`` to keep the thread idle, but a repaint at any time erases the
  outline. (An overlay window could guarantee persistence, but it would enter the
  UIA tree and interfere with subsequent automation -- unacceptable for a
  debugging tool.) This matches pywinauto's behaviour.
* Coordinates are physical screen pixels: juia makes the process per-monitor DPI
  aware at import, so ``GetDC(NULL)`` and UIA's bounding rectangles share the
  same physical coordinate space (no per-call awareness switch is needed).
"""

from enum import IntEnum
from typing import TYPE_CHECKING

from juia._com import gdi as _gdi

if TYPE_CHECKING:
    from juia.geometry import Point, Rectangle


class Color(IntEnum):
    """A small set of named highlight colors (Win32 ``COLORREF``, ``0x00BBGGRR``).

    Members map directly to the integer values GDI expects, so they can be
    passed straight to :func:`draw_outline` without conversion.
    """

    RED = 0x0000FF
    GREEN = 0x00FF00
    BLUE = 0xFF0000
    YELLOW = 0x00FFFF
    CYAN = 0xFFFF00
    MAGENTA = 0xFF00FF


def draw_outline(
    rect: Rectangle,
    color: Color = Color.GREEN,
    *,
    thickness: int = 5,
) -> None:
    """Draw a colored outline around ``rect`` on the screen.

    A debugging aid: draws a hollow rectangle directly on the screen via GDI.
    The drawing is **ephemeral** -- it persists until the screen region is
    repainted, which can happen at any time. Call ``time.sleep()`` afterwards if
    you want to pause, but be aware the outline may vanish earlier.

    :param rect: The screen-coordinate rectangle to outline.
    :param color: The outline color (defaults to green).
    :param thickness: The outline width in pixels (default 5).
    """
    _gdi.draw_rectangle(
        int(rect.left),
        int(rect.top),
        int(rect.right),
        int(rect.bottom),
        int(color),
        thickness=thickness,
    )


def draw_point(
    point: Point,
    color: Color = Color.RED,
    *,
    radius: int = 10,
) -> None:
    """Draw a filled circle centered on ``point`` on the screen.

    A debugging aid for visualizing click positions. Draws a filled circle
    (via GDI ``Ellipse`` with a solid brush) directly on the screen. Like
    :func:`draw_outline`, the drawing is **ephemeral** -- it persists until the
    screen region is repainted.

    :param point: The screen-coordinate point to mark.
    :param color: The fill color (defaults to red).
    :param radius: The circle radius in pixels (default 10).
    """
    cx, cy = int(point.x), int(point.y)
    _gdi.draw_ellipse(
        cx - radius,
        cy - radius,
        cx + radius,
        cy + radius,
        int(color),
    )
