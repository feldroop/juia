"""Small value types."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Point:
    """A point in screen coordinates (pixels)."""

    x: int
    y: int


@dataclass(frozen=True, slots=True)
class Rectangle:
    """A bounding rectangle in screen coordinates."""

    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def center(self) -> Point:
        """The integer-pixel center of the rectangle."""
        return Point(
            int(self.left + self.width / 2),
            int(self.top + self.height / 2),
        )

    def to_int_box(self) -> tuple[int, int, int, int]:
        """Return ``(left, top, right, bottom)`` as ints, for ``ImageGrab.grab``."""
        return (int(self.left), int(self.top), int(self.right), int(self.bottom))

    def to_int_rect(self) -> Rectangle:
        """Return a copy with coordinates truncated to ints."""
        return Rectangle(*self.to_int_box())

    def contains(self, point: Point) -> bool:
        """Whether ``point`` lies inside the rectangle.

        The right and bottom edges are exclusive, matching pixel coordinates.
        """
        return self.left <= point.x < self.right and self.top <= point.y < self.bottom
