"""Window control."""

from __future__ import annotations

from simple_uia.controls.control import Control


class Window(Control):
    """A top-level or child window.

    Its title is exposed via :attr:`title` (the UIA Name property).
    """

    @property
    def title(self) -> str:
        return self._element.name
