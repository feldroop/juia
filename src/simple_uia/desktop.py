"""The Desktop entry point.

Per the design, the entry point for every specification is always the desktop
root. ``Desktop`` is a :class:`~simple_uia.locator.Locator` for the root element:
building child locators from it performs no COM work, and resolving it (or its
children) is done explicitly via :meth:`~simple_uia.locator.Locator.find`.
"""

from simple_uia._com.uia import Uia
from simple_uia.conditions import Criteria
from simple_uia.element import Element
from simple_uia.enums import TreeScope
from simple_uia.locator import Locator, _PinnedRoot


class Desktop(Locator[Element]):
    """The root of the UI Automation tree and entry point for all locators.

    Constructing a :class:`Desktop` initializes the shared UIA COM object and
    yields a plain :class:`~simple_uia.locator.Locator` *pinned* to the desktop
    root element. There is nothing special about it beyond that anchor: it is
    simply "a locator pinned to the root", the same way
    :meth:`Element.as_locator` pins to any other element. Building children from
    it searches beneath the root; :meth:`find` returns the root element itself.
    """

    def __init__(self) -> None:
        uia = Uia()
        root_element = Element(uia, uia.root_element())
        super().__init__(
            uia,
            Element,
            root=_PinnedRoot(root_element),
            criteria=Criteria(),
            scope=TreeScope.RECURSIVE,
        )
