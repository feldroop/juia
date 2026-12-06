"""CheckBox control."""

from simple_uia.element import Element
from simple_uia.enums import ToggleState


class CheckBox(Element):
    """A check box. Exposes the Toggle pattern."""

    @property
    def toggle_state(self) -> ToggleState:
        """The current toggle state."""
        return self.patterns.toggle.toggle_state

    @property
    def is_checked(self) -> bool:
        return self.toggle_state is ToggleState.ON

    def toggle(self) -> None:
        """Cycle to the next toggle state."""
        self.patterns.toggle.toggle()
