"""Synthesized mouse input on raw screen coordinates.

A thin, explicit mouse-control API modelled on FlaUI's ``Mouse`` (and avoiding the
freeze sources in pywinauto's ``_perform_click_input``). It operates purely on
screen pixels; see :meth:`~juia.element.Element.click` for clicking a UIA
element (which resolves a clickable point and calls in here).

Design notes:

* Button/wheel events go through the modern, batched ``SendInput`` (see
  :mod:`juia._com.input`), never the deprecated ``mouse_event``.
* Positioning uses ``SetCursorPos`` with a single bounded re-try to work around a
  known multi-monitor/DPI bug -- never a busy-loop.
* Double-click avoidance is *conditional and bounded*: a click only waits when it
  lands on the same spot as this module's previous click of the same button and
  still inside the system double-click window -- and then only for the remainder
  of that window. We never poll the global ``GetLastInputInfo`` timer (pywinauto's
  hang source).
* No implicit focus. Callers focus explicitly if they need to.
* After each action a small, *bounded* delay (:data:`after_input_delay`) lets the
  OS hardware input queue drain before control returns.

This module keeps process-wide cursor state, so its functions are module-level
(there is a single system cursor).
"""

import logging
import time
from enum import Enum

from juia._com import input as _input
from juia.geometry import Point

_log = logging.getLogger(__name__)

#: Seconds to wait after an action for the OS input queue to be processed. Mirrors
#: FlaUI's ``Wait.UntilInputIsProcessed``. Bounded and adjustable; set to ``0.0``
#: to disable.
after_input_delay: float = 0.05


class MouseButton(Enum):
    """A mouse button."""

    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


# Per-button record of this module's last click, used only to avoid accidentally
# turning two deliberate single clicks at the same spot into a system double click.
_last_click_time: dict[MouseButton, float] = {}
_last_click_pos: dict[MouseButton, Point] = {}


_DOWN_FLAGS = {
    MouseButton.LEFT: _input.MOUSEEVENTF_LEFTDOWN,
    MouseButton.RIGHT: _input.MOUSEEVENTF_RIGHTDOWN,
    MouseButton.MIDDLE: _input.MOUSEEVENTF_MIDDLEDOWN,
}
_UP_FLAGS = {
    MouseButton.LEFT: _input.MOUSEEVENTF_LEFTUP,
    MouseButton.RIGHT: _input.MOUSEEVENTF_RIGHTUP,
    MouseButton.MIDDLE: _input.MOUSEEVENTF_MIDDLEUP,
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
    if after_input_delay > 0:
        time.sleep(after_input_delay)


def get_position() -> Point:
    """Return the current cursor position."""
    x, y = _input.get_cursor_pos()
    return Point(x, y)


def move(point: Point) -> None:
    """Move the cursor to ``point`` instantly.

    Uses ``SetCursorPos`` and, if the cursor did not land (a known multi-monitor
    bug), re-issues it exactly once.
    """
    _log.debug("mouse move -> (%d, %d)", point.x, point.y)
    _input.set_cursor_pos(point.x, point.y)
    if _input.get_cursor_pos() != (point.x, point.y):
        _log.warning(
            "Cursor did not land on (%d, %d) after SetCursorPos; re-issuing once "
            "(known multi-monitor/DPI workaround)",
            point.x,
            point.y,
        )
        _input.set_cursor_pos(point.x, point.y)
    _settle()


def press(button: MouseButton = MouseButton.LEFT) -> None:
    """Press (and hold) ``button`` at the current cursor position."""
    _input.send_mouse_events([(_DOWN_FLAGS[_swap(button)], 0)])
    _settle()


def release(button: MouseButton = MouseButton.LEFT) -> None:
    """Release ``button`` at the current cursor position."""
    _input.send_mouse_events([(_UP_FLAGS[_swap(button)], 0)])
    _settle()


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


def click(button: MouseButton = MouseButton.LEFT, point: Point | None = None) -> None:
    """Click ``button`` (optionally moving to ``point`` first).

    A single press+release, sent as one atomic batch. If this lands on the same
    spot as the previous click of the same button within the system double-click
    window, it first waits out the remainder of that window so two deliberate
    single clicks are not misread as a double click.
    """
    if point is not None:
        move(point)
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
    _input.send_mouse_events([(_DOWN_FLAGS[swapped], 0), (_UP_FLAGS[swapped], 0)])
    _last_click_time[button] = time.perf_counter()
    _last_click_pos[button] = at
    _settle()


def double_click(button: MouseButton = MouseButton.LEFT, point: Point | None = None) -> None:
    """Double-click ``button`` (optionally moving to ``point`` first).

    Sends down/up/down/up as one atomic batch, so the OS reliably reads it as a
    double click regardless of timing.
    """
    if point is not None:
        move(point)
    swapped = _swap(button)
    down, up = _DOWN_FLAGS[swapped], _UP_FLAGS[swapped]
    _log.debug("mouse double_click button=%s (one atomic 4-event batch)", swapped.name.lower())
    _input.send_mouse_events([(down, 0), (up, 0), (down, 0), (up, 0)])
    at = get_position()
    _last_click_time[button] = time.perf_counter()
    _last_click_pos[button] = at
    _settle()


def right_click(point: Point | None = None) -> None:
    """Right-click (optionally moving to ``point`` first)."""
    click(MouseButton.RIGHT, point)


def scroll(lines: float, point: Point | None = None) -> None:
    """Scroll the vertical mouse wheel by ``lines`` (positive up, negative down)."""
    if point is not None:
        move(point)
    data = int(lines * _input.WHEEL_DELTA) & 0xFFFFFFFF
    _log.debug("mouse scroll lines=%s data=0x%08X", lines, data)
    _input.send_mouse_events([(_input.MOUSEEVENTF_WHEEL, data)])
    _settle()
