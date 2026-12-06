"""Element property access, discovery, and formatting.

This module provides:

* :class:`Properties` -- the typed property-reading surface for
  :class:`~juia.element.Element`, exposed via ``element.properties``. It holds
  typed ``@property`` accessors for all standard element properties, plus the
  generic ``get()`` / ``supported()`` escape hatches.
* :func:`format_property_name` / :func:`format_property_value` /
  :func:`collect_properties` -- pure formatting helpers used by
  :meth:`~juia.element.Element.details`.
"""

import logging
from typing import TYPE_CHECKING, Any

from juia.enums import (
    AnnotationType,
    ControlType,
    FillType,
    HeadingLevel,
    LandmarkType,
    LiveSetting,
    OrientationType,
    PropertyId,
    VisualEffects,
)
from juia.exceptions import (
    JuiaError,
    NotSupportedError,
    PropertyNotSupportedError,
    _raise_with_context,
)
from juia.geometry import Point, Rectangle

_log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from enum import IntEnum

    from juia._com.uia import NativeElement, NativeValue, Uia
    from juia.element import Element


class Properties:
    """Typed read access to all standard element properties.

    Accessed via ``element.properties``. The ``@property`` accessors below are
    grouped into:

    * **Base properties** (``UIA_*PropertyId`` 30000-30026): documented as
      supported by all elements. These accessors return bare types.
    * **Newer properties** (``UIA_*PropertyId`` 30100+): may or may not be
      supported depending on the element. These accessors return bare types.

    All accessors raise :class:`~juia.exceptions.PropertyNotSupportedError` if
    the element does not support the property. The distinction between "base"
    and "newer" above is only about the UIA property-id range; both groups use
    the same not-supported detection (``GetCurrentPropertyValueEx`` with
    ``ignoreDefaultValue=True`` + ``CheckNotSupported``).

    Two accessors have an additional ``None`` return that is *not* a
    not-supported signal:

    * :attr:`control_type` returns ``ControlType | None`` -- ``None`` means the
      raw control-type id is not a known :class:`~juia.enums.ControlType` member
      (a custom control type), not that the property is unsupported.
    * :attr:`clickable_point` returns ``Point`` -- the not-supported case raises
      (no ``None`` return).

    Element-reference properties (``labeled_by``, ``controller_for``,
    ``described_by``, ``flows_to``, ``flows_from``, ``annotation_objects``)
    return opaque COM pointers and are not exposed as typed accessors; use
    :meth:`get` to read them.

    The generic :meth:`get` reads any property by id; :meth:`supported` discovers
    what the element reports as supported.
    """

    def __init__(self, element: Element) -> None:
        self._element = element
        self._uia = element._uia
        self._native_element = element._native_element

    # -- Internal helper ------------------------------------------------------

    def _require(self, property_id: PropertyId) -> NativeValue:
        """Read a property, raising if the element does not support it.

        Uses ``GetCurrentPropertyValueEx(ignoreDefaultValue=True)`` and checks
        the result against the ``ReservedNotSupportedValue`` sentinel via
        ``IUIAutomation::CheckNotSupported``. Unlike
        :meth:`~juia._com.uia.Uia.get_property` (which returns a documented
        default for unsupported properties), this distinguishes "not supported"
        from "supported with a value", so accessors can raise on genuine
        non-support.
        """
        try:
            raw = self._uia.get_property_or_none(self._native_element, property_id)
        except NotSupportedError as exc:
            raise PropertyNotSupportedError(self._unsupported_message(property_id)) from exc
        except JuiaError as exc:
            _raise_with_context(
                exc, f"while reading property {property_id.name} of {self._element!r}"
            )
        if raw is None:
            raise PropertyNotSupportedError(self._unsupported_message(property_id))
        _log.debug("%s read %s = %r", self._element, property_id.name, raw)
        return raw

    def _unsupported_message(self, property_id: PropertyId) -> str:
        return (
            f"Property {property_id.name} is not supported by {self._element!r}. "
            "Use element.properties.supported() to list supported properties."
        )

    # -- Base properties (30000-30026) ---------------------------------------

    @property
    def runtime_id(self) -> tuple[int, ...]:
        """Opaque array of integers uniquely identifying this element.

        Stable only within a session and only on the same desktop. Treat as
        opaque and use only for equality comparison between two elements.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return tuple(int(v) for v in self._require(PropertyId.RUNTIME_ID))

    @property
    def bounding_rectangle(self) -> Rectangle:
        """Screen coordinates of the rectangle enclosing the element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        left, top, width, height = self._require(PropertyId.BOUNDING_RECTANGLE)
        return Rectangle(left, top, left + width, top + height)

    @property
    def process_id(self) -> int:
        """OS process identifier (PID) of the application that owns this element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.PROCESS_ID))

    @property
    def control_type(self) -> ControlType | None:
        """The element's control type (e.g. ``BUTTON``, ``EDIT``).

        Returns ``None`` if the id is not a known :class:`~juia.enums.ControlType`
        member (custom control types). Note: this ``None`` is *not* a
        not-supported signal -- an unsupported property raises
        :class:`PropertyNotSupportedError`.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.CONTROL_TYPE)
        try:
            return ControlType(int(raw))
        except ValueError:
            return None

    @property
    def localized_control_type(self) -> str:
        """Localized, human-readable description of the control type (e.g. "button").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_CONTROL_TYPE))

    @property
    def name(self) -> str:
        """The element's name (matches on-screen label text, mnemonic stripped).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.NAME))

    @property
    def accelerator_key(self) -> str:
        """Shortcut key combination as a string (e.g. "Ctrl+O").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCELERATOR_KEY))

    @property
    def access_key(self) -> str:
        """The access key / mnemonic character (e.g. "F" for Alt+F).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ACCESS_KEY))

    @property
    def has_keyboard_focus(self) -> bool:
        """Whether this element currently has keyboard focus.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.HAS_KEYBOARD_FOCUS))

    @property
    def is_keyboard_focusable(self) -> bool:
        """Whether the element can accept keyboard focus.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_KEYBOARD_FOCUSABLE))

    @property
    def is_enabled(self) -> bool:
        """Whether the element is enabled and interactable.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_ENABLED))

    @property
    def automation_id(self) -> str:
        """Developer-assigned identifier string, stable across app instances.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.AUTOMATION_ID))

    @property
    def class_name(self) -> str:
        """Class name assigned by the control developer (e.g. "Edit" or "Button").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.CLASS_NAME))

    @property
    def help_text(self) -> str:
        """Help text associated with the element (e.g. placeholder text).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.HELP_TEXT))

    @property
    def clickable_point(self) -> Point:
        """A screen point on the element that can be clicked.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return Point(*self._require(PropertyId.CLICKABLE_POINT))

    @property
    def culture(self) -> int:
        """Locale identifier (LCID) for the element's language/culture.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.CULTURE))

    @property
    def is_control_element(self) -> bool:
        """Whether the element appears in the control view of the UIA tree.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTROL_ELEMENT))

    @property
    def is_content_element(self) -> bool:
        """Whether the element appears in the content view of the UIA tree.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_CONTENT_ELEMENT))

    @property
    def is_password(self) -> bool:
        """Whether the element contains protected/password content.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PASSWORD))

    @property
    def native_window_handle(self) -> int:
        """The element's HWND (window handle), or 0 if the element has no HWND.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.NATIVE_WINDOW_HANDLE))

    @property
    def item_type(self) -> str:
        """Type description for list items (e.g. "Document File", "Folder").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_TYPE))

    @property
    def is_offscreen(self) -> bool:
        """Whether the element is scrolled or collapsed out of view.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_OFFSCREEN))

    @property
    def orientation(self) -> OrientationType:
        """Orientation of the control (horizontal/vertical/none).

        Meaningful for scroll bars, sliders, and similar controls. Returns
        :attr:`~juia.enums.OrientationType.NONE` if the control has no
        orientation.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return OrientationType(int(self._require(PropertyId.ORIENTATION)))

    @property
    def framework_id(self) -> str:
        """Name of the underlying UI framework (e.g. "Win32", "WPF", "Chrome").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FRAMEWORK_ID))

    @property
    def is_required_for_form(self) -> bool:
        """Whether the element must be filled out on a form.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_REQUIRED_FOR_FORM))

    @property
    def item_status(self) -> str:
        """Status text for an item (e.g. "Busy", "Connected").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ITEM_STATUS))

    # -- Newer properties (30100+) -------------------------------------------
    # These may not be supported by all elements; unsupported raises.

    @property
    def aria_role(self) -> str:
        """ARIA role string for the element (e.g. "button", "checkbox").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_ROLE))

    @property
    def aria_properties(self) -> str:
        """Formatted string of ARIA name=value pairs (e.g. "checked=true;disabled=false").

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.ARIA_PROPERTIES))

    @property
    def is_data_valid_for_form(self) -> bool:
        """Whether the entered/selected value is valid for the form rule.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DATA_VALID_FOR_FORM))

    @property
    def provider_description(self) -> str:
        """Formatted string with provider source info including proxy info.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.PROVIDER_DESCRIPTION))

    @property
    def optimize_for_visual_content(self) -> bool:
        """Whether the provider exposes only visible elements (performance hint).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.OPTIMIZE_FOR_VISUAL_CONTENT))

    @property
    def is_peripheral(self) -> bool:
        """Whether the element is peripheral UI (popups, flyouts, context menus).

        Peripheral UI does not take focus when it appears.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_PERIPHERAL))

    @property
    def position_in_set(self) -> int:
        """1-based ordinal location within a set of sibling elements.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.POSITION_IN_SET))

    @property
    def size_of_set(self) -> int:
        """Count of sibling elements in the set this element belongs to.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.SIZE_OF_SET))

    @property
    def level(self) -> int:
        """1-based hierarchy depth (lists, headings, structured data).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.LEVEL))

    @property
    def annotation_types(self) -> tuple[AnnotationType, ...]:
        """Annotation types attached to a document element (comment, spelling error, ...).

        Returns a tuple of :class:`~juia.enums.AnnotationType` members.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.ANNOTATION_TYPES)
        return tuple(AnnotationType(int(v)) for v in raw)

    @property
    def landmark_type(self) -> LandmarkType:
        """Landmark type (main, navigation, search, ...).

        When the value is :attr:`~juia.enums.LandmarkType.CUSTOM`, use
        :attr:`localized_landmark_type` for a human-readable name.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return LandmarkType(int(self._require(PropertyId.LANDMARK_TYPE)))

    @property
    def localized_landmark_type(self) -> str:
        """Localized, human-readable landmark type name.

        Takes precedence over :attr:`landmark_type` when present.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.LOCALIZED_LANDMARK_TYPE))

    @property
    def full_description(self) -> str:
        """Localized, extended description text for the element.

        More detailed than :attr:`help_text`.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return str(self._require(PropertyId.FULL_DESCRIPTION))

    @property
    def fill_color(self) -> int:
        """Interior fill color as a Win32 COLORREF (``0x00BBGGRR``).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return int(self._require(PropertyId.FILL_COLOR))

    @property
    def outline_color(self) -> tuple[int, ...]:
        """Outline color(s) as COLORREF values (``0x00BBGGRR``).

        Returns a tuple because the outline can have multiple color values
        (one per edge).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_COLOR)
        return tuple(int(v) for v in raw)

    @property
    def fill_type(self) -> FillType:
        """How the element's interior is filled (color, gradient, picture, ...).

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return FillType(int(self._require(PropertyId.FILL_TYPE)))

    @property
    def visual_effects(self) -> VisualEffects:
        """Visual effects applied to the element (shadow, glow, bevel, ...).

        A bit field of :class:`~juia.enums.VisualEffects` members combinable
        with ``|``.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return VisualEffects(int(self._require(PropertyId.VISUAL_EFFECTS)))

    @property
    def outline_thickness(self) -> tuple[float, ...]:
        """Outline width(s) in the provider's logical units.

        Returns a tuple because the outline can have different thicknesses per
        edge.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.OUTLINE_THICKNESS)
        return tuple(float(v) for v in raw)

    @property
    def center_point(self) -> Point:
        """Center X,Y in the provider's logical page space.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return Point(*self._require(PropertyId.CENTER_POINT))

    @property
    def rotation(self) -> float:
        """Rotation angle of the element, in degrees.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return float(self._require(PropertyId.ROTATION))

    @property
    def size(self) -> tuple[float, float]:
        """Width and height of the element, in logical units.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        raw = self._require(PropertyId.SIZE)
        return (float(raw[0]), float(raw[1]))

    @property
    def live_setting(self) -> LiveSetting:
        """How aggressively to notify the user of changes to a live region.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return LiveSetting(int(self._require(PropertyId.LIVE_SETTING)))

    @property
    def heading_level(self) -> HeadingLevel:
        """Heading level (1-9, or none) of the element.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return HeadingLevel(int(self._require(PropertyId.HEADING_LEVEL)))

    @property
    def is_dialog(self) -> bool:
        """Whether the element is a dialog window.

        :raises PropertyNotSupportedError: If the element does not support this
            property.
        """
        return bool(self._require(PropertyId.IS_DIALOG))

    # -- Generic property access & discovery ---------------------------------

    def get(self, property_id: PropertyId) -> object:
        """Read any element property by id (a generic escape hatch).

        Wraps ``IUIAutomationElement::GetCurrentPropertyValue``. The typed
        ``@property`` accessors above are the curated, typed surface; this method
        is for reading any property -- including ones without a dedicated
        accessor (e.g. element-reference properties like ``LABELED_BY``) -- which
        is useful for debugging and inspection. The raw VARIANT value is returned
        with no type conversion. Unlike the typed accessors, this does not raise
        :class:`PropertyNotSupportedError`; it returns the UIA-documented default
        value for unsupported properties.
        """
        try:
            return self._uia.get_property(self._native_element, property_id)
        except JuiaError as exc:
            _raise_with_context(
                exc, f"while reading property {property_id.name} of {self._element!r}"
            )

    def supported(self) -> list[PropertyId]:
        """Return the property ids this element reports as supported.

        Wraps ``IUIAutomation::PollForPotentialSupportedProperties``. Custom
        property ids registered by third-party providers (not in
        :class:`~juia.enums.PropertyId`) are filtered out.
        """
        try:
            return self._uia.get_supported_properties(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while listing supported properties of {self._element!r}")


def format_property_name(property_id: PropertyId) -> str:
    """Return a snake_case display name for a property id.

    Strips the ``IS_`` / ``_AVAILABLE`` noise from pattern-availability flags so
    they read as pattern names (e.g. ``IS_INVOKE_PATTERN_AVAILABLE`` -> ``invoke
    pattern``); other properties are lowercased and the enum member name is used
    verbatim (``IS_ENABLED`` -> ``is_enabled``).
    """
    name = property_id.name
    if name.startswith("IS_") and name.endswith("_PATTERN_AVAILABLE"):
        # IS_INVOKE_PATTERN_AVAILABLE -> "invoke pattern"
        core = name[len("IS_") : -len("_PATTERN_AVAILABLE")]
        return core.lower().replace("_", " ") + " pattern"
    return name.lower()


def format_property_value(
    property_id: PropertyId, value: object, *, ascii_only: bool = False
) -> str | None:
    """Format a raw property value for display, or ``None`` to skip it.

    Returns ``None`` for values that add no information to a debug dump:

    * ``None`` (UIA sometimes returns it instead of the documented default).
    * Empty strings (the default for most string properties).
    * ``False`` booleans (the default for all boolean properties).
    * Zero / empty-array numeric defaults, *except* for properties where ``0`` is
      meaningful (``PROCESS_ID``, ``NATIVE_WINDOW_HANDLE``, ...).

    Element-reference properties (``LABELED_BY``, ``CONTROLLER_FOR``,
    ``DESCRIBED_BY``, ``FLOWS_TO``, ``FLOWS_FROM``) return opaque COM pointers
    that cannot be meaningfully displayed without wrapping, so they are skipped.

    :param ascii_only: When ``True``, string values are escaped via :func:`ascii`
        so the result is guaranteed pure ASCII (matches ``render_subtree``'s
        ``ascii_only`` mode).
    """
    # Element-reference properties: the raw value is an opaque COM pointer
    # (a single IUIAutomationElement or an IUIAutomationElementArray) that
    # cannot be meaningfully displayed without wrapping. Skip them.
    if property_id in _ELEMENT_REF_PROPERTIES:
        return None

    # None -> skip (UIA returns it for some unsupported string props).
    if value is None:
        return None

    if isinstance(value, bool):
        return "True" if value else None

    if isinstance(value, str):
        if not value:
            return None
        return ascii(value) if ascii_only else repr(value)

    if isinstance(value, int):
        return _format_int(property_id, value)

    if isinstance(value, float):
        if value == 0.0 and property_id not in _MEANINGFUL_ZERO_PROPERTIES:
            return None
        return repr(value)

    if isinstance(value, (tuple, list)):
        return _format_sequence(property_id, value)

    # Unknown type (e.g. a COM pointer we didn't recognize): show its repr so the
    # value isn't silently dropped, but don't try to interpret it.
    return repr(value)


def _format_int(property_id: PropertyId, value: int) -> str | None:
    """Format an int property value, skipping default zeros and showing enum names."""
    if value == 0 and property_id not in _MEANINGFUL_ZERO_PROPERTIES:
        return None
    if property_id is PropertyId.NATIVE_WINDOW_HANDLE:
        return hex(value)
    enum_cls = _INT_ENUM_PROPERTIES.get(property_id)
    if enum_cls is not None:
        try:
            return enum_cls(value).name
        except ValueError:
            return str(value)
    return str(value)


def _format_sequence(property_id: PropertyId, value: object) -> str | None:
    """Format a tuple/list property value, with special cases per property."""
    if not isinstance(value, (tuple, list)):
        return repr(value)
    if len(value) == 0:
        return None
    formatter = _SEQUENCE_FORMATTERS.get(property_id, _format_sequence_generic)
    return formatter(value)


def _format_sequence_generic(value: Sequence[Any]) -> str:
    return repr(tuple(value))


def _format_sequence_floats(value: Sequence[Any]) -> str:
    return repr(tuple(float(v) for v in value))


def _format_sequence_ints(value: Sequence[Any]) -> str:
    return repr(tuple(int(v) for v in value))


def _format_sequence_annotation_types(value: Sequence[Any]) -> str:
    names: list[str] = []
    for v in value:
        try:
            names.append(AnnotationType(int(v)).name)
        except ValueError:
            names.append(str(v))
    return repr(tuple(names))


_SEQUENCE_FORMATTERS: dict[PropertyId, Callable[[Sequence[Any]], str]] = {
    PropertyId.BOUNDING_RECTANGLE: _format_sequence_floats,
    PropertyId.RUNTIME_ID: _format_sequence_ints,
    PropertyId.CENTER_POINT: _format_sequence_generic,
    PropertyId.SIZE: _format_sequence_generic,
    PropertyId.OUTLINE_COLOR: _format_sequence_ints,
    PropertyId.OUTLINE_THICKNESS: _format_sequence_floats,
    PropertyId.ANNOTATION_TYPES: _format_sequence_annotation_types,
}


#: Properties whose raw value is one or more element references (opaque COM
#: pointers) -- not useful in a text dump. Includes both single-element refs
#: (``LABELED_BY``) and element-array refs (``CONTROLLER_FOR``, ...).
_ELEMENT_REF_PROPERTIES = frozenset(
    {
        PropertyId.LABELED_BY,
        PropertyId.CONTROLLER_FOR,
        PropertyId.DESCRIBED_BY,
        PropertyId.FLOWS_TO,
        PropertyId.FLOWS_FROM,
        PropertyId.ANNOTATION_OBJECTS,
    }
)

#: Properties where ``0`` / ``0.0`` / an empty tuple is a meaningful value that
#: should be shown rather than treated as the default. Int properties whose
#: ``0`` is a documented "none"/"default" sentinel (``FILL_TYPE``,
#: ``LANDMARK_TYPE``, ``HEADING_LEVEL``, ``ORIENTATION``, ``VISUAL_EFFECTS``,
#: ``LIVE_SETTING``, ``LEVEL``, ``POSITION_IN_SET``, ``SIZE_OF_SET``,
#: ``ROTATION``, ``FILL_COLOR``) are deliberately *not* included -- their zero
#: is the default and would just add noise.
_MEANINGFUL_ZERO_PROPERTIES = frozenset(
    {
        PropertyId.PROCESS_ID,
        PropertyId.NATIVE_WINDOW_HANDLE,
        PropertyId.CULTURE,
        PropertyId.RUNTIME_ID,
        PropertyId.BOUNDING_RECTANGLE,
    }
)

#: Mapping from int-valued properties to their corresponding enum, so that
#: :func:`format_property_value` can display ``"HORIZONTAL"`` instead of ``"1"``.
_INT_ENUM_PROPERTIES: dict[PropertyId, type[IntEnum]] = {
    PropertyId.CONTROL_TYPE: ControlType,
    PropertyId.ORIENTATION: OrientationType,
    PropertyId.LIVE_SETTING: LiveSetting,
    PropertyId.LANDMARK_TYPE: LandmarkType,
    PropertyId.HEADING_LEVEL: HeadingLevel,
    PropertyId.FILL_TYPE: FillType,
}


def collect_properties(
    uia: Uia,
    native_element: NativeElement,
    *,
    ascii_only: bool = False,
) -> tuple[tuple[str, str], ...]:
    """Read and format every supported, non-default property of an element.

    Calls ``PollForPotentialSupportedProperties`` to discover what the element
    reports as potentially supported, then reads each value. Base properties
    (ids 30000-30026, documented as always supported) are read via
    ``GetCurrentPropertyValue``; newer properties (ids 30100+) are read via
    ``GetCurrentPropertyValueEx(ignoreDefault=True)`` + ``CheckNotSupported``,
    returning ``None`` when not actually supported. The formatted results are
    returned as ``(name, formatted_value)`` pairs, sorted by name.

    Pattern-availability booleans are included as ``"<pattern> pattern"`` names
    but only when ``True`` (a ``False`` availability is the default and omitted).
    """
    supported = uia.get_supported_properties(native_element)
    pairs: list[tuple[str, str]] = []
    for property_id in supported:
        if int(property_id) >= 30100:
            value = uia.get_property_or_none(native_element, property_id)
        else:
            value = uia.get_property(native_element, property_id)
        formatted = format_property_value(property_id, value, ascii_only=ascii_only)
        if formatted is not None:
            pairs.append((format_property_name(property_id), formatted))
    # Sort alphabetically by name for stable, scannable output.
    pairs.sort(key=lambda p: p[0])
    return tuple(pairs)
