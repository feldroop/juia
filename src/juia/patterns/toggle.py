"""Toggle pattern."""

from typing import TYPE_CHECKING

from juia._com.errors import com_call
from juia.enums import ToggleState

if TYPE_CHECKING:
    from juia._com.uia import NativeElement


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
