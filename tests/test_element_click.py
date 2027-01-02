"""Unit tests for Element-level physical clicking (clickable point + delegation).

Uses a fake Uia so no real COM or input is involved; asserts the clickable-point
resolution (UIA point, then bounding-rectangle centre) and that click methods
delegate to the mouse module with that point -- and never focus implicitly.
"""

import pytest

from juia import mouse
from juia.element import Element
from juia.exceptions import NoClickablePointError
from juia.geometry import Point
from juia.mouse import MouseButton


class FakeUia:
    """Minimal fake exposing what Element's click path needs."""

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


def test_clickable_point_prefers_uia_point() -> None:
    element = _element(clickable=(42, 99), rect=(0, 0, 10, 10))
    assert element.clickable_point() == Point(42, 99)


def test_clickable_point_falls_back_to_rect_center() -> None:
    element = _element(clickable=None, rect=(0, 0, 100, 40))
    assert element.clickable_point() == Point(50, 20)


def test_clickable_point_raises_when_no_point_and_empty_rect() -> None:
    element = _element(clickable=None, rect=(5, 5, 0, 0))
    with pytest.raises(NoClickablePointError, match="empty bounding rectangle"):
        element.clickable_point()


def test_clickable_point_hr_can_fall_back_to_rect_center() -> None:
    class NoPointUia(FakeUia):
        def get_clickable_point(self, _element: object) -> tuple[int, int] | None:
            raise NoClickablePointError("UIA has no clickable point")

    element = Element._from_native(NoPointUia(clickable=None, rect=(0, 0, 100, 40)), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    assert element.clickable_point() == Point(50, 20)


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


# -- offset= ---------------------------------------------------------------


def test_offset_is_relative_to_bounding_rect_top_left(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[MouseButton, Point]] = []
    monkeypatch.setattr(mouse, "click", lambda button, point: calls.append((button, point)))

    # rect: left=100, top=200, width=100, height=40 → spans (100,200)-(200,240)
    # offset (25, 10) → screen (125, 210).
    element = _element(clickable=(7, 8), rect=(100, 200, 100, 40))
    element.click(offset=Point(25, 10))

    assert calls == [(MouseButton.LEFT, Point(125, 210))]


def test_offset_accepts_plain_tuple(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Point] = []
    monkeypatch.setattr(mouse, "right_click", lambda point: calls.append(point))

    element = _element(clickable=(7, 8), rect=(100, 200, 100, 40))
    element.right_click(offset=(25, 10))

    assert calls == [Point(125, 210)]


def test_offset_bypasses_uia_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit offset must not consult GetClickablePoint at all."""
    calls: list[Point] = []
    monkeypatch.setattr(mouse, "click", lambda _button, point: calls.append(point))

    class RaisingFakeUia(FakeUia):
        def get_clickable_point(self, _element: object) -> tuple[int, int] | None:
            raise AssertionError("offset must bypass GetClickablePoint")

    element = Element._from_native(
        RaisingFakeUia(clickable=None, rect=(100, 200, 100, 40)),  # ty: ignore[invalid-argument-type] - partial Uia test double
        {"fake": True},
    )
    element.click(offset=Point(50, 20))

    assert calls == [Point(150, 220)]


def test_offset_works_on_double_click_and_right_click(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    double: list[tuple[MouseButton, Point]] = []
    right: list[Point] = []
    monkeypatch.setattr(mouse, "double_click", lambda button, point: double.append((button, point)))
    monkeypatch.setattr(mouse, "right_click", lambda point: right.append(point))

    element = _element(clickable=(1, 2), rect=(100, 200, 100, 40))
    element.double_click(offset=Point(25, 10))
    element.right_click(offset=Point(25, 10))

    assert double == [(MouseButton.LEFT, Point(125, 210))]
    assert right == [Point(125, 210)]


def test_offset_none_uses_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Point] = []
    monkeypatch.setattr(mouse, "click", lambda _button, point: calls.append(point))

    element = _element(clickable=(42, 99), rect=(0, 0, 10, 10))
    element.click(offset=None)

    assert calls == [Point(42, 99)]


def test_offset_outside_rect_raises_value_error() -> None:
    element = _element(clickable=None, rect=(100, 200, 100, 40))
    # width=100, height=40
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.click(offset=Point(101, 10))  # x too large
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.click(offset=Point(10, 41))  # y too large
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.click(offset=Point(-1, 10))  # x negative
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.click(offset=Point(10, -1))  # y negative


def test_offset_on_boundary_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """An offset exactly at width/height (and 0,0) is inside the bounds."""
    calls: list[Point] = []
    monkeypatch.setattr(mouse, "click", lambda _button, point: calls.append(point))

    element = _element(clickable=None, rect=(100, 200, 100, 40))
    element.click(offset=Point(0, 0))
    element.click(offset=Point(100, 40))

    assert calls == [Point(100, 200), Point(200, 240)]
