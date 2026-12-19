"""Property formatting helpers.

Pure formatting helpers used by :meth:`~juia.element.Element.details`:
:func:`format_property_name`, :func:`format_property_value`, and
:func:`collect_properties`.
"""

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
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from enum import IntEnum

    from juia._com.uia import NativeElement, Uia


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
