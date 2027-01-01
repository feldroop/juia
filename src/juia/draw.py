"""Screen drawing for debugging.

Draws colored highlights directly on the screen in physical screen pixels. The
drawing is ephemeral: it persists only until the screen region is repainted. Use
`juia.element.Element.draw_bounding_rectangle` and
`juia.element.Element.draw_click_point` to highlight a UIA element.

See `docs/decisions/screen-drawing.md` and `docs/decisions/dpi-awareness.md`
for implementation notes.
"""

from enum import IntEnum
from typing import TYPE_CHECKING

from juia._com import gdi as _gdi

if TYPE_CHECKING:
    from juia.geometry import Point, Rectangle


class Color(IntEnum):
    """Named colors for screen drawing.

    Members can be passed as the `color` argument to `draw_outline` and
    `draw_point`.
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
    """Draw a colored hollow outline around `rect` on the screen.

    A debugging aid. Coordinates are physical screen pixels. The drawing is
    ephemeral: it persists until the screen region is repainted, which can
    happen at any time. Call `time.sleep()` afterwards if you want to pause, but
    be aware the outline may vanish earlier.

    - `rect`: The rectangle to outline.
    - `color`: The outline color (defaults to green).
    - `thickness`: The outline width in pixels (default 5).

    - Raises `OSError`: If drawing fails.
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
    """Draw a filled circle centered on `point` on the screen.

    A debugging aid for visualizing click positions. `point` is in physical
    screen pixels. The drawing is ephemeral: it persists until the screen
    region is repainted, which can happen at any time.

    - `point`: The point to mark.
    - `color`: The fill color (defaults to red).
    - `radius`: The circle radius in pixels (default 10).

    - Raises `OSError`: If drawing fails.
    """
    cx, cy = int(point.x), int(point.y)
    _gdi.draw_ellipse(
        cx - radius,
        cy - radius,
        cx + radius,
        cy + radius,
        int(color),
    )
