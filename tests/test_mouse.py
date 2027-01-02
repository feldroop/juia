"""Unit tests for the synthesized-mouse module.

The low-level Win32 primitives in `juia._com.input` are monkeypatched so
these tests run anywhere (no real cursor movement or input injection) and can
assert exactly which events would be sent to `SendInput`.
"""

import threading

import pytest

from juia import config, mouse
from juia._com import input as win_input
from juia.geometry import Point
from juia.mouse import MouseButton, WheelDirection


class FakeInput:
    """Records SendInput batches and simulates cursor position + system settings."""

    def __init__(self, *, swapped: bool = False, dct: float = 0.5) -> None:
        self.sent: list[list[tuple[int, int]]] = []
        self.cursor: tuple[int, int] = (0, 0)
        self.set_calls: list[tuple[int, int]] = []
        # Interleaved record of everything, for order-sensitive assertions.
        self.order: list[tuple[str, object]] = []
        self._swapped = swapped
        self._dct = dct
        # Re-expose the flag/delta constants the module reads off this module.
        for name in dir(win_input):
            if name.startswith("MOUSEEVENTF_") or name == "WHEEL_DELTA":
                setattr(self, name, getattr(win_input, name))

    def send_mouse_events(self, events: list[tuple[int, int]]) -> None:
        self.sent.append(list(events))
        self.order.append(("send", list(events)))

    def get_cursor_pos(self) -> tuple[int, int]:
        return self.cursor

    def set_cursor_pos(self, x: int, y: int) -> None:
        self.set_calls.append((x, y))
        self.order.append(("set", (x, y)))
        self.cursor = (x, y)

    def buttons_swapped(self) -> bool:
        return self._swapped

    def double_click_time(self) -> float:
        return self._dct


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeInput:
    fake = FakeInput()
    monkeypatch.setattr(mouse, "_input", fake)
    # No real sleeps, and reset the module's per-button click memory each test.
    monkeypatch.setattr(config.mouse, "after_input_delay", 0.0)
    monkeypatch.setattr(mouse, "_last_click_time", {})
    monkeypatch.setattr(mouse, "_last_click_pos", {})
    return fake


def test_move_sets_cursor_position(fake: FakeInput) -> None:
    mouse.move(Point(100, 200))
    assert fake.cursor == (100, 200)
    assert fake.set_calls == [(100, 200)]


def test_move_retries_once_when_cursor_did_not_land(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeInput()

    # First SetCursorPos "misses" (leaves cursor elsewhere); module should retry once.
    calls = {"n": 0}
    real_set = fake.set_cursor_pos

    def flaky_set(x: int, y: int) -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            fake.set_calls.append((x, y))
            fake.cursor = (-1, -1)  # did not land
            return
        real_set(x, y)

    monkeypatch.setattr(fake, "set_cursor_pos", flaky_set)
    monkeypatch.setattr(mouse, "_input", fake)
    monkeypatch.setattr(config.mouse, "after_input_delay", 0.0)

    mouse.move(Point(5, 6))
    assert fake.set_calls == [(5, 6), (5, 6)]
    assert fake.cursor == (5, 6)


def test_click_sends_single_down_up_batch(fake: FakeInput) -> None:
    mouse.click(MouseButton.LEFT, Point(10, 20))
    assert fake.cursor == (10, 20)
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_LEFTDOWN, 0),
            (win_input.MOUSEEVENTF_LEFTUP, 0),
        ]
    ]


def test_right_click_uses_right_button(fake: FakeInput) -> None:
    mouse.right_click(Point(1, 2))
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_RIGHTDOWN, 0),
            (win_input.MOUSEEVENTF_RIGHTUP, 0),
        ]
    ]


def test_xbutton_click_sends_x_flags_and_button_data(fake: FakeInput) -> None:
    mouse.click(MouseButton.XBUTTON2, Point(1, 2))
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_XDOWN, win_input.XBUTTON2),
            (win_input.MOUSEEVENTF_XUP, win_input.XBUTTON2),
        ]
    ]


def test_xbutton_double_click_sends_button_data_with_each_event(fake: FakeInput) -> None:
    mouse.double_click(MouseButton.XBUTTON1, Point(3, 4))
    down = (win_input.MOUSEEVENTF_XDOWN, win_input.XBUTTON1)
    up = (win_input.MOUSEEVENTF_XUP, win_input.XBUTTON1)
    assert fake.sent == [[down, up, down, up]]


def test_double_click_sends_four_events_in_one_batch(fake: FakeInput) -> None:
    mouse.double_click(MouseButton.LEFT, Point(3, 4))
    down, up = win_input.MOUSEEVENTF_LEFTDOWN, win_input.MOUSEEVENTF_LEFTUP
    assert fake.sent == [[(down, 0), (up, 0), (down, 0), (up, 0)]]


def test_buttons_swapped_maps_left_to_right(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeInput(swapped=True)
    monkeypatch.setattr(mouse, "_input", fake)
    monkeypatch.setattr(config.mouse, "after_input_delay", 0.0)
    monkeypatch.setattr(mouse, "_last_click_time", {})
    monkeypatch.setattr(mouse, "_last_click_pos", {})

    mouse.click(MouseButton.LEFT, Point(0, 0))
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_RIGHTDOWN, 0),
            (win_input.MOUSEEVENTF_RIGHTUP, 0),
        ]
    ]


def test_buttons_swapped_leaves_xbuttons_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeInput(swapped=True)
    monkeypatch.setattr(mouse, "_input", fake)
    monkeypatch.setattr(config.mouse, "after_input_delay", 0.0)
    monkeypatch.setattr(mouse, "_last_click_time", {})
    monkeypatch.setattr(mouse, "_last_click_pos", {})

    mouse.click(MouseButton.XBUTTON1, Point(0, 0))
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_XDOWN, win_input.XBUTTON1),
            (win_input.MOUSEEVENTF_XUP, win_input.XBUTTON1),
        ]
    ]


def test_scroll_up_encodes_positive_wheel_delta(fake: FakeInput) -> None:
    mouse.scroll(WheelDirection.UP, 2)
    assert fake.sent == [[(win_input.MOUSEEVENTF_WHEEL, 2 * win_input.WHEEL_DELTA)]]


def test_scroll_down_encodes_negative_delta_as_unsigned(fake: FakeInput) -> None:
    mouse.scroll(WheelDirection.DOWN)
    (events,) = fake.sent
    (flags, data) = events[0]
    assert flags == win_input.MOUSEEVENTF_WHEEL
    # -120 as an unsigned 32-bit DWORD.
    assert data == (-win_input.WHEEL_DELTA) & 0xFFFFFFFF


def test_scroll_right_uses_horizontal_wheel(fake: FakeInput) -> None:
    mouse.scroll(WheelDirection.RIGHT, 1.5)
    (events,) = fake.sent
    (flags, data) = events[0]
    assert flags == win_input.MOUSEEVENTF_HWHEEL
    assert data == int(1.5 * win_input.WHEEL_DELTA)


def test_scroll_left_encodes_negative_horizontal_delta(fake: FakeInput) -> None:
    mouse.scroll(WheelDirection.LEFT)
    (events,) = fake.sent
    (flags, data) = events[0]
    assert flags == win_input.MOUSEEVENTF_HWHEEL
    assert data == (-win_input.WHEEL_DELTA) & 0xFFFFFFFF


def test_scroll_moves_cursor_first_when_point_given(fake: FakeInput) -> None:
    mouse.scroll(WheelDirection.UP, 1, point=Point(30, 40))
    assert fake.cursor == (30, 40)
    (events,) = fake.sent
    assert events[0] == (win_input.MOUSEEVENTF_WHEEL, win_input.WHEEL_DELTA)


def test_scroll_rejects_negative_lines(fake: FakeInput) -> None:
    with pytest.raises(ValueError, match="non-negative"):
        mouse.scroll(WheelDirection.DOWN, -1)
    assert fake.sent == []


# -- stepped moves (hover) ---------------------------------------------------


def _no_real_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    sleeps: list[float] = []
    monkeypatch.setattr(mouse.time, "sleep", lambda s: sleeps.append(s))
    return sleeps


def test_hover_travels_in_interpolated_steps(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 10.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 0.5)

    fake.cursor = (0, 0)
    mouse.hover(Point(100, 0))

    # 100px at 10px/step = exactly 10 steps, ending exactly at the target,
    # and no button/wheel events at all -- hover only moves.
    assert fake.set_calls[-1] == (100, 0)
    assert fake.cursor == (100, 0)
    assert len(fake.set_calls) == 10
    assert fake.sent == []


def test_hover_positions_are_linear_between_start_and_end(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 25.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 1000.0)  # fast

    fake.cursor = (0, 0)
    mouse.hover(Point(100, 50))

    # 4 steps of 25px along the diagonal; each position lerps toward the target.
    assert fake.set_calls == [(25, 12), (50, 25), (75, 37), (100, 50)]


def test_hover_paces_each_step_by_the_speed_tunable(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps = _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 10.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 0.5)

    fake.cursor = (0, 0)
    mouse.hover(Point(100, 0))

    # interval = distance / (px per ms) / steps = 100 / 0.5 / 1000 / 10 = 0.02s.
    assert sleeps.count(0.02) == 10


def test_hover_collapses_to_single_jump_when_speed_disabled(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 10.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 0.0)

    fake.cursor = (0, 0)
    mouse.hover(Point(500, 500))

    assert fake.set_calls == [(500, 500)]


def test_hover_no_op_when_already_at_point(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    fake.cursor = (7, 8)
    mouse.hover(Point(7, 8))
    assert fake.set_calls == []


def test_short_hover_takes_at_least_one_step(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 100.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 0.5)

    fake.cursor = (0, 0)
    mouse.hover(Point(5, 0))

    # Distance below one step still lands on the target (steps clamp to >= 1).
    assert fake.set_calls == [(5, 0)]


# -- drag ---------------------------------------------------------------------


def test_drag_presses_travels_and_releases_in_order(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    monkeypatch.setattr(config.mouse, "move_pixels_per_step", 20.0)
    monkeypatch.setattr(config.mouse, "move_pixels_per_millisecond", 0.5)

    fake.cursor = (900, 900)
    mouse.drag(Point(0, 0), Point(60, 0))

    # Exactly two SendInput batches: button down before the travel, button up
    # after it (and nothing between the two).
    down, up = win_input.MOUSEEVENTF_LEFTDOWN, win_input.MOUSEEVENTF_LEFTUP
    assert fake.sent == [[(down, 0)], [(up, 0)]]

    # Order: jump to start, DOWN, stepped moves (3 at 20px/step), UP.
    kinds = [kind for kind, _ in fake.order]
    assert kinds == ["set"] + ["send"] + ["set"] * 3 + ["send"]
    assert fake.order[0] == ("set", (0, 0))
    assert fake.order[1] == ("send", [(down, 0)])
    assert fake.set_calls[-1] == (60, 0)
    assert fake.order[-1] == ("send", [(up, 0)])
    assert fake.cursor == (60, 0)


def test_drag_same_point_presses_and_releases_without_moves(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_real_sleeps(monkeypatch)
    fake.cursor = (5, 5)
    mouse.drag(Point(5, 5), Point(5, 5))

    # Jump to start (lands exactly there -- one set), down, no travel, up.
    down, up = win_input.MOUSEEVENTF_LEFTDOWN, win_input.MOUSEEVENTF_LEFTUP
    assert fake.sent == [[(down, 0)], [(up, 0)]]
    assert fake.set_calls == [(5, 5)]


def test_drag_honours_swapped_buttons(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeInput(swapped=True)
    monkeypatch.setattr(mouse, "_input", fake)
    monkeypatch.setattr(config.mouse, "after_input_delay", 0.0)
    monkeypatch.setattr(mouse, "_last_click_time", {})
    monkeypatch.setattr(mouse, "_last_click_pos", {})
    _no_real_sleeps(monkeypatch)

    mouse.drag(Point(0, 0), Point(10, 0), MouseButton.LEFT)

    down, up = win_input.MOUSEEVENTF_RIGHTDOWN, win_input.MOUSEEVENTF_RIGHTUP
    assert fake.sent == [[(down, 0)], [(up, 0)]]


def test_click_waits_out_double_click_window_on_same_spot(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(mouse.time, "sleep", lambda s: sleeps.append(s))
    # Pretend both clicks happen at t=0 (well inside the 0.5s double-click window).
    monkeypatch.setattr(mouse.time, "perf_counter", lambda: 0.0)

    mouse.click(MouseButton.LEFT, Point(50, 50))
    mouse.click(MouseButton.LEFT, Point(50, 50))  # same spot -> must wait

    assert sleeps, "expected a bounded wait before the second same-spot click"
    # The wait is bounded by the double-click time (+ small fudge), never unbounded.
    assert max(sleeps) <= fake.double_click_time() + 0.02


def test_click_does_not_wait_on_different_spot(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(mouse.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(mouse.time, "perf_counter", lambda: 0.0)

    mouse.click(MouseButton.LEFT, Point(10, 10))
    mouse.click(MouseButton.LEFT, Point(300, 300))  # different spot -> no wait

    assert sleeps == []
    assert len(fake.sent) == 2


def test_concurrent_clicks_to_the_same_spot_complete_safely(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The click bookkeeping lock keeps concurrent clicks free of races."""
    monkeypatch.setattr(mouse.time, "sleep", lambda _s: None)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            mouse.click(MouseButton.LEFT, Point(50, 50))
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(fake.sent) == 4
