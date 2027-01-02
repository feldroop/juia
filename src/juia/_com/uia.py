"""Low-level access to the native UI Automation COM library.

Owns the generated UIA typelib (`CUIAutomation8`) and the `comtypes` calls;
`juia._com.errors` imports only `COMError` for translation, and the package
init sets comtypes' apartment flag before import. See
`docs/decisions/uia-access.md` for connection, element, and pattern rules.
"""

import logging
import threading
from enum import IntEnum
from typing import Any, Protocol, runtime_checkable

import comtypes
import comtypes.client

from juia._com.errors import com_call
from juia.enums import ControlType, PatternId, PropertyId, TreeScope, _PropertyConditionFlags
from juia.exceptions import ComCallError, NotSupportedError

_log = logging.getLogger(__name__)

# Per-thread state: one `Uia` connection per thread, plus a flag recording that
# this thread's COM apartment has been initialized.
_thread_state = threading.local()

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

    This Protocol captures every method the library calls on a `Uia` instance.
    The concrete `_Uia` below implements it against the real COM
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
        self, property_id: PropertyId, value: object, flags: _PropertyConditionFlags
    ) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...

    # -- Queries -------------------------------------------------------------

    def find_all(
        self, element: NativeElement, scope: TreeScope, condition: NativeCondition
    ) -> list[NativeElement]: ...

    def get_parent(self, element: NativeElement) -> NativeElement | None: ...

    # -- Element property access --------------------------------------------

    def get_property(
        self, element: NativeElement, property_id: PropertyId | int
    ) -> NativeValue: ...

    def get_property_or_none(
        self, element: NativeElement, property_id: PropertyId | int
    ) -> NativeValue | None: ...

    def get_element_property(
        self, element: NativeElement, property_id: PropertyId
    ) -> NativeElement | None: ...

    def get_element_array_property(
        self, element: NativeElement, property_id: PropertyId
    ) -> list[NativeElement]: ...

    def get_supported_properties(self, element: NativeElement) -> list[PropertyId]: ...

    def get_raw_supported_properties(
        self, element: NativeElement
    ) -> list[tuple[int, str | None]]: ...

    def get_supported_patterns(self, element: NativeElement) -> list[PatternId]: ...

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
    """Owns the root UIA COM object and factory helpers.

    One instance is created per thread by `get_uia` and reused. Implements the
    `Uia` Protocol.
    """

    def __init__(self) -> None:
        _log.debug("Initializing UIA client (CUIAutomation8, IUIAutomation)")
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
        """Return the element at screen coordinates `(x, y)`.

        Wraps `IUIAutomation::ElementFromPoint`. The point is in physical
        screen coordinates (same space as `GetCursorPos` / juia's
        `juia.geometry.Point`).
        """
        from ctypes.wintypes import tagPOINT

        return com_call(lambda: self._iuia.ElementFromPoint(tagPOINT(x, y)))

    def element_from_handle(self, hwnd: int) -> NativeElement:
        """Return the UIA element for a Win32 window handle.

        Wraps `IUIAutomation::ElementFromHandle`. The handle is an `HWND`
        (the int form used by `juia.enums.PropertyId.NATIVE_WINDOW_HANDLE`).
        """
        return com_call(lambda: self._iuia.ElementFromHandle(hwnd))

    def focused_element(self) -> NativeElement:
        """Return the element that currently has keyboard focus.

        Wraps `IUIAutomation::GetFocusedElement`.
        """
        return com_call(self._iuia.GetFocusedElement)

    # -- Conditions ----------------------------------------------------------

    def true_condition(self) -> NativeCondition:
        return com_call(self._iuia.CreateTrueCondition)

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition:
        return com_call(lambda: self._iuia.CreatePropertyCondition(int(property_id), value))

    def property_condition_ex(
        self, property_id: PropertyId, value: object, flags: _PropertyConditionFlags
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
        """Return the parent of `element` in the ControlView, or `None`.

        Wraps `IUIAutomationTreeWalker::GetParentElement` on the ControlView
        walker (the same walker FlaUI uses for its responsiveness check).

        Two "no parent" shapes must both map to `None`: for the desktop
        root, the walker's out parameter is a **null element pointer** (per
        ControlView nothing exists above the root) -- a null pointer must not
        be passed to `CompareElements`, which rejects it with
        `E_POINTER` -- and, on COM versions whose `GetParentElement`
        reports the root's parent as the root itself, the identity is
        detected by comparison.
        """
        # ControlViewWalker is a COM property; access it via a lambda so the
        # getter is still run inside com_call (COM-error translation).
        walker = com_call(lambda: self._iuia.ControlViewWalker)
        parent = com_call(lambda: walker.GetParentElement(element))
        # ctypes COM pointers are falsy when null (comtypes may also yield None).
        if not parent:
            return None
        # Some COM versions report the root's parent as the root itself;
        # detect that by comparison so callers terminate the walk cleanly.
        if com_call(lambda: self._iuia.CompareElements(parent, element)):
            return None
        return parent

    # -- Element property access ---------------------------------------------

    def get_property(self, element: NativeElement, property_id: PropertyId | int) -> NativeValue:
        return com_call(lambda: element.GetCurrentPropertyValue(int(property_id)))

    def get_property_or_none(
        self, element: NativeElement, property_id: PropertyId | int
    ) -> NativeValue | None:
        """Read a property, returning `None` if the element doesn't support it.

        Uses `GetCurrentPropertyValueEx(ignoreDefaultValue=True)` and checks
        the result against the `ReservedNotSupportedValue` sentinel via
        `CheckNotSupported`. For base properties (30000-30026) that are
        documented as always supported, prefer `get_property` instead.
        """
        raw = com_call(lambda: element.GetCurrentPropertyValueEx(int(property_id), 1))
        if com_call(lambda: self._iuia.CheckNotSupported(raw)):
            return None
        return raw

    def get_element_property(
        self, element: NativeElement, property_id: PropertyId
    ) -> NativeElement | None:
        """Read an element-reference property as a native element, or `None`."""
        raw = self._get_reference_value(element, property_id)
        if raw is None:
            return None
        return com_call(lambda: raw.QueryInterface(self._module.IUIAutomationElement))

    def get_element_array_property(
        self, element: NativeElement, property_id: PropertyId
    ) -> list[NativeElement]:
        """Read an element-array property as native elements."""
        raw = self._get_reference_value(element, property_id)
        if raw is None:
            return []
        array = com_call(lambda: raw.QueryInterface(self._module.IUIAutomationElementArray))
        result: list[NativeElement] = []
        for index in range(array.Length):
            native = com_call(lambda index=index: array.GetElement(index))
            if native:
                result.append(native)
        return result

    def _get_reference_value(self, element: NativeElement, property_id: PropertyId) -> NativeValue:
        """Read an element-reference property, raising `NotSupportedError` if unsupported."""
        raw = com_call(lambda: element.GetCurrentPropertyValueEx(int(property_id), 1))
        if not raw:
            return None
        if com_call(lambda: self._iuia.CheckNotSupported(raw)):
            raise NotSupportedError(f"Property {int(property_id)} is not supported by the element.")
        return raw

    def get_raw_supported_properties(self, element: NativeElement) -> list[tuple[int, str | None]]:
        """Return every property id UIA reports as potentially supported, with its reported name.

        Includes custom property ids registered by third-party providers.
        """
        raw_ids, raw_names = com_call(
            lambda: self._iuia.PollForPotentialSupportedProperties(element)
        )
        return _raw_properties(raw_ids, raw_names)

    def get_supported_properties(self, element: NativeElement) -> list[PropertyId]:
        """Return the standard property ids this element reports as supported."""
        raw_ids = [pid for pid, _ in self.get_raw_supported_properties(element)]
        return _coerce_ids(raw_ids, PropertyId)

    def get_supported_patterns(self, element: NativeElement) -> list[PatternId]:
        """Return the pattern ids this element actually supports.

        Wraps `IUIAutomation::PollForPotentialSupportedPatterns`; custom
        pattern ids not in `juia.enums.PatternId` are filtered out.
        """
        raw_ids, _names = com_call(lambda: self._iuia.PollForPotentialSupportedPatterns(element))
        return _coerce_ids(raw_ids, PatternId)

    def elements_equal(self, left: NativeElement, right: NativeElement) -> bool:
        return bool(com_call(lambda: self._iuia.CompareElements(left, right)))

    def get_clickable_point(self, element: NativeElement) -> tuple[int, int] | None:
        """Return the element's clickable point, or `None` if it has none.

        `IUIAutomationElement::GetClickablePoint` returns a point and a BOOL that
        is false when the element exposes no clickable point.
        """
        point, got = com_call(element.GetClickablePoint)
        if not got:
            return None
        return int(point.x), int(point.y)

    def set_focus(self, element: NativeElement) -> None:
        """Set keyboard focus to `element` (`IUIAutomationElement::SetFocus`)."""
        com_call(element.SetFocus)

    # -- Pattern access ------------------------------------------------------

    def get_pattern(self, element: NativeElement, pattern_id: PatternId) -> NativeElement | None:
        pattern = com_call(lambda: element.GetCurrentPattern(int(pattern_id)))
        # UIA returns a *null* IUnknown pointer (not None, not an error) when the
        # pattern is unsupported; comtypes keeps it as a falsy pointer.
        if not pattern:
            return None
        return pattern

    def query_pattern_interface(self, pattern: NativeElement, interface_name: str) -> NativeElement:
        if not pattern:
            raise ComCallError("Cannot query a pattern interface from a null COM pointer.")
        interface = getattr(self._module, interface_name)
        return com_call(lambda: pattern.QueryInterface(interface))


def _ensure_com_initialized() -> None:
    """Join this thread's COM apartment, at most once per thread.

    comtypes initializes only the thread that imported it, so every other thread
    must initialize COM for itself before it can use an interface pointer. We ask
    for the multithreaded apartment; if the thread already belongs to an STA the
    request is refused (`RPC_E_CHANGED_MODE`) and the thread simply keeps its
    apartment -- the per-thread connection is then created there instead, so no
    mode is ever forced on the host.

    `CoUninitialize` is deliberately not paired here: Windows releases a
    thread's apartment when the thread terminates, and this runs at most once
    per thread, so there is nothing to leak on repeated use.
    """
    if getattr(_thread_state, "com_initialized", False):
        return
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    _thread_state.com_initialized = True


def get_uia() -> Uia:
    """The `Uia` connection for the calling thread, created on first use.

    One connection per thread, reused for every subsequent call in that thread.
    Each connection is created in the calling thread's own apartment, so it is
    never shared across apartments. This is the single connection source for
    every entry point (the desktop and `juia.application.Application`),
    so locators declared at import time perform no COM work until resolved.

    Private to the library; tests inject a fake by patching this function.
    """
    uia = getattr(_thread_state, "uia", None)
    if uia is None:
        _ensure_com_initialized()
        uia = _Uia()
        _thread_state.uia = uia
    return uia


def control_type_of(uia: Uia, element: NativeElement) -> ControlType | None:
    """Read an element's control type as a `ControlType`, if known."""
    raw = uia.get_property(element, PropertyId.CONTROL_TYPE)
    try:
        return ControlType(int(raw))
    except TypeError, ValueError:
        return None


def _raw_properties(raw_ids: object, raw_names: object) -> list[tuple[int, str | None]]:
    """Pair raw property ids with reported names, dropping invalid ids."""
    if not isinstance(raw_ids, (tuple, list)):
        return []
    names: tuple[object, ...] | list[object]
    names = raw_names if isinstance(raw_names, (tuple, list)) else []
    result: list[tuple[int, str | None]] = []
    for index, raw in enumerate(raw_ids):
        try:
            property_id = int(raw)
        except TypeError, ValueError:
            continue
        raw_name = names[index] if index < len(names) else None
        result.append((property_id, raw_name if isinstance(raw_name, str) else None))
    return result


def _raw_ids(raw_ids: object) -> list[int]:
    """Convert a raw SAFEARRAY-like id sequence to plain ints, dropping invalid entries."""
    if not isinstance(raw_ids, (tuple, list)):
        return []
    result: list[int] = []
    for raw in raw_ids:
        try:
            result.append(int(raw))
        except TypeError, ValueError:
            continue
    return result


def _coerce_ids[E: IntEnum](raw_ids: object, enum: type[E]) -> list[E]:
    """Convert raw int ids to `enum` members, dropping unknowns."""
    result: list[E] = []
    for raw in _raw_ids(raw_ids):
        try:
            result.append(enum(raw))
        except ValueError:
            continue
    return result
