"""Window control."""

from juia.element import Element


class Window(Element):
    """A top-level or child window.

    Its title is exposed via :attr:`title` (the UIA Name property).
    """

    @property
    def title(self) -> str:
        return self.name

    def close(self) -> None:
        """Close the window via the UIA Window pattern."""
        self.patterns.window.close()
