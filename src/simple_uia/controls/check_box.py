"""CheckBox control."""

from __future__ import annotations

from simple_uia.controls.control import Control
from simple_uia.enums import ToggleState


class CheckBox(Control):
    """A check box. Exposes the Toggle pattern."""

    @property
    def toggle_state(self) -> ToggleState:
        """The current toggle state."""
        return self._element.patterns.toggle.toggle_state

    @property
    def is_checked(self) -> bool:
        return self.toggle_state is ToggleState.ON

    def toggle(self) -> None:
        """Cycle to the next toggle state."""
        self._element.patterns.toggle.toggle()
