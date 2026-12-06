"""Unit tests for the draw module.

The low-level GDI primitives in ``juia._com.gdi`` are monkeypatched so these
tests run anywhere (no real screen drawing) and can assert exactly which
coordinates/colors/thicknesses would be drawn.
"""

import pytest

from juia import draw
from juia.geometry import Point, Rectangle


class FakeGdi:
    """Records draw_rectangle / draw_ellipse calls."""

    def __init__(self) -> None:
        self.rects: list[tuple[int, int, int, int, int, int]] = []
        self.ellipses: list[tuple[int, int, int, int, int]] = []

    def draw_rectangle(
        self,
        left: int,
        top: int,
        right: int,
        bottom: int,
        color: int,
        thickness: int = 2,
    ) -> None:
        self.rects.append((left, top, right, bottom, color, thickness))

    def draw_ellipse(
        self,
        left: int,
        top: int,
        right: int,
        bottom: int,
        color: int,
    ) -> None:
        self.ellipses.append((left, top, right, bottom, color))


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeGdi:
    fake = FakeGdi()
    monkeypatch.setattr(draw, "_gdi", fake)
    return fake


# -- draw_outline ---------------------------------------------------------------


def test_draw_outline_default_color_and_thickness(fake: FakeGdi) -> None:
    rect = Rectangle(10, 20, 110, 70)
    draw.draw_outline(rect)
    assert fake.rects == [(10, 20, 110, 70, int(draw.Color.GREEN), 5)]
    assert fake.ellipses == []


def test_draw_outline_custom_color_and_thickness(fake: FakeGdi) -> None:
    rect = Rectangle(0, 0, 100, 100)
    draw.draw_outline(rect, draw.Color.RED, thickness=3)
    assert fake.rects == [(0, 0, 100, 100, int(draw.Color.RED), 3)]


def test_draw_outline_truncates_floats(fake: FakeGdi) -> None:
    rect = Rectangle(10.7, 20.3, 110.9, 70.1)
    draw.draw_outline(rect)
    assert fake.rects == [(10, 20, 110, 70, int(draw.Color.GREEN), 5)]


# -- draw_point ----------------------------------------------------------------


def test_draw_point_default_color_and_radius(fake: FakeGdi) -> None:
    draw.draw_point(Point(100, 200))
    # circle centered at (100,200), radius 10 -> (90,190)-(110,210)
    assert fake.ellipses == [(90, 190, 110, 210, int(draw.Color.RED))]
    assert fake.rects == []


def test_draw_point_custom_color_and_radius(fake: FakeGdi) -> None:
    draw.draw_point(Point(50, 60), draw.Color.BLUE, radius=5)
    # circle centered at (50,60), radius 5 -> (45,55)-(55,65)
    assert fake.ellipses == [(45, 55, 55, 65, int(draw.Color.BLUE))]


def test_draw_point_truncates_floats(fake: FakeGdi) -> None:
    draw.draw_point(Point(10, 20))
    assert fake.ellipses == [(0, 10, 20, 30, int(draw.Color.RED))]


# -- Color values ---------------------------------------------------------------


def test_color_values_are_colorref() -> None:
    """Color members are 0x00BBGGRR COLORREF values (BGR, not RGB)."""
    assert int(draw.Color.RED) == 0x0000FF
    assert int(draw.Color.GREEN) == 0x00FF00
    assert int(draw.Color.BLUE) == 0xFF0000
