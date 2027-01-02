"""Unit tests for Element.draw_outline().

Uses a fake Uia so no real COM or GDI is involved; mocks the draw module to
assert the bounding rectangle is passed through with the right parameters.
"""

import pytest

from juia import draw
from juia.element import Element
from juia.geometry import Rectangle


class FakeUia:
    """Minimal fake exposing what Element.draw_outline needs."""

    def __init__(self, rect: tuple[float, float, float, float]) -> None:
        self._rect = rect

    def get_property(self, _element: object, _property_id: object) -> object:
        return self._rect

    def get_property_or_none(self, element: object, property_id: object) -> object:
        return self.get_property(element, property_id)


def _element(rect: tuple[float, float, float, float]) -> Element:
    return Element._from_native(FakeUia(rect), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double


def test_draw_outline_passes_bounding_rect(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Rectangle, draw.Color, int]] = []
    monkeypatch.setattr(
        draw,
        "draw_outline",
        lambda rect, color, *, thickness: calls.append((rect, color, thickness)),
    )
    element = _element(rect=(10, 20, 100, 50))
    element.draw_bounding_rectangle()

    assert len(calls) == 1
    rect, color, thickness = calls[0]
    assert rect == Rectangle(10, 20, 110, 70)
    assert color is draw.Color.GREEN
    assert thickness == 5


def test_draw_outline_forwards_all_args(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Rectangle, draw.Color, int]] = []
    monkeypatch.setattr(
        draw,
        "draw_outline",
        lambda rect, color, *, thickness: calls.append((rect, color, thickness)),
    )
    element = _element(rect=(0, 0, 100, 50))
    element.draw_bounding_rectangle(draw.Color.RED, thickness=3)

    assert len(calls) == 1
    rect, color, thickness = calls[0]
    assert rect == Rectangle(0, 0, 100, 50)
    assert color is draw.Color.RED
    assert thickness == 3


def test_draw_outline_raises_on_empty_rect(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty bounding rectangle raises ValueError before any drawing."""
    calls: list[object] = []
    monkeypatch.setattr(draw, "draw_outline", lambda *_a, **_kw: calls.append(1))

    # width=0, height=0
    element = _element(rect=(5, 5, 0, 0))
    with pytest.raises(ValueError, match="empty bounding rectangle"):
        element.draw_bounding_rectangle()

    assert calls == []
