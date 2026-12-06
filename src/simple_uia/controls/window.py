"""Window control."""

from simple_uia.element import Element


class Window(Element):
    """A top-level or child window.

    Its title is exposed via :attr:`title` (the UIA Name property).
    """

    @property
    def title(self) -> str:
        return self.name
