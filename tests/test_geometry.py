"""Unit tests for geometry value types."""

import pytest

from juia.geometry import Point, Rectangle


@pytest.mark.parametrize("point", [Point(0, 0), Point(5, 5), Point(9, 9)])
def test_rectangle_contains_inside_points(point: Point) -> None:
    assert Rectangle(0, 0, 10, 10).contains(point)


@pytest.mark.parametrize("point", [Point(-1, 5), Point(10, 5), Point(5, 10), Point(5, -1)])
def test_rectangle_contains_excludes_outside_and_right_bottom_edges(point: Point) -> None:
    assert not Rectangle(0, 0, 10, 10).contains(point)


def test_rectangle_to_int_rect_truncates_coordinates() -> None:
    assert Rectangle(10.7, 20.3, 110.9, 80.1).to_int_rect() == Rectangle(10, 20, 110, 80)
