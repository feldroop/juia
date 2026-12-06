"""The Desktop entry point.

Per the design, the entry point for every specification is always the desktop
root. ``Desktop`` is a :class:`~simple_uia.locator.Locator` for the root element:
building child locators from it performs no COM work, and resolving it (or its
children) is done explicitly via :meth:`~simple_uia.locator.Locator.find`.
"""

from simple_uia._com.uia import NativeElement, Uia
from simple_uia.conditions import Criteria
from simple_uia.element import Element
from simple_uia.enums import TreeScope
from simple_uia.locator import Locator


class Desktop(Locator[Element]):
    """The root of the UI Automation tree and entry point for all locators.

    Constructing a :class:`Desktop` initializes the shared UIA COM object. It does
    not resolve any element until :meth:`find` (or a child locator's ``find``) is
    called.
    """

    def __init__(self) -> None:
        uia = Uia()
        super().__init__(
            uia,
            Element,
            parent=None,
            criteria=Criteria(),
            scope=TreeScope.RECURSIVE,
        )

    # The desktop resolves directly to the root element rather than searching.
    def _resolve_all(self) -> list[NativeElement]:
        return [self._uia.root_element()]

    def _resolve_one(self) -> NativeElement:
        return self._uia.root_element()

    def _resolve_parent_native(self) -> NativeElement:
        return self._uia.root_element()
