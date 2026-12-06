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
