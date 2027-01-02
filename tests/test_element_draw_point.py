"""Unit tests for Element.draw_point().

Uses a fake Uia so no real COM or GDI is involved; mocks the draw module to
assert the resolved point is passed through with the right parameters.
"""

import pytest

from juia import draw
from juia.element import Element
from juia.geometry import Point


class FakeUia:
    """Minimal fake exposing what Element.draw_point needs."""

    def __init__(
        self,
        *,
        clickable: tuple[int, int] | None,
        rect: tuple[float, float, float, float],
    ) -> None:
        self._clickable = clickable
        self._rect = rect

    def get_clickable_point(self, _element: object) -> tuple[int, int] | None:
        return self._clickable

    def get_property(self, _element: object, _property_id: object) -> object:
        return self._rect

    def get_property_or_none(self, element: object, property_id: object) -> object:
        return self.get_property(element, property_id)


def _element(
    *,
    clickable: tuple[int, int] | None = (42, 99),
    rect: tuple[float, float, float, float] = (0, 0, 100, 50),
) -> Element:
    return Element._from_native(FakeUia(clickable=clickable, rect=rect), {"fake": True})  # ty: ignore[invalid-argument-type] - fake native element


def test_draw_point_uses_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Point, draw.Color, int]] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, color, *, radius: calls.append((point, color, radius)),
    )
    element = _element(clickable=(42, 99))
    element.draw_click_point()

    assert len(calls) == 1
    point, color, radius = calls[0]
    assert point == Point(42, 99)
    assert color is draw.Color.RED
    assert radius == 10


def test_draw_point_forwards_all_args(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Point, draw.Color, int]] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, color, *, radius: calls.append((point, color, radius)),
    )
    element = _element(clickable=(7, 8))
    element.draw_click_point(draw.Color.BLUE, radius=5)

    assert len(calls) == 1
    point, color, radius = calls[0]
    assert point == Point(7, 8)
    assert color is draw.Color.BLUE
    assert radius == 5


def test_draw_point_offset_relative_to_rect(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Point] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, _color, *, radius: calls.append(point),  # noqa: ARG005 - unused radius arg
    )
    # rect: left=100, top=200, width=100, height=50
    # offset (25, 10) -> screen (125, 210)
    element = _element(clickable=(7, 8), rect=(100, 200, 100, 50))
    element.draw_click_point(offset=Point(25, 10))

    assert calls == [Point(125, 210)]


def test_draw_point_offset_accepts_tuple(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Point] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, _color, *, radius: calls.append(point),  # noqa: ARG005 - unused radius arg
    )
    element = _element(clickable=(7, 8), rect=(100, 200, 100, 50))
    element.draw_click_point(offset=(25, 10))

    assert calls == [Point(125, 210)]


def test_draw_point_offset_bypasses_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit offset must not consult GetClickablePoint at all."""
    calls: list[Point] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, _color, *, radius: calls.append(point),  # noqa: ARG005 - unused radius arg
    )

    class RaisingFakeUia(FakeUia):
        def get_clickable_point(self, _element: object) -> tuple[int, int] | None:
            raise AssertionError("offset must bypass GetClickablePoint")

    element = Element._from_native(
        RaisingFakeUia(clickable=None, rect=(100, 200, 100, 50)),  # ty: ignore[invalid-argument-type] - fake native element
        {"fake": True},
    )
    element.draw_click_point(offset=Point(50, 25))

    assert calls == [Point(150, 225)]


def test_draw_point_offset_outside_rect_raises() -> None:
    element = _element(rect=(100, 200, 100, 50))
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.draw_click_point(offset=Point(101, 10))
    with pytest.raises(ValueError, match="outside the element's bounding rectangle"):
        element.draw_click_point(offset=Point(10, 51))


def test_draw_point_offset_none_uses_clickable_point(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Point] = []
    monkeypatch.setattr(
        draw,
        "draw_point",
        lambda point, _color, *, radius: calls.append(point),  # noqa: ARG005 - unused radius arg
    )
    element = _element(clickable=(42, 99))
    element.draw_click_point(offset=None)

    assert calls == [Point(42, 99)]
