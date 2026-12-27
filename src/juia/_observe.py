"""Observation hooks: highlighting and pacing for reads and actions.

The public knobs live in :mod:`juia.config`; this private module is the single
place that applies them. Reads are outlined in the read color, UIA pattern
actions in the pattern color, and physical input in the physical color (with
pointer dots for mouse actions). Highlighting is best effort and must never
turn a working automation operation into a failing one.
"""

import logging
import time
from typing import TYPE_CHECKING

from juia import config, draw
from juia.enums import PropertyId
from juia.geometry import Point, Rectangle

if TYPE_CHECKING:
    from juia.element import Element

_log = logging.getLogger(__name__)


def pause(seconds: float) -> None:
    """Sleep for ``seconds`` when positive."""
    if seconds > 0:
        time.sleep(seconds)


def _raw_bounding_rectangle(element: Element) -> Rectangle | None:
    """Read the outline rectangle without going through observable reads."""
    try:
        raw = element._uia.get_property_or_none(
            element._native_element, PropertyId.BOUNDING_RECTANGLE
        )
        if raw is None:
            return None
        left, top, width, height = raw
        rect = Rectangle(left, top, left + width, top + height)
    except Exception as exc:  # best-effort debug drawing must not fail automation
        _log.debug("could not read bounds to highlight %r: %s", element, exc)
        return None
    if rect.width <= 0 or rect.height <= 0:
        return None
    return rect


def _outline(element: Element, color: draw.Color) -> None:
    if not config.highlight.enabled:
        return
    rect = _raw_bounding_rectangle(element)
    if rect is None:
        return
    try:
        draw.draw_outline(rect, color, thickness=config.highlight.thickness)
    except Exception as exc:  # best-effort debug drawing must not fail automation
        _log.debug("could not highlight %r: %s", element, exc)


def _dot(point: Point, color: draw.Color) -> None:
    if not config.highlight.enabled or not config.highlight.pointer_dot:
        return
    try:
        draw.draw_point(point, color, radius=config.highlight.dot_radius)
    except Exception as exc:  # best-effort debug drawing must not fail automation
        _log.debug("could not draw pointer dot at %s: %s", point, exc)


def highlight_physical(element: Element) -> None:
    """Outline the element of a physical input action (before the pause/dot)."""
    _outline(element, config.highlight.physical_color)


def before_read(element: Element | None = None) -> None:
    """Highlight ``element`` in the read color and pause ``delays.pre_read``."""
    if element is not None:
        _outline(element, config.highlight.read_color)
    pause(config.delays.pre_read)


def before_pattern_action(element: Element | None = None) -> None:
    """Highlight ``element`` in the pattern color and pause ``delays.pre_action``."""
    if element is not None:
        _outline(element, config.highlight.pattern_color)
    pause(config.delays.pre_action)


def before_physical_action(*points: Point) -> None:
    """Draw physical pointer dots, then pause ``delays.pre_action``."""
    for point in points:
        _dot(point, config.highlight.physical_color)
    pause(config.delays.pre_action)


def window_opened[E: Element](elements: list[E]) -> None:
    """Outline resolved windows in the read color, then pause ``window_open``."""
    for element in elements:
        _outline(element, config.highlight.read_color)
    pause(config.delays.window_open)
