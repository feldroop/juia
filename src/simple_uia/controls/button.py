"""Button control."""

from simple_uia.element import Element


class Button(Element):
    """A button. Exposes the Invoke pattern."""

    def invoke(self) -> None:
        """Invoke (click) the button via the Invoke pattern."""
        self.patterns.invoke.invoke()
