"""Unit tests for the observation hooks (highlighting and pacing)."""

from unittest.mock import patch

import pytest

from juia import _observe, config, draw, keyboard, mouse
from juia.conditions import _Criteria
from juia.controls.window import Window
from juia.draw import Color
from juia.element import Element
from juia.enums import PatternId, PropertyId, TreeScope
from juia.geometry import Point, Rectangle
from juia.keyboard import Key
from juia.locator import Locator, _PinnedRoot
from juia.mouse import MouseButton
from juia.patterns.window import WindowPattern
from juia.timing import WaitConfig
from tests._fakes import FakeUia

_RECT = (10.0, 20.0, 30.0, 40.0)
_BOUNDS = Rectangle(10.0, 20.0, 40.0, 60.0)


class RecordingUia(FakeUia):
    """Fake Uia that records property, focus, and pattern calls into one trace."""

    def __init__(
        self,
        events: list[object],
        state: dict[PropertyId, object] | None = None,
    ) -> None:
        super().__init__()
        self.events = events
        self.state = state if state is not None else {}
        self.clickable: tuple[int, int] | None = (7, 8)
        self.native_pattern: object | None = None
        self.supported: list[PropertyId] = [PropertyId.NAME]

    def get_property_or_none(self, element: object, property_id: PropertyId | int) -> object | None:
        del element  # protocol parameter name
        self.events.append(("prop", property_id))
        return self.state.get(property_id)

    def get_property(self, element: object, property_id: PropertyId | int) -> object:
        return self.get_property_or_none(element, PropertyId(property_id))

    def get_supported_properties(self, element: object) -> list[PropertyId]:
        del element
        return self.supported

    def get_clickable_point(self, element: object) -> tuple[int, int] | None:
        del element
        return self.clickable

    def set_focus(self, element: object) -> None:
        del element
        self.events.append("focus")

    def get_pattern(self, element: object, pattern_id: object) -> object | None:
        del element
        return self.native_pattern if pattern_id is PatternId.VALUE else None

    def query_pattern_interface(self, pattern: object, interface_name: str) -> object:
        del interface_name
        return pattern


class FakeValueNative:
    """Duck-typed `IUIAutomationValuePattern` that records its COM calls."""

    def __init__(self, events: list[object]) -> None:
        self.events = events
        self._value = "old"

    @property
    def CurrentValue(self) -> str:  # noqa: N802 - mirrors the COM property name
        self.events.append(("native_read_value", self._value))
        return self._value

    CurrentIsReadOnly = False

    def SetValue(self, value: str) -> None:  # noqa: N802 - mirrors the COM method name
        self.events.append(("native_set_value", value))
        self._value = value


class FakeCloseNative:
    def __init__(self, events: list[object]) -> None:
        self.events = events

    def Close(self) -> None:  # noqa: N802 - mirrors the COM method name
        self.events.append("close")


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Record outlines, dots, and observation sleeps into one shared trace."""
    trace: list[object] = []

    def record_outline(rect: Rectangle, color: Color, *, thickness: int) -> None:
        trace.append(("outline", rect, color, thickness))

    def record_dot(point: Point, color: Color, *, radius: int) -> None:
        trace.append(("dot", point, color, radius))

    def record_sleep(seconds: float) -> None:
        trace.append(("sleep", seconds))

    monkeypatch.setattr(draw, "draw_outline", record_outline)
    monkeypatch.setattr(draw, "draw_point", record_dot)
    monkeypatch.setattr(_observe.time, "sleep", record_sleep)
    return trace


def _element_with_state(
    events: list[object],
    state: dict[PropertyId, object] | None = None,
) -> tuple[Element, RecordingUia]:
    typed_state: dict[PropertyId, object] = {PropertyId.BOUNDING_RECTANGLE: _RECT}
    if state is not None:
        typed_state.update(state)
    uia = RecordingUia(events, typed_state)
    return Element._from_native(uia, typed_state), uia


# -- Reads ---------------------------------------------------------------------


def test_read_highlights_then_pauses_before_reading(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.25
    config.delays.pre_action = 0.9
    element, _ = _element_with_state(events, {PropertyId.NAME: "hello"})

    assert element.name == "hello"

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.GREEN, 5),
        ("sleep", 0.25),
        ("prop", PropertyId.NAME),
    ]


def test_read_pauses_without_highlight_when_highlight_is_disabled(events: list[object]) -> None:
    config.highlight.enabled = False
    config.delays.pre_read = 0.1
    element, _ = _element_with_state(events, {PropertyId.NAME: "hello"})

    assert element.name == "hello"

    assert events == [("sleep", 0.1), ("prop", PropertyId.NAME)]


def test_bounding_rectangle_read_is_excluded_from_observation(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.25
    element, _ = _element_with_state(events)

    assert element.bounding_rectangle == _BOUNDS

    assert events == [("prop", PropertyId.BOUNDING_RECTANGLE)]


def test_get_property_bounding_rectangle_is_excluded(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.25
    element, _ = _element_with_state(events)

    assert element.get_property(PropertyId.BOUNDING_RECTANGLE) == _RECT

    assert events == [("prop", PropertyId.BOUNDING_RECTANGLE)]


def test_get_property_and_supported_properties_are_observed(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.05
    element, _ = _element_with_state(events, {PropertyId.NAME: "hello"})

    assert element.get_property(PropertyId.NAME) == "hello"
    assert element.supported_properties() == [PropertyId.NAME]

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.GREEN, 5),
        ("sleep", 0.05),
        ("prop", PropertyId.NAME),
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.GREEN, 5),
        ("sleep", 0.05),
    ]


def test_take_screenshot_is_excluded_from_observation(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.25
    element, _ = _element_with_state(events)
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: Point(-10, -10))
    sentinel = object()

    with patch("juia.element.ImageGrab") as mock_grab:
        mock_grab.grab.return_value = sentinel
        assert element.take_screenshot() is sentinel

    assert events == [("prop", PropertyId.BOUNDING_RECTANGLE)]


def test_pattern_read_uses_read_color(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_read = 0.2
    element, uia = _element_with_state(events)
    uia.native_pattern = FakeValueNative(events)

    assert element.patterns.value.value == "old"

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.GREEN, 5),
        ("sleep", 0.2),
        ("native_read_value", "old"),
    ]


def test_pattern_action_uses_pattern_color(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_action = 0.4
    element, uia = _element_with_state(events)
    uia.native_pattern = FakeValueNative(events)

    element.patterns.value.set_value("new")

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.RED, 5),
        ("sleep", 0.4),
        ("native_set_value", "new"),
    ]


def test_highlight_is_best_effort_when_bounds_cannot_be_read(events: list[object]) -> None:
    class BrokenBoundsUia(RecordingUia):
        def get_property_or_none(
            self, element: object, property_id: PropertyId | int
        ) -> object | None:
            if property_id is PropertyId.BOUNDING_RECTANGLE:
                raise RuntimeError("stale element")
            return super().get_property_or_none(element, property_id)

    config.highlight.enabled = True
    config.delays.pre_read = 0.15
    state: dict[PropertyId, object] = {PropertyId.NAME: "hello"}
    uia = BrokenBoundsUia(events, state)
    element = Element._from_native(uia, state)

    assert element.name == "hello"
    assert events == [("sleep", 0.15), ("prop", PropertyId.NAME)]


# -- Actions -------------------------------------------------------------------


def test_element_focus_uses_pattern_color(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.pre_action = 0.4
    element, _ = _element_with_state(events)

    element.focus()

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.RED, 5),
        ("sleep", 0.4),
        "focus",
    ]


def test_element_click_uses_physical_color_and_dot(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.delays.pre_action = 0.4
    config.delays.pre_read = 0.9
    element, _ = _element_with_state(events)
    monkeypatch.setattr(
        mouse, "_click", lambda button, point: events.append(("mouse_click", button, point))
    )

    element.click()

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.BLUE, 5),
        ("dot", Point(7, 8), Color.BLUE, 8),
        ("sleep", 0.4),
        ("mouse_click", MouseButton.LEFT, Point(7, 8)),
    ]


def test_raw_mouse_click_draws_dot_and_pauses_without_outline(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.delays.pre_action = 0.3
    monkeypatch.setattr(mouse, "_click", lambda _button, _point: events.append("click"))

    mouse.click(MouseButton.LEFT, Point(11, 12))

    assert events == [
        ("dot", Point(11, 12), Color.BLUE, 8),
        ("sleep", 0.3),
        "click",
    ]


def test_physical_style_can_be_customized(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.highlight.physical_color = Color.MAGENTA
    config.highlight.thickness = 2
    config.highlight.dot_radius = 3
    config.delays.pre_action = 0.1
    element, _ = _element_with_state(events)
    monkeypatch.setattr(mouse, "_click", lambda _button, _point: events.append("click"))

    element.click()

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.MAGENTA, 2),
        ("dot", Point(7, 8), Color.MAGENTA, 3),
        ("sleep", 0.1),
        "click",
    ]


def test_pointer_dot_can_be_disabled(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.highlight.pointer_dot = False
    config.delays.pre_action = 0.2
    element, _ = _element_with_state(events)
    monkeypatch.setattr(mouse, "_click", lambda _button, _point: events.append("click"))

    element.click()

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.BLUE, 5),
        ("sleep", 0.2),
        "click",
    ]


def test_raw_mouse_drag_draws_dots_at_both_ends(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.highlight.enabled = True
    config.delays.pre_action = 0.2
    start, end = Point(1, 2), Point(3, 4)
    monkeypatch.setattr(
        mouse,
        "_drag",
        lambda drag_start, drag_end, button: events.append(("drag", drag_start, drag_end, button)),
    )

    mouse.drag(start, end)

    assert events == [
        ("dot", start, Color.BLUE, 8),
        ("dot", end, Color.BLUE, 8),
        ("sleep", 0.2),
        ("drag", start, end, MouseButton.LEFT),
    ]


def test_raw_keyboard_action_pauses_before_action(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeKeyboardInput:
        KEYEVENTF_KEYUP = 0x0002

        @staticmethod
        def _keyboard_input(vk: int, *, scan: int = 0, flags: int = 0) -> tuple[int, int, int]:
            return (vk, scan, flags)

        @staticmethod
        def send_keyboard_events(_events: list[object]) -> None:
            events.append("send")

    monkeypatch.setattr(keyboard, "_input", FakeKeyboardInput())
    monkeypatch.setattr(config.keyboard, "after_input_delay", 0.0)
    config.highlight.enabled = True
    config.delays.pre_action = 0.3

    keyboard.tap(Key.ENTER)

    assert events == [("sleep", 0.3), "send"]


def test_window_close_applies_window_close_delay_after_closing(events: list[object]) -> None:
    config.delays.window_close = 0.6
    element, _ = _element_with_state(events)
    native = FakeCloseNative(events)
    pattern = WindowPattern._from_native(native, element)

    pattern.close()

    assert events == ["close", ("sleep", 0.6)]


# -- Window resolution ---------------------------------------------------------


def _pinned_window_locator(uia: RecordingUia) -> Locator[Window]:
    root = Element._from_native(uia, {"root": True})
    return Locator._create(
        uia,
        Window,
        root=_PinnedRoot(root),
        criteria=_Criteria(),
        scope=TreeScope.DESCENDANTS,
    )


def test_resolving_a_window_applies_window_open_delay(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.delays.window_open = 0.75
    pauses: list[float] = []
    monkeypatch.setattr(_observe, "pause", pauses.append)

    window = _pinned_window_locator(RecordingUia(events)).find(wait=WaitConfig(0.0))

    assert isinstance(window, Window)
    assert pauses == [0.75]


def test_resolving_a_window_highlights_it_in_read_color(events: list[object]) -> None:
    config.highlight.enabled = True
    config.delays.window_open = 0.6
    uia = RecordingUia(events, {PropertyId.BOUNDING_RECTANGLE: _RECT})

    _pinned_window_locator(uia).find(wait=WaitConfig(0.0))

    assert events == [
        ("prop", PropertyId.BOUNDING_RECTANGLE),
        ("outline", _BOUNDS, Color.GREEN, 5),
        ("sleep", 0.6),
    ]


def test_resolving_a_non_window_does_not_apply_window_open_delay(
    events: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.delays.window_open = 0.75
    pauses: list[float] = []
    monkeypatch.setattr(_observe, "pause", pauses.append)
    uia = RecordingUia(events)
    root = Element._from_native(uia, {"root": True})
    locator: Locator[Element] = Locator._create(
        uia,
        Element,
        root=_PinnedRoot(root),
        criteria=_Criteria(),
        scope=TreeScope.DESCENDANTS,
    )

    locator.find(wait=WaitConfig(0.0))

    assert pauses == []
