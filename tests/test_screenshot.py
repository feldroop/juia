"""Unit tests for Element.screenshot().

Uses a fake Uia so no real COM is involved; mocks ImageGrab.grab to assert
the correct bbox / flags are passed through.
"""

import warnings
from unittest.mock import patch

import pytest

from juia.element import Element
from juia.geometry import Point


@pytest.fixture(autouse=True)
def _cursor_outside_screenshot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: Point(-10, -10))


class FakeUia:
    """Minimal fake exposing what Element.screenshot needs."""

    def __init__(self, rect: tuple[float, float, float, float]) -> None:
        self._rect = rect

    def get_property(self, _element: object, _property_id: object) -> object:
        return self._rect

    def get_property_or_none(self, element: object, property_id: object) -> object:
        return self.get_property(element, property_id)


def _element(rect: tuple[float, float, float, float]) -> Element:
    return Element(FakeUia(rect), {"fake": True})  # ty: ignore[invalid-argument-type]


def test_screenshot_passes_bounding_rect_as_int_bbox() -> None:
    """The bbox passed to ImageGrab.grab matches the element's bounding rectangle."""
    # UIA returns (left, top, width, height); screenshot computes (left, top, right, bottom).
    # Here: left=10.7, top=20.3, width=100.2, height=59.8 → right=110.9, bottom=80.1
    element = _element(rect=(10.7, 20.3, 100.2, 59.8))

    with patch("juia.element.ImageGrab") as mock_grab:
        element.take_screenshot()

    mock_grab.grab.assert_called_once_with(
        bbox=(10, 20, 110, 80),
        include_layered_windows=True,
        all_screens=True,
    )


def test_screenshot_returns_image_from_grab() -> None:
    """screenshot() returns the image object returned by ImageGrab.grab."""
    element = _element(rect=(0, 0, 100, 100))
    sentinel = object()

    with patch("juia.element.ImageGrab") as mock_grab:
        mock_grab.grab.return_value = sentinel
        result = element.take_screenshot()

    assert result is sentinel


def test_screenshot_include_layered_windows_false() -> None:
    """Passing include_layered_windows=False is forwarded to ImageGrab.grab."""
    element = _element(rect=(0, 0, 50, 50))

    with patch("juia.element.ImageGrab") as mock_grab:
        element.take_screenshot(include_layered_windows=False)

    mock_grab.grab.assert_called_once_with(
        bbox=(0, 0, 50, 50),
        include_layered_windows=False,
        all_screens=True,
    )


def test_screenshot_all_screens_always_true() -> None:
    """all_screens=True is always passed for correct multi-monitor support."""
    element = _element(rect=(0, 0, 10, 10))

    with patch("juia.element.ImageGrab") as mock_grab:
        element.take_screenshot()

    _, kwargs = mock_grab.grab.call_args
    assert kwargs["all_screens"] is True


def test_screenshot_raises_on_empty_rectangle() -> None:
    """An empty bounding rectangle (zero width) raises ValueError."""
    element = _element(rect=(50, 50, 0, 100))  # width = 0

    with pytest.raises(ValueError, match="empty bounding rectangle"):
        element.take_screenshot()


def test_screenshot_raises_on_negative_width() -> None:
    """A rectangle with negative width raises ValueError."""
    element = _element(rect=(100, 50, -50, 100))  # width = -50

    with pytest.raises(ValueError, match="empty bounding rectangle"):
        element.take_screenshot()


def test_screenshot_raises_on_empty_height() -> None:
    """An empty bounding rectangle (zero height) raises ValueError."""
    element = _element(rect=(0, 50, 100, 0))  # height = 0

    with pytest.raises(ValueError, match="empty bounding rectangle"):
        element.take_screenshot()


def test_screenshot_handles_negative_coordinates() -> None:
    """Elements on monitors left/above primary (negative coords) are handled."""
    # left=-200, top=-100, width=150, height=100 → right=-50, bottom=0
    element = _element(rect=(-200, -100, 150, 100))

    with patch("juia.element.ImageGrab") as mock_grab:
        element.take_screenshot()

    _, kwargs = mock_grab.grab.call_args
    assert kwargs["bbox"] == (-200, -100, -50, 0)
    assert kwargs["all_screens"] is True


def test_screenshot_truncates_floats_to_ints() -> None:
    """Float coordinates from UIA are truncated to ints for the bbox."""
    # left=10.9, top=20.1, width=88.9, height=60.1 → right=99.8, bottom=80.2
    element = _element(rect=(10.9, 20.1, 88.9, 60.1))

    with patch("juia.element.ImageGrab") as mock_grab:
        element.take_screenshot()

    _, kwargs = mock_grab.grab.call_args
    assert kwargs["bbox"] == (10, 20, 99, 80)


@pytest.mark.parametrize("point", [Point(0, 0), Point(50, 50), Point(99, 99)])
def test_screenshot_warns_when_cursor_is_inside_capture_rect(
    monkeypatch: pytest.MonkeyPatch, point: Point
) -> None:
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: point)
    element = _element(rect=(0, 0, 100, 100))

    with (
        patch("juia.element.ImageGrab") as mock_grab,
        pytest.warns(UserWarning, match="Mouse cursor"),
    ):
        element.take_screenshot()

    mock_grab.grab.assert_called_once()


@pytest.mark.parametrize("point", [Point(-1, 50), Point(100, 50), Point(50, 100)])
def test_screenshot_does_not_warn_when_cursor_is_outside_capture_rect(
    monkeypatch: pytest.MonkeyPatch, point: Point
) -> None:
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: point)
    element = _element(rect=(0, 0, 100, 100))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with patch("juia.element.ImageGrab"):
            element.take_screenshot()

    assert caught == []


def test_cursor_warning_uses_truncated_capture_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: Point(110, 50))
    element = _element(rect=(10.7, 20.3, 100.2, 59.8))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with patch("juia.element.ImageGrab"):
            element.take_screenshot()

    assert caught == []
