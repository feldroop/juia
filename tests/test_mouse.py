"""Unit tests for the synthesized-mouse module.

The low-level Win32 primitives in ``simple_uia._com.input`` are monkeypatched so
these tests run anywhere (no real cursor movement or input injection) and can
assert exactly which events would be sent to ``SendInput``.
"""

import pytest

from simple_uia import mouse
from simple_uia._com import input as win_input
from simple_uia.geometry import Point
from simple_uia.mouse import MouseButton


class FakeInput:
    """Records SendInput batches and simulates cursor position + system settings."""

    def __init__(self, *, swapped: bool = False, dct: float = 0.5) -> None:
        self.sent: list[list[tuple[int, int]]] = []
        self.cursor: tuple[int, int] = (0, 0)
        self.set_calls: list[tuple[int, int]] = []
        self._swapped = swapped
        self._dct = dct
        # Re-expose the flag/delta constants the module reads off this module.
        for name in dir(win_input):
            if name.startswith("MOUSEEVENTF_") or name == "WHEEL_DELTA":
                setattr(self, name, getattr(win_input, name))

    def send_mouse_events(self, events: list[tuple[int, int]]) -> None:
        self.sent.append(list(events))

    def get_cursor_pos(self) -> tuple[int, int]:
        return self.cursor

    def set_cursor_pos(self, x: int, y: int) -> None:
        self.set_calls.append((x, y))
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
    monkeypatch.setattr(mouse, "after_input_delay", 0.0)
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
    monkeypatch.setattr(mouse, "after_input_delay", 0.0)

    mouse.move(Point(5, 6))
    assert fake.set_calls == [(5, 6), (5, 6)]  # exactly one retry
    assert fake.cursor == (5, 6)


def test_click_sends_single_down_up_batch(fake: FakeInput) -> None:
    mouse.click(MouseButton.LEFT, Point(10, 20))
    # One move, then one atomic batch containing exactly down + up.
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


def test_double_click_sends_four_events_in_one_batch(fake: FakeInput) -> None:
    mouse.double_click(MouseButton.LEFT, Point(3, 4))
    down, up = win_input.MOUSEEVENTF_LEFTDOWN, win_input.MOUSEEVENTF_LEFTUP
    assert fake.sent == [[(down, 0), (up, 0), (down, 0), (up, 0)]]


def test_buttons_swapped_maps_left_to_right(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeInput(swapped=True)
    monkeypatch.setattr(mouse, "_input", fake)
    monkeypatch.setattr(mouse, "after_input_delay", 0.0)
    monkeypatch.setattr(mouse, "_last_click_time", {})
    monkeypatch.setattr(mouse, "_last_click_pos", {})

    mouse.click(MouseButton.LEFT, Point(0, 0))
    assert fake.sent == [
        [
            (win_input.MOUSEEVENTF_RIGHTDOWN, 0),
            (win_input.MOUSEEVENTF_RIGHTUP, 0),
        ]
    ]


def test_scroll_encodes_wheel_delta(fake: FakeInput) -> None:
    mouse.scroll(2)
    assert fake.sent == [[(win_input.MOUSEEVENTF_WHEEL, 2 * win_input.WHEEL_DELTA)]]


def test_scroll_down_encodes_negative_delta_as_unsigned(fake: FakeInput) -> None:
    mouse.scroll(-1)
    (events,) = fake.sent
    (flags, data) = events[0]
    assert flags == win_input.MOUSEEVENTF_WHEEL
    # -120 as an unsigned 32-bit DWORD.
    assert data == (-win_input.WHEEL_DELTA) & 0xFFFFFFFF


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
    assert len(fake.sent) == 2  # both clicks still happened
