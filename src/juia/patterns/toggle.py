"""Toggle pattern."""

from enum import IntEnum
from typing import TYPE_CHECKING

from juia._com.errors import com_call

if TYPE_CHECKING:
    from juia._com.uia import NativeElement


class ToggleState(IntEnum):
    """State of a toggleable control (``ToggleState_*``)."""

    OFF = 0
    ON = 1
    INDETERMINATE = 2


class TogglePattern:
    """Wraps ``IUIAutomationTogglePattern``."""

    def __init__(self, native_pattern: NativeElement) -> None:
        self._native = native_pattern

    @property
    def toggle_state(self) -> ToggleState:
        return ToggleState(int(com_call(lambda: self._native.CurrentToggleState)))

    def toggle(self) -> None:
        """Cycle the control to its next toggle state."""
        com_call(self._native.Toggle)
