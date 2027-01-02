"""Internal property-formatting helpers for `Element.details`.

See `docs/decisions/property-details.md` for the dump-formatting rules.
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
    """Return the display name for a property id."""
    name = property_id.name
    if name.startswith("IS_") and name.endswith("_PATTERN_AVAILABLE"):
        core = name[len("IS_") : -len("_PATTERN_AVAILABLE")]
        return core.lower().replace("_", " ") + " pattern"
    return name.lower()


def format_raw_property_name(property_id: int, reported_name: str | None) -> str:
    """Return a single-line display name for a non-enum property id."""
    if isinstance(reported_name, str):
        name = reported_name.strip()
        if name:
            return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in name)
    return f"property_{property_id}"


def format_property_value(
    property_id: PropertyId | int, value: object, *, ascii_only: bool = False
) -> str | None:
    """Return the display value for a raw property value, or `None` to skip it.

    Enum property ids use standard formatting; other ids use safe formatting
    for primitives and sequences and skip opaque objects. When `ascii_only` is
    `True`, string values are escaped so the result is pure ASCII.
    """
    if not isinstance(property_id, PropertyId):
        return _format_raw_value(value, ascii_only=ascii_only)
    return _format_standard_value(property_id, value, ascii_only=ascii_only)


def _format_standard_value(
    property_id: PropertyId, value: object, *, ascii_only: bool
) -> str | None:
    if property_id in _ELEMENT_REF_PROPERTIES:
        return None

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

    return None


def _format_raw_value(value: object, *, ascii_only: bool) -> str | None:
    """Format a non-enum property value without calling repr on opaque objects."""
    if isinstance(value, (tuple, list)):
        return _format_raw_sequence(value, ascii_only=ascii_only)
    return _format_raw_scalar(value, ascii_only=ascii_only, skip_default=True)


def _format_raw_scalar(value: object, *, ascii_only: bool, skip_default: bool) -> str | None:
    if isinstance(value, bool):
        if skip_default and not value:
            return None
        return "True" if value else "False"
    if isinstance(value, str):
        if skip_default and not value:
            return None
        return ascii(value) if ascii_only else repr(value)
    if isinstance(value, int):
        if skip_default and value == 0:
            return None
        return str(value)
    if isinstance(value, float):
        if skip_default and value == 0.0:
            return None
        return repr(value)
    return None


def _format_raw_sequence(value: Sequence[object], *, ascii_only: bool) -> str | None:
    if not value:
        return None
    items: list[str] = []
    for item in value:
        if isinstance(item, (tuple, list)):
            formatted = _format_raw_sequence(item, ascii_only=ascii_only)
        else:
            formatted = _format_raw_scalar(item, ascii_only=ascii_only, skip_default=False)
        if formatted is None:
            return None
        items.append(formatted)
    if len(items) == 1:
        return f"({items[0]},)"
    return "(" + ", ".join(items) + ")"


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
        return None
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
#: (`LABELED_BY`) and element-array refs (`CONTROLLER_FOR`, ...).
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

#: Properties where `0` / `0.0` is a meaningful value that should be shown
#: rather than treated as the default. Int properties whose
#: `0` is a documented "none"/"default" sentinel (`FILL_TYPE`,
#: `LANDMARK_TYPE`, `HEADING_LEVEL`, `ORIENTATION`, `VISUAL_EFFECTS`,
#: `LIVE_SETTING`, `LEVEL`, `POSITION_IN_SET`, `SIZE_OF_SET`,
#: `ROTATION`, `FILL_COLOR`) are deliberately *not* included -- their zero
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
#: `format_property_value` can display `"HORIZONTAL"` instead of `"1"`.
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
    """Return formatted `(name, value)` pairs for an element's properties.

    Results are sorted by name. Pattern-availability properties are included
    only when `True`. Non-enum/custom properties use their reported names or a
    numeric fallback, with opaque values omitted. See
    `docs/decisions/property-details.md` for the discovery and formatting rules.
    """
    raw_properties = uia.get_raw_supported_properties(native_element)
    pairs: list[tuple[str, str]] = []
    for raw_id, reported_name in raw_properties:
        try:
            property_id = PropertyId(raw_id)
        except ValueError:
            value = uia.get_property_or_none(native_element, raw_id)
            formatted = format_property_value(raw_id, value, ascii_only=ascii_only)
            if formatted is not None:
                pairs.append((format_raw_property_name(raw_id, reported_name), formatted))
            continue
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
