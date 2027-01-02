"""Toggle pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from enum import IntEnum
from typing import TYPE_CHECKING, Self

from juia import _observe
from juia._com.errors import com_call

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

_log = logging.getLogger(__name__)


class ToggleState(IntEnum):
    """State of a toggleable control."""

    OFF = 0
    ON = 1
    INDETERMINATE = 2


class TogglePattern:
    """Capability object for an element's toggle pattern."""

    _native_pattern: NativeElement
    _element: Element

    def __init__(self) -> None:
        raise TypeError("TogglePattern instances are obtained from element.patterns.toggle.")

    @classmethod
    def _from_native(cls, native_pattern: NativeElement, element: Element) -> Self:
        pattern = cls.__new__(cls)
        pattern._native_pattern = native_pattern
        pattern._element = element
        return pattern

    @property
    def toggle_state(self) -> ToggleState:
        """The control's current toggle state."""
        _observe.before_read(self._element)
        state = ToggleState(
            int(
                com_call(
                    lambda: self._native_pattern.CurrentToggleState,
                    context=f"while reading the toggle state of {self._element!r}",
                )
            )
        )
        _log.debug("%s read toggle_state = %s", self._element, state.name)
        return state

    def toggle(self) -> None:
        """Cycle the control to its next toggle state."""
        _log.debug("%s toggle()", self._element)
        _observe.before_pattern_action(self._element)
        com_call(self._native_pattern.Toggle, context=f"while toggling {self._element!r}")
