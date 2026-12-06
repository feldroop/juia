"""The live :class:`Element` type.

An ``Element`` is a UI Automation element that has been *resolved* to a live
native COM element. You obtain one by calling :meth:`Locator.find` (or
:meth:`Locator.find_all`) on a :class:`~simple_uia.locator.Locator` spec.

``Element`` exposes the common live surface (properties, ``patterns``) and is the
base class for the typed controls (:class:`Button`, :class:`TextBox`, ...), which
add control-specific capabilities. Property reads always hit COM live; nothing is
memoized, so values reflect the current UI state.
"""

from simple_uia._com.uia import NativeElement, Uia, control_type_of
from simple_uia.enums import ControlType, PropertyId
from simple_uia.geometry import Rectangle
from simple_uia.patterns.registry import Patterns


class Element:
    """A live UI Automation element and base class for typed controls."""

    def __init__(self, uia: Uia, native: NativeElement) -> None:
        self._uia = uia
        self._native = native

    # -- Common properties ---------------------------------------------------

    @property
    def name(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.NAME))

    @property
    def automation_id(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.AUTOMATION_ID))

    @property
    def class_name(self) -> str:
        return str(self._uia.get_property(self._native, PropertyId.CLASS_NAME))

    @property
    def control_type(self) -> ControlType | None:
        return control_type_of(self._uia, self._native)

    @property
    def is_enabled(self) -> bool:
        return bool(self._uia.get_property(self._native, PropertyId.IS_ENABLED))

    @property
    def bounding_rectangle(self) -> Rectangle:
        left, top, right, bottom = self._uia.get_property(
            self._native, PropertyId.BOUNDING_RECTANGLE
        )
        return Rectangle(left, top, right, bottom)

    @property
    def patterns(self) -> Patterns:
        """Lazy accessor for this element's control patterns."""
        return Patterns(self._uia, self._native)

    # -- Identity ------------------------------------------------------------

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Element):
            return NotImplemented
        return self._uia.elements_equal(self._native, other._native)

    def __hash__(self) -> int:
        # RuntimeId uniquely identifies an element while it exists; hashing on it
        # keeps equal elements hash-equal (native COM hashcodes do not).
        runtime_id = self._uia.get_property(self._native, PropertyId.RUNTIME_ID)
        return hash(tuple(runtime_id)) if runtime_id is not None else 0

    def __repr__(self) -> str:
        return f"{type(self).__name__}(control_type={self.control_type!r})"
