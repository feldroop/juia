"""Unit tests for Element-level hover / scroll / drag_to (point + delegation).

Uses a fake Uia so no real COM or input is involved; asserts the point
resolution (clickable point / offset) and that the new mouse actions delegate
to the mouse module with the resolved points.
"""

import pytest

from juia import mouse
from juia.element import Element
from juia.geometry import Point
from juia.mouse import MouseButton, WheelDirection


class FakeUia:
    """Minimal fake exposing what Element's mouse-action path needs."""

    def __init__(
        self, *, clickable: tuple[int, int] | None, rect: tuple[float, float, float, float]
    ) -> None:
        self._clickable = clickable
        self._rect = rect

    def get_clickable_point(self, _element: object) -> tuple[int, int] | None:
        return self._clickable

    def get_property(self, _element: object, _property_id: object) -> object:
        # Element.bounding_rectangle reads PropertyId.BOUNDING_RECTANGLE.
        return self._rect

    def get_property_or_none(self, element: object, property_id: object) -> object:
        return self.get_property(element, property_id)


def _element(
    *, clickable: tuple[int, int] | None, rect: tuple[float, float, float, float]
) -> Element:
    return Element._from_native(FakeUia(clickable=clickable, rect=rect), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double


# -- hover --------------------------------------------------------------------


def test_hover_delegates_to_mouse_with_clickable_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hovers: list[Point] = []
    monkeypatch.setattr(mouse, "hover", lambda point: hovers.append(point))

    element = _element(clickable=(7, 8), rect=(0, 0, 10, 10))
    element.hover()

    assert hovers == [Point(7, 8)]


def test_hover_offset_is_relative_to_bounding_rect_top_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hovers: list[Point] = []
    monkeypatch.setattr(mouse, "hover", lambda point: hovers.append(point))

    # rect spans (100,200)-(200,240); offset (25,10) -> screen (125, 210).
    element = _element(clickable=(7, 8), rect=(100, 200, 100, 40))
    element.hover(offset=(25, 10))

    assert hovers == [Point(125, 210)]


def test_hover_offset_outside_rect_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    hovers: list[Point] = []
    monkeypatch.setattr(mouse, "hover", lambda point: hovers.append(point))

    element = _element(clickable=None, rect=(100, 200, 100, 40))
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.hover(offset=Point(101, 10))

    assert hovers == []  # failed before touching the mouse


# -- scroll -------------------------------------------------------------------


def test_scroll_delegates_with_direction_lines_and_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[WheelDirection, float, Point]] = []
    monkeypatch.setattr(
        mouse, "scroll", lambda direction, lines, *, point: calls.append((direction, lines, point))
    )

    element = _element(clickable=(42, 99), rect=(0, 0, 10, 10))
    element.scroll(WheelDirection.DOWN, 3.5)

    assert calls == [(WheelDirection.DOWN, 3.5, Point(42, 99))]


def test_scroll_defaults_to_one_line(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[WheelDirection, float, Point]] = []
    monkeypatch.setattr(
        mouse, "scroll", lambda direction, lines, *, point: calls.append((direction, lines, point))
    )

    element = _element(clickable=(1, 2), rect=(0, 0, 10, 10))
    element.scroll(WheelDirection.UP)

    assert calls == [(WheelDirection.UP, 1.0, Point(1, 2))]


def test_scroll_offset_selects_the_wheeled_spot(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[WheelDirection, float, Point]] = []
    monkeypatch.setattr(
        mouse, "scroll", lambda direction, lines, *, point: calls.append((direction, lines, point))
    )

    element = _element(clickable=(7, 8), rect=(100, 200, 100, 40))
    element.scroll(WheelDirection.LEFT, 2, offset=(50, 20))

    assert calls == [(WheelDirection.LEFT, 2, Point(150, 220))]


# -- drag_to -------------------------------------------------------------------


def test_drag_to_element_target_uses_its_clickable_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drags: list[tuple[Point, Point, MouseButton]] = []
    monkeypatch.setattr(
        mouse, "drag", lambda start, end, button: drags.append((start, end, button))
    )

    source = _element(clickable=(10, 20), rect=(0, 0, 10, 10))
    target = _element(clickable=(300, 400), rect=(0, 0, 10, 10))
    source.drag_to(target)

    assert drags == [(Point(10, 20), Point(300, 400), MouseButton.LEFT)]


def test_drag_to_point_target_uses_absolute_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drags: list[tuple[Point, Point, MouseButton]] = []
    monkeypatch.setattr(
        mouse, "drag", lambda start, end, button: drags.append((start, end, button))
    )

    element = _element(clickable=(10, 20), rect=(0, 0, 10, 10))
    element.drag_to(Point(500, 600))

    assert drags == [(Point(10, 20), Point(500, 600), MouseButton.LEFT)]


def test_drag_to_accepts_tuple_target_and_forwards_button_and_offset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drags: list[tuple[Point, Point, MouseButton]] = []
    monkeypatch.setattr(
        mouse, "drag", lambda start, end, button: drags.append((start, end, button))
    )

    # Source rect spans (100,200)-(200,240); offset (25,10) -> screen (125,210).
    element = _element(clickable=(7, 8), rect=(100, 200, 100, 40))
    element.drag_to((500, 600), offset=(25, 10), button=MouseButton.RIGHT)

    assert drags == [(Point(125, 210), Point(500, 600), MouseButton.RIGHT)]


def test_drag_to_offset_outside_rect_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    drags: list[tuple[Point, Point, MouseButton]] = []
    monkeypatch.setattr(
        mouse, "drag", lambda start, end, button: drags.append((start, end, button))
    )

    element = _element(clickable=None, rect=(100, 200, 100, 40))
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.drag_to(Point(0, 0), offset=Point(500, 0))

    assert drags == []
