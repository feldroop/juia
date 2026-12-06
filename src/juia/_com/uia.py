"""Low-level access to the native UI Automation COM library.

This module is the single place that talks to ``comtypes`` and the generated
``UIAutomationClient`` typelib. Everything above this layer works with the typed
wrappers in :mod:`juia` and never imports ``comtypes`` directly.

Native COM objects are treated as opaque (typed as ``Any``) because the
comtypes-generated interfaces have no static stubs; all interaction is funnelled
through the small, typed helper functions here.
"""

from typing import Any, Protocol, runtime_checkable

import comtypes
import comtypes.client

from juia._com.errors import com_call
from juia.enums import ControlType, PatternId, PropertyConditionFlags, PropertyId, TreeScope

# CLSID of the modern CUIAutomation8 coclass.
_CUIAUTOMATION8_CLSID = comtypes.GUID("{E22AD333-B25F-460C-83D0-0581107395C9}")

# A native COM object; comtypes provides no static types for these.
NativeElement = Any
NativeCondition = Any
NativeAutomation = Any
# A value read from a native VARIANT property (int, str, bool, tuple, ...).
NativeValue = Any


@runtime_checkable
class Uia(Protocol):
    """The UI Automation collaborator surface used throughout the library.

    This Protocol captures every method the library calls on a ``Uia`` instance.
    The concrete :class:`_ConcreteUia` below implements it against the real COM
    stack; test fakes can implement it structurally (no inheritance needed).
    """

    # -- Roots ---------------------------------------------------------------

    def root_element(self) -> NativeElement: ...

    def element_from_point(self, x: int, y: int) -> NativeElement: ...

    def element_from_handle(self, hwnd: int) -> NativeElement: ...

    def focused_element(self) -> NativeElement: ...

    # -- Conditions ----------------------------------------------------------

    def true_condition(self) -> NativeCondition: ...

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition: ...

    def property_condition_ex(
        self, property_id: PropertyId, value: object, flags: PropertyConditionFlags
    ) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...

    # -- Queries -------------------------------------------------------------

    def find_all(
        self, element: NativeElement, scope: TreeScope, condition: NativeCondition
    ) -> list[NativeElement]: ...

    def get_parent(self, element: NativeElement) -> NativeElement | None: ...

    # -- Element property access --------------------------------------------

    def get_property(self, element: NativeElement, property_id: PropertyId) -> NativeValue: ...

    def elements_equal(self, left: NativeElement, right: NativeElement) -> bool: ...

    def get_clickable_point(self, element: NativeElement) -> tuple[int, int] | None: ...

    def set_focus(self, element: NativeElement) -> None: ...

    # -- Pattern access ------------------------------------------------------

    def get_pattern(
        self, element: NativeElement, pattern_id: PatternId
    ) -> NativeElement | None: ...

    def query_pattern_interface(
        self, pattern: NativeElement, interface_name: str
    ) -> NativeElement: ...


class _Uia:
    """Owns the root ``IUIAutomation`` COM object and factory helpers.

    A single instance is shared for a process; :func:`~juia.locator.desktop`
    creates it lazily. Implements the :class:`Uia` Protocol.
    """

    def __init__(self) -> None:
        self._module = comtypes.client.GetModule("UIAutomationCore.dll")
        self._iuia: NativeAutomation = com_call(
            lambda: comtypes.CoCreateInstance(
                _CUIAUTOMATION8_CLSID,
                interface=self._module.IUIAutomation,
                clsctx=comtypes.CLSCTX_INPROC_SERVER,
            )
        )

    # -- Roots ---------------------------------------------------------------

    def root_element(self) -> NativeElement:
        """Return the desktop root element."""
        return com_call(self._iuia.GetRootElement)

    def element_from_point(self, x: int, y: int) -> NativeElement:
        """Return the element at screen coordinates ``(x, y)``.

        Wraps ``IUIAutomation::ElementFromPoint``. The point is in physical
        screen coordinates (same space as ``GetCursorPos`` / juia's
        :class:`~juia.geometry.Point`).
        """
        from ctypes.wintypes import tagPOINT

        return com_call(lambda: self._iuia.ElementFromPoint(tagPOINT(x, y)))

    def element_from_handle(self, hwnd: int) -> NativeElement:
        """Return the UIA element for a Win32 window handle.

        Wraps ``IUIAutomation::ElementFromHandle``. The handle is an ``HWND``
        (the int form used by :data:`~juia.enums.PropertyId.NATIVE_WINDOW_HANDLE`).
        """
        return com_call(lambda: self._iuia.ElementFromHandle(hwnd))

    def focused_element(self) -> NativeElement:
        """Return the element that currently has keyboard focus.

        Wraps ``IUIAutomation::GetFocusedElement``.
        """
        return com_call(self._iuia.GetFocusedElement)

    # -- Conditions ----------------------------------------------------------

    def true_condition(self) -> NativeCondition:
        return com_call(self._iuia.CreateTrueCondition)

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition:
        return com_call(lambda: self._iuia.CreatePropertyCondition(int(property_id), value))

    def property_condition_ex(
        self, property_id: PropertyId, value: object, flags: PropertyConditionFlags
    ) -> NativeCondition:
        return com_call(
            lambda: self._iuia.CreatePropertyConditionEx(int(property_id), value, int(flags))
        )

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition:
        """Combine conditions with AND, short-circuiting the trivial cases."""
        if not conditions:
            return self.true_condition()
        if len(conditions) == 1:
            return conditions[0]
        return com_call(lambda: self._iuia.CreateAndConditionFromArray(conditions))

    # -- Queries -------------------------------------------------------------

    def find_all(
        self, element: NativeElement, scope: TreeScope, condition: NativeCondition
    ) -> list[NativeElement]:
        array = com_call(lambda: element.FindAll(int(scope), condition))
        return [com_call(lambda i=i: array.GetElement(i)) for i in range(array.Length)]

    # -- Tree walking --------------------------------------------------------

    def get_parent(self, element: NativeElement) -> NativeElement | None:
        """Return the parent of ``element`` in the ControlView, or ``None``.

        Wraps ``IUIAutomationTreeWalker::GetParentElement`` on the ControlView
        walker (the same walker FlaUI uses for its responsiveness check). The
        root element's parent is itself per the COM API, so callers walking up
        to find a window handle should stop when the element stops changing.
        """
        walker = com_call(self._iuia.ControlViewWalker)
        parent = com_call(lambda: walker.GetParentElement(element))
        # The walker returns the root's parent as the root itself; detect that
        # by comparison so callers can terminate the walk cleanly.
        if com_call(lambda: self._iuia.CompareElements(parent, element)):
            return None
        return parent

    # -- Element property access ---------------------------------------------

    def get_property(self, element: NativeElement, property_id: PropertyId) -> NativeValue:
        return com_call(lambda: element.GetCurrentPropertyValue(int(property_id)))

    def elements_equal(self, left: NativeElement, right: NativeElement) -> bool:
        return bool(com_call(lambda: self._iuia.CompareElements(left, right)))

    def get_clickable_point(self, element: NativeElement) -> tuple[int, int] | None:
        """Return the element's clickable point, or ``None`` if it has none.

        ``IUIAutomationElement::GetClickablePoint`` returns a point and a BOOL that
        is false when the element exposes no clickable point.
        """
        point, got = com_call(element.GetClickablePoint)
        if not got:
            return None
        return int(point.x), int(point.y)

    def set_focus(self, element: NativeElement) -> None:
        """Set keyboard focus to ``element`` (``IUIAutomationElement::SetFocus``)."""
        com_call(element.SetFocus)

    # -- Pattern access ------------------------------------------------------

    def get_pattern(self, element: NativeElement, pattern_id: PatternId) -> NativeElement | None:
        return com_call(lambda: element.GetCurrentPattern(int(pattern_id)))

    def query_pattern_interface(self, pattern: NativeElement, interface_name: str) -> NativeElement:
        interface = getattr(self._module, interface_name)
        return com_call(lambda: pattern.QueryInterface(interface))


def control_type_of(uia: Uia, element: NativeElement) -> ControlType | None:
    """Read an element's control type as a :class:`ControlType`, if known."""
    raw = uia.get_property(element, PropertyId.CONTROL_TYPE)
    try:
        return ControlType(int(raw))
    except TypeError, ValueError:
        return None
