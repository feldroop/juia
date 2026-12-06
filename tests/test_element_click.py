"""Unit tests for Element-level physical clicking (clickable point + delegation).

Uses a fake Uia so no real COM or input is involved; asserts the clickable-point
resolution (UIA point, then bounding-rectangle centre) and that click methods
delegate to the mouse module with that point -- and never focus implicitly.
"""

import pytest

from simple_uia import mouse
from simple_uia.element import Element
from simple_uia.exceptions import NoClickablePointError
from simple_uia.geometry import Point
from simple_uia.mouse import MouseButton


class FakeUia:
    """Minimal fake exposing what Element's click path needs."""

    def __init__(
        self, *, clickable: tuple[int, int] | None, rect: tuple[float, float, float, float]
    ) -> None:
        self._clickable = clickable
        self._rect = rect

    def get_clickable_point(self, _native: object) -> tuple[int, int] | None:
        return self._clickable

    def get_property(self, _native: object, _property_id: object) -> object:
        # Element.bounding_rectangle reads PropertyId.BOUNDING_RECTANGLE.
        return self._rect


def _element(
    *, clickable: tuple[int, int] | None, rect: tuple[float, float, float, float]
) -> Element:
    return Element(FakeUia(clickable=clickable, rect=rect), {"fake": True})  # ty: ignore[invalid-argument-type]


def test_clickable_point_prefers_uia_point() -> None:
    element = _element(clickable=(42, 99), rect=(0, 0, 10, 10))
    assert element.clickable_point() == Point(42, 99)


def test_clickable_point_falls_back_to_rect_center() -> None:
    element = _element(clickable=None, rect=(0, 0, 100, 40))
    assert element.clickable_point() == Point(50, 20)


def test_clickable_point_raises_when_no_point_and_empty_rect() -> None:
    element = _element(clickable=None, rect=(5, 5, 5, 5))
    with pytest.raises(NoClickablePointError):
        element.clickable_point()


def test_click_delegates_to_mouse_with_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[MouseButton, Point]] = []
    monkeypatch.setattr(mouse, "click", lambda button, point: calls.append((button, point)))

    element = _element(clickable=(7, 8), rect=(0, 0, 10, 10))
    element.click()

    assert calls == [(MouseButton.LEFT, Point(7, 8))]


def test_right_click_and_double_click_delegate(monkeypatch: pytest.MonkeyPatch) -> None:
    right: list[Point] = []
    double: list[tuple[MouseButton, Point]] = []
    monkeypatch.setattr(mouse, "right_click", lambda point: right.append(point))
    monkeypatch.setattr(mouse, "double_click", lambda button, point: double.append((button, point)))

    element = _element(clickable=(1, 2), rect=(0, 0, 10, 10))
    element.right_click()
    element.double_click()

    assert right == [Point(1, 2)]
    assert double == [(MouseButton.LEFT, Point(1, 2))]
