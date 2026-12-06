"""The Desktop entry point.

Per the design, the entry point for every query is always the desktop root.
"""

from __future__ import annotations

from simple_uia._com.uia import Uia
from simple_uia.element import Element


class Desktop(Element):
    """The root of the UI Automation tree.

    Constructing a :class:`Desktop` initializes the shared UIA COM object and
    wraps the desktop root element. All searches start here.
    """

    def __init__(self) -> None:
        uia = Uia()
        super().__init__(uia, uia.root_element())
