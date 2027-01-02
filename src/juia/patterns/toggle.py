"""Toggle pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from enum import IntEnum

from juia import _observe
from juia._com.errors import com_call
from juia.patterns._base import _Pattern

_log = logging.getLogger(__name__)


class ToggleState(IntEnum):
    """State of a toggleable control."""

    OFF = 0
    ON = 1
    INDETERMINATE = 2


class TogglePattern(_Pattern):
    """Capability object for an element's toggle pattern."""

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
