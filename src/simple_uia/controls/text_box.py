"""TextBox (Edit) control."""

from simple_uia.element import Element


class TextBox(Element):
    """An editable text box. Exposes the Value pattern."""

    @property
    def value(self) -> str:
        """The current text value."""
        return self.patterns.value.value

    @value.setter
    def value(self, text: str) -> None:
        self.patterns.value.set_value(text)

    @property
    def is_read_only(self) -> bool:
        return self.patterns.value.is_read_only
