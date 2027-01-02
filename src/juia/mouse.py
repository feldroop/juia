"""Synthesized mouse input on physical screen pixels.

A thin, explicit mouse-control API that acts on the single system cursor. It
never changes keyboard focus; see `juia.element.Element.click` for clicking a
UIA element (which resolves a clickable point and delegates here). Left and
right buttons honor the system's swapped-button setting.

Actions return after a short drain delay (`juia.config.mouse.after_input_delay`)
so the OS has processed the input. Hover and drag travel is stepped so hover- and
drag-tracking UIs observe the motion (see `hover` and `drag`).

See `docs/decisions/input-synthesis.md` for implementation notes.
"""

import logging
import math
import threading
import time
from enum import Enum

from juia import _observe, config
from juia._com import input as _input
from juia.geometry import Point

_log = logging.getLogger(__name__)


class MouseButton(Enum):
    """A mouse button. Left and right honor the system's swapped-button setting."""

    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"
    XBUTTON1 = "xbutton1"
    XBUTTON2 = "xbutton2"


class WheelDirection(Enum):
    """The direction a mouse wheel scrolls.

    The member determines both the wheel (vertical or horizontal) and the sign;
    `lines` is always a non-negative magnitude counted in wheel notches (see
    `scroll`).
    """

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"


#: Maps each wheel direction to `(SendInput flags, sign)` for the delta.
_WHEEL_SPECS: dict[WheelDirection, tuple[int, int]] = {
    WheelDirection.UP: (_input.MOUSEEVENTF_WHEEL, 1),
    WheelDirection.DOWN: (_input.MOUSEEVENTF_WHEEL, -1),
    WheelDirection.LEFT: (_input.MOUSEEVENTF_HWHEEL, -1),
    WheelDirection.RIGHT: (_input.MOUSEEVENTF_HWHEEL, 1),
}


# Per-button record of this module's last click, used only to avoid accidentally
# turning two deliberate single clicks at the same spot into a system double click.
_last_click_time: dict[MouseButton, float] = {}
_last_click_pos: dict[MouseButton, Point] = {}

# Serializes the click bookkeeping (the check in _avoid_accidental_double_click
# and the state update in click/double_click) so the read-modify-write stays
# consistent when several threads click through this module. The whole click is
# performed under the lock, since the system cursor is process-wide regardless.
_click_state_lock = threading.Lock()


_DOWN_EVENTS: dict[MouseButton, tuple[int, int]] = {
    MouseButton.LEFT: (_input.MOUSEEVENTF_LEFTDOWN, 0),
    MouseButton.RIGHT: (_input.MOUSEEVENTF_RIGHTDOWN, 0),
    MouseButton.MIDDLE: (_input.MOUSEEVENTF_MIDDLEDOWN, 0),
    MouseButton.XBUTTON1: (_input.MOUSEEVENTF_XDOWN, _input.XBUTTON1),
    MouseButton.XBUTTON2: (_input.MOUSEEVENTF_XDOWN, _input.XBUTTON2),
}
_UP_EVENTS: dict[MouseButton, tuple[int, int]] = {
    MouseButton.LEFT: (_input.MOUSEEVENTF_LEFTUP, 0),
    MouseButton.RIGHT: (_input.MOUSEEVENTF_RIGHTUP, 0),
    MouseButton.MIDDLE: (_input.MOUSEEVENTF_MIDDLEUP, 0),
    MouseButton.XBUTTON1: (_input.MOUSEEVENTF_XUP, _input.XBUTTON1),
    MouseButton.XBUTTON2: (_input.MOUSEEVENTF_XUP, _input.XBUTTON2),
}


def _swap(button: MouseButton) -> MouseButton:
    """Honour the system left-handed (swapped-button) setting."""
    if not _input.buttons_swapped():
        return button
    if button is MouseButton.LEFT:
        return MouseButton.RIGHT
    if button is MouseButton.RIGHT:
        return MouseButton.LEFT
    return button


def _settle() -> None:
    if config.mouse.after_input_delay > 0:
        time.sleep(config.mouse.after_input_delay)


def get_position() -> Point:
    """Return the current cursor position in physical screen pixels."""
    x, y = _input.get_cursor_pos()
    return Point(x, y)


def _set_position(point: Point) -> None:
    """Position the cursor instantly (single bounded re-try, no settle)."""
    _input.set_cursor_pos(point.x, point.y)
    if _input.get_cursor_pos() != (point.x, point.y):
        _log.warning(
            "Cursor did not land on (%d, %d) after SetCursorPos; re-issuing once "
            "(known multi-monitor/DPI workaround)",
            point.x,
            point.y,
        )
        _input.set_cursor_pos(point.x, point.y)


def _move(point: Point) -> None:
    _log.debug("mouse move -> (%d, %d)", point.x, point.y)
    _set_position(point)
    _settle()


def _cursor_points() -> tuple[Point, ...]:
    """Current cursor position for pointer dots, only when they will be drawn."""
    if not (config.highlight.enabled and config.highlight.pointer_dot):
        return ()
    return (get_position(),)


def move(point: Point) -> None:
    """Move the cursor to `point` instantly, without intermediate travel.

    If the cursor does not land on `point`, the move is retried once. For a
    stepped move that hover-tracking UIs observe, use `hover`. No implicit
    focus.
    """
    _observe.before_physical_action(point)
    _move(point)


def _stepped_move(target: Point) -> None:
    """Move the cursor to `target` in interpolated steps (FlaUI's `MoveTo`).

    Linear interpolation only, straight-line path, no easing. The step count
    comes from `juia.config.mouse.move_pixels_per_step` and the pacing from
    `juia.config.mouse.move_pixels_per_millisecond`; stepping is disabled when
    either value is non-positive, collapsing the whole travel into a single
    jump. Each intermediate position is set via `_set_position` (so it inherits
    the bounded multi-monitor re-try).
    """
    start = get_position()
    if start == target:
        return
    if config.mouse.move_pixels_per_millisecond <= 0 or config.mouse.move_pixels_per_step <= 0:
        _set_position(target)
        return
    distance = math.hypot(target.x - start.x, target.y - start.y)
    steps = max(int(distance / config.mouse.move_pixels_per_step), 1)
    interval = distance / config.mouse.move_pixels_per_millisecond / 1000.0 / steps
    _log.debug(
        "stepped move (%d, %d) -> (%d, %d): %d step(s), %.1fms interval",
        start.x,
        start.y,
        target.x,
        target.y,
        steps,
        interval * 1000.0,
    )
    for step in range(1, steps + 1):
        if interval > 0:
            time.sleep(interval)
        factor = step / steps
        _set_position(
            Point(
                int(start.x + (target.x - start.x) * factor),
                int(start.y + (target.y - start.y) * factor),
            )
        )


def _hover(point: Point) -> None:
    _log.debug("mouse hover -> (%d, %d)", point.x, point.y)
    _stepped_move(point)
    _settle()


def hover(point: Point) -> None:
    """Move the cursor to `point` with a stepped, interpolated motion.

    Leaves the cursor hovering at `point` without clicking. The travel is
    stepped linearly so hover-tracking UIs (tooltips, hover-revealed menus,
    drag detection) observe intermediate positions. Pacing is governed by
    `juia.config.mouse.move_pixels_per_step` and
    `juia.config.mouse.move_pixels_per_millisecond`; stepping is disabled when
    either value is non-positive, in which case the cursor jumps directly. No
    implicit focus.
    """
    _observe.before_physical_action(point)
    _hover(point)


def _press(button: MouseButton) -> None:
    _input.send_mouse_events([_DOWN_EVENTS[_swap(button)]])
    _settle()


def _release(button: MouseButton) -> None:
    _input.send_mouse_events([_UP_EVENTS[_swap(button)]])
    _settle()


def _drag(start: Point, end: Point, button: MouseButton) -> None:
    _move(start)
    _log.debug(
        "mouse drag button=%s (%d, %d) -> (%d, %d)",
        button.name.lower(),
        start.x,
        start.y,
        end.x,
        end.y,
    )
    _press(button)
    _stepped_move(end)
    _release(button)


def drag(start: Point, end: Point, button: MouseButton = MouseButton.LEFT) -> None:
    """Press `button` at `start` and release it at `end`.

    Jumps to `start`, presses `button`, travels to `end` in stepped motion so
    drag-tracking UIs observe intermediate positions, then releases `button`.
    No implicit focus.
    """
    _observe.before_physical_action(start, end)
    _drag(start, end, button)


def press(button: MouseButton = MouseButton.LEFT) -> None:
    """Press and hold `button` at the current cursor position.

    The button stays down until `release`.
    """
    _observe.before_physical_action(*_cursor_points())
    _press(button)


def release(button: MouseButton = MouseButton.LEFT) -> None:
    """Release `button` at the current cursor position.

    Pairs with `press`.
    """
    _observe.before_physical_action(*_cursor_points())
    _release(button)


def _avoid_accidental_double_click(button: MouseButton, at: Point) -> None:
    last_time = _last_click_time.get(button)
    if last_time is None or _last_click_pos.get(button) != at:
        return
    remaining = _input.double_click_time() - (time.perf_counter() - last_time)
    if remaining > 0:
        sleep_for = remaining + 0.013
        _log.debug(
            "click at same spot within the double-click window; waiting %.3fs so two "
            "deliberate single clicks are not misread as a double click",
            sleep_for,
        )
        # +a small fudge, as FlaUI does, to stay clear of the window's edge.
        time.sleep(sleep_for)


def _click(button: MouseButton, point: Point | None) -> None:
    with _click_state_lock:
        if point is not None:
            _move(point)
        at = get_position()
        _avoid_accidental_double_click(button, at)
        swapped = _swap(button)
        _log.debug(
            "mouse click button=%s at=(%d, %d)%s",
            swapped.name.lower(),
            at.x,
            at.y,
            " (swapped)" if swapped is not button else "",
        )
        _input.send_mouse_events([_DOWN_EVENTS[swapped], _UP_EVENTS[swapped]])
        _last_click_time[button] = time.perf_counter()
        _last_click_pos[button] = at
        _settle()


def click(button: MouseButton = MouseButton.LEFT, point: Point | None = None) -> None:
    """Click `button` once, optionally moving to `point` first.

    The press and release are delivered atomically. If the click lands on the
    same spot as this module's previous click of the same button and the system
    double-click interval has not yet elapsed, the call first waits out the
    remainder of that interval so two deliberate single clicks are not
    misinterpreted as a double click. No implicit focus.
    """
    points = (point,) if point is not None else _cursor_points()
    _observe.before_physical_action(*points)
    _click(button, point)


def _double_click(button: MouseButton, point: Point | None) -> None:
    with _click_state_lock:
        if point is not None:
            _move(point)
        swapped = _swap(button)
        down, up = _DOWN_EVENTS[swapped], _UP_EVENTS[swapped]
        _log.debug("mouse double_click button=%s (one atomic 4-event batch)", swapped.name.lower())
        _input.send_mouse_events([down, up, down, up])
        at = get_position()
        _last_click_time[button] = time.perf_counter()
        _last_click_pos[button] = at
        _settle()


def double_click(button: MouseButton = MouseButton.LEFT, point: Point | None = None) -> None:
    """Double-click `button`, optionally moving to `point` first.

    Both press/release pairs are delivered atomically so the double click is
    recognized regardless of timing. No implicit focus.
    """
    points = (point,) if point is not None else _cursor_points()
    _observe.before_physical_action(*points)
    _double_click(button, point)


def right_click(point: Point | None = None) -> None:
    """Right-click, optionally moving to `point` first.

    Equivalent to `click(MouseButton.RIGHT, point)`.
    """
    click(MouseButton.RIGHT, point)


def scroll(
    direction: WheelDirection,
    lines: float = 1.0,
    *,
    point: Point | None = None,
) -> None:
    """Scroll the mouse wheel `lines` notches in `direction`.

    `lines` is a non-negative magnitude counted in wheel notches (one notch is
    one click of a physical wheel); fractional values are allowed and
    smooth-scrolling applications accumulate partial notches. How far a notch
    travels is up to the receiving application: typically the system's
    lines-per-notch setting (three by default), while e.g. browsers scroll a
    fixed pixel amount instead. `direction` alone determines both the wheel
    (vertical or horizontal) and the sign. Optionally moves the cursor to
    `point` first; the window under the cursor receives the wheel.

    Raises `ValueError` if `lines` is negative.
    """
    if lines < 0:
        raise ValueError(
            f"lines must be a non-negative magnitude (got {lines}); "
            "the WheelDirection member determines the sign."
        )
    points = (point,) if point is not None else _cursor_points()
    _observe.before_physical_action(*points)
    _scroll(direction, lines, point=point)


def _scroll(
    direction: WheelDirection,
    lines: float,
    *,
    point: Point | None,
) -> None:
    if point is not None:
        _move(point)
    flags, sign = _WHEEL_SPECS[direction]
    data = int(lines * _input.WHEEL_DELTA * sign) & 0xFFFFFFFF
    _log.debug(
        "mouse scroll direction=%s lines=%s flags=0x%04X data=0x%08X",
        direction.name,
        lines,
        flags,
        data,
    )
    _input.send_mouse_events([(flags, data)])
    _settle()
