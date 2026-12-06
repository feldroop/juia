"""Button control."""

from simple_uia.controls.control import Control


class Button(Control):
    """A button. Exposes the Invoke pattern."""

    def invoke(self) -> None:
        """Invoke (click) the button via the Invoke pattern."""
        self._element.patterns.invoke.invoke()
