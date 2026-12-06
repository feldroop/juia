"""TextBox (Edit) control."""

from __future__ import annotations

from simple_uia.controls.control import Control


class TextBox(Control):
    """An editable text box. Exposes the Value pattern."""

    @property
    def value(self) -> str:
        """The current text value."""
        return self._element.patterns.value.value

    @value.setter
    def value(self, text: str) -> None:
        self._element.patterns.value.set_value(text)

    @property
    def is_read_only(self) -> bool:
        return self._element.patterns.value.is_read_only
