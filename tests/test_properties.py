"""Unit tests for property formatting, discovery, and the `details()` dump.

The formatters are pure functions tested on hand-built values; the discovery
and `details()` tests use a fake `Uia` so no COM is involved.
"""

from typing import TYPE_CHECKING

import pytest

from juia import (
    Button,
    ControlType,
    Element,
    LegacyIAccessiblePropertyId,
    PatternId,
    PropertyId,
)
from juia._properties import (
    collect_properties,
    format_property_name,
    format_property_value,
    format_raw_property_name,
)
from juia.enums import (
    AnnotationType,
    FillType,
    HeadingLevel,
    LandmarkType,
    LiveSetting,
    OrientationType,
    VisualEffects,
)
from juia.exceptions import PropertyNotSupportedError
from juia.geometry import Point, Rectangle
from tests._fakes import FakeUia

if TYPE_CHECKING:
    from collections.abc import Sequence

# -- format_property_name ----------------------------------------------------


def test_format_property_name_lowercases_member_name() -> None:
    assert format_property_name(PropertyId.IS_ENABLED) == "is_enabled"
    assert format_property_name(PropertyId.AUTOMATION_ID) == "automation_id"
    assert format_property_name(PropertyId.RUNTIME_ID) == "runtime_id"


def test_format_pattern_availability_name() -> None:
    # IS_INVOKE_PATTERN_AVAILABLE -> "invoke pattern"
    assert format_property_name(PropertyId.IS_INVOKE_PATTERN_AVAILABLE) == "invoke pattern"
    assert format_property_name(PropertyId.IS_VALUE_PATTERN_AVAILABLE) == "value pattern"
    assert (
        format_property_name(PropertyId.IS_LEGACY_IACCESSIBLE_PATTERN_AVAILABLE)
        == "legacy iaccessible pattern"
    )


# -- format_raw_property_name ------------------------------------------------


def test_format_raw_property_name_uses_reported_name() -> None:
    assert format_raw_property_name(30199, "CustomProperty") == "CustomProperty"


def test_format_raw_property_name_escapes_control_chars() -> None:
    assert format_raw_property_name(30199, "Custom\nName") == "Custom\\nName"


def test_format_raw_property_name_falls_back_to_id() -> None:
    assert format_raw_property_name(30199, None) == "property_30199"
    assert format_raw_property_name(30199, "  ") == "property_30199"


# -- format_property_value ---------------------------------------------------


def test_format_value_none_returns_none() -> None:
    assert format_property_value(PropertyId.NAME, None) is None


def test_format_value_empty_string_returns_none() -> None:
    assert format_property_value(PropertyId.NAME, "") is None


def test_format_value_nonempty_string_returns_repr() -> None:
    assert format_property_value(PropertyId.NAME, "OK") == "'OK'"


def test_format_value_string_ascii_only_escapes() -> None:
    result = format_property_value(PropertyId.NAME, "Caf\u00e9", ascii_only=True)
    assert result is not None
    assert "\\xe9" in result
    assert result.isascii()


def test_format_value_false_bool_returns_none() -> None:
    assert format_property_value(PropertyId.IS_ENABLED, False) is None  # noqa: FBT003 - boolean value under test


def test_format_value_true_bool_returns_true() -> None:
    assert format_property_value(PropertyId.IS_ENABLED, True) == "True"  # noqa: FBT003 - boolean value under test


def test_format_value_int_zero_skipped_for_non_meaningful() -> None:
    # ORIENTATION 0 is the default (OrientationType_None).
    assert format_property_value(PropertyId.ORIENTATION, 0) is None


def test_format_value_int_zero_kept_for_meaningful() -> None:
    # PROCESS_ID 0 is meaningful (the desktop/root).
    assert format_property_value(PropertyId.PROCESS_ID, 0) == "0"
    assert format_property_value(PropertyId.NATIVE_WINDOW_HANDLE, 0) == "0x0"


def test_format_value_native_window_handle_as_hex() -> None:
    assert format_property_value(PropertyId.NATIVE_WINDOW_HANDLE, 65548) == "0x1000c"


def test_format_value_int_nonzero() -> None:
    assert format_property_value(PropertyId.PROCESS_ID, 1234) == "1234"


def test_format_value_bounding_rectangle() -> None:
    val = format_property_value(PropertyId.BOUNDING_RECTANGLE, (0.0, 0.0, 100.0, 50.0))
    assert val == "(0.0, 0.0, 100.0, 50.0)"


def test_format_value_runtime_id() -> None:
    val = format_property_value(PropertyId.RUNTIME_ID, (42, 65548))
    assert val == "(42, 65548)"


def test_format_value_empty_tuple_returns_none() -> None:
    assert format_property_value(PropertyId.RUNTIME_ID, ()) is None


def test_format_value_element_ref_property_skipped() -> None:
    # Element-reference properties return opaque COM pointers; skip them.
    assert format_property_value(PropertyId.LABELED_BY, object()) is None
    assert format_property_value(PropertyId.CONTROLLER_FOR, object()) is None
    assert format_property_value(PropertyId.DESCRIBED_BY, object()) is None
    assert format_property_value(PropertyId.FLOWS_TO, object()) is None
    assert format_property_value(PropertyId.FLOWS_FROM, object()) is None
    assert format_property_value(PropertyId.ANNOTATION_OBJECTS, object()) is None


def test_format_value_float_zero_skipped() -> None:
    assert format_property_value(PropertyId.ROTATION, 0.0) is None


def test_format_value_float_nonzero() -> None:
    assert format_property_value(PropertyId.ROTATION, 45.5) == "45.5"


class _UnsafeRepr:
    def __repr__(self) -> str:
        raise AssertionError("repr must not be called")


def test_format_standard_value_opaque_is_skipped() -> None:
    assert format_property_value(PropertyId.NAME, _UnsafeRepr()) is None


def test_format_raw_value_primitives() -> None:
    assert format_property_value(30199, "custom") == "'custom'"
    assert format_property_value(30199, 42) == "42"
    assert format_property_value(30199, 1.5) == "1.5"
    assert format_property_value(30199, True) == "True"  # noqa: FBT003 - boolean value under test


def test_format_raw_value_skips_defaults() -> None:
    assert format_property_value(30199, None) is None
    assert format_property_value(30199, "") is None
    assert format_property_value(30199, 0) is None
    assert format_property_value(30199, 0.0) is None
    assert format_property_value(30199, False) is None  # noqa: FBT003 - boolean value under test


def test_format_raw_value_skips_opaque_objects() -> None:
    assert format_property_value(30199, _UnsafeRepr()) is None
    assert format_property_value(30199, (_UnsafeRepr(),)) is None


def test_format_raw_value_sequences() -> None:
    assert format_property_value(30199, (1, 0, "x", True, False)) == "(1, 0, 'x', True, False)"
    assert format_property_value(30199, ("solo",)) == "('solo',)"
    assert format_property_value(30199, ()) is None


# -- collect_properties ------------------------------------------------------


class _PropsUia(FakeUia):
    """A FakeUia that returns canned supported-property lists."""

    def __init__(
        self,
        element: dict[object, object],
        supported: Sequence[PropertyId | int],
        *,
        names: dict[int, str | None] | None = None,
    ) -> None:
        super().__init__()
        self._element = element
        self._supported = supported
        self._names = names or {}

    def get_supported_properties(self, element: object) -> list[PropertyId]:  # noqa: ARG002 - required by Uia Protocol
        return [pid for pid in self._supported if isinstance(pid, PropertyId)]

    def get_raw_supported_properties(self, element: object) -> list[tuple[int, str | None]]:  # noqa: ARG002 - required by Uia Protocol
        return [(int(pid), self._names.get(int(pid))) for pid in self._supported]

    def get_property(self, element: object, property_id: PropertyId | int) -> object:
        if isinstance(element, dict):
            return element.get(property_id)
        return self._element.get(property_id)

    def get_property_or_none(self, element: object, property_id: PropertyId | int) -> object | None:
        return self.get_property(element, property_id)

    def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002 - required by Uia Protocol
        return []


def test_collect_properties_returns_formatted_pairs() -> None:
    element: dict[object, object] = {
        PropertyId.NAME: "OK",
        PropertyId.IS_ENABLED: True,
        PropertyId.PROCESS_ID: 1234,
        PropertyId.IS_OFFSCREEN: False,  # should be skipped
        PropertyId.HELP_TEXT: "",  # should be skipped
    }
    uia = _PropsUia(
        element,
        [
            PropertyId.NAME,
            PropertyId.IS_ENABLED,
            PropertyId.PROCESS_ID,
            PropertyId.IS_OFFSCREEN,
            PropertyId.HELP_TEXT,
        ],
    )
    result = collect_properties(uia, object())
    names = [name for name, _ in result]
    assert "name" in names
    assert "is_enabled" in names
    assert "process_id" in names
    assert "is_offscreen" not in names  # False -> skipped
    assert "help_text" not in names  # empty -> skipped


def test_collect_properties_sorted_by_name() -> None:
    element: dict[object, object] = {
        PropertyId.NAME: "X",
        PropertyId.FRAMEWORK_ID: "Win32",
        PropertyId.CLASS_NAME: "Btn",
    }
    uia = _PropsUia(element, [PropertyId.NAME, PropertyId.FRAMEWORK_ID, PropertyId.CLASS_NAME])
    result = collect_properties(uia, object())
    names = [name for name, _ in result]
    assert names == sorted(names)


def test_collect_properties_ascii_only_escapes() -> None:
    element: dict[object, object] = {PropertyId.NAME: "Caf\u00e9"}
    uia = _PropsUia(element, [PropertyId.NAME])
    result = collect_properties(uia, object(), ascii_only=True)
    for _, value in result:
        assert value.isascii()


def test_collect_properties_includes_non_enum_properties() -> None:
    custom_id = 30199
    legacy_id = 30092
    element: dict[object, object] = {
        PropertyId.NAME: "OK",
        legacy_id: "Close",
        custom_id: "custom",
    }
    uia = _PropsUia(
        element,
        [PropertyId.NAME, legacy_id, custom_id],
        names={legacy_id: "LegacyIAccessiblePattern.Name"},
    )
    result = collect_properties(uia, object())
    assert result == (
        ("LegacyIAccessiblePattern.Name", "'Close'"),
        ("name", "'OK'"),
        ("property_30199", "'custom'"),
    )


def test_collect_properties_skips_opaque_non_enum_values() -> None:
    custom_id = 30199
    element: dict[object, object] = {custom_id: _UnsafeRepr()}
    uia = _PropsUia(element, [custom_id], names={custom_id: "CustomProperty"})
    assert collect_properties(uia, object()) == ()


# -- Element property discovery & details ------------------------------------


def test_get_property_delegates_to_uia() -> None:
    element: dict[object, object] = {PropertyId.NAME: "hello"}
    uia = _PropsUia(element, [PropertyId.NAME])
    el = Element._from_native(uia, element)
    assert el.get_property(PropertyId.NAME) == "hello"


def test_supported_properties_delegates_to_uia() -> None:
    element: dict[object, object] = {}
    uia = _PropsUia(element, [PropertyId.NAME, PropertyId.AUTOMATION_ID])
    el = Element._from_native(uia, element)
    result = el.supported_properties()
    assert PropertyId.NAME in result
    assert PropertyId.AUTOMATION_ID in result


def test_supported_patterns_delegates_to_uia() -> None:
    class _PatternsUia(_PropsUia):
        def __init__(self, element: dict[object, object], patterns: list[PatternId]) -> None:
            super().__init__(element, [])
            self._patterns = patterns

        def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002 - required by Uia Protocol
            return self._patterns

    element: dict[object, object] = {}
    uia = _PatternsUia(element, [PatternId.INVOKE, PatternId.VALUE])
    el = Element._from_native(uia, element)
    result = el.patterns.supported()
    assert PatternId.INVOKE in result
    assert PatternId.VALUE in result


def test_details_header_uses_control_type_name() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element._from_native(uia, element)
    details = el.details()
    assert details.startswith("Element (BUTTON)")


def test_details_header_unknown_for_no_control_type() -> None:
    element: dict[object, object] = {}
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    details = el.details()
    assert details.startswith("Element (UNKNOWN)")


def test_details_header_unknown_for_unknown_control_type() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: 999999}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element._from_native(uia, element)
    details = el.details()
    assert details.startswith("Element (UNKNOWN)")


def test_control_type_raises_for_unknown_control_type() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: 999999}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element._from_native(uia, element)
    with pytest.raises(ValueError, match="999999"):
        _ = el.control_type


def test_details_includes_property_lines() -> None:
    element: dict[object, object] = {
        PropertyId.NAME: "OK",
        PropertyId.IS_ENABLED: True,
        PropertyId.PROCESS_ID: 1234,
    }
    uia = _PropsUia(element, [PropertyId.NAME, PropertyId.IS_ENABLED, PropertyId.PROCESS_ID])
    el = Element._from_native(uia, element)
    details = el.details()
    assert "  name: 'OK'" in details
    assert "  is_enabled: True" in details
    assert "  process_id: 1234" in details


def test_details_includes_supported_patterns() -> None:
    class _PatternsUia(_PropsUia):
        def __init__(self, element: dict[object, object], patterns: list[PatternId]) -> None:
            super().__init__(element, [])
            self._patterns = patterns

        def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002 - required by Uia Protocol
            return self._patterns

    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    uia = _PatternsUia(element, [PatternId.INVOKE, PatternId.VALUE])
    el = Element._from_native(uia, element)
    details = el.details()
    assert "supported_patterns:" in details
    assert "invoke" in details
    assert "value" in details


def test_details_omits_patterns_line_when_none() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.PANE)}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element._from_native(uia, element)
    details = el.details()
    assert "supported_patterns" not in details


def test_details_includes_non_enum_properties() -> None:
    legacy_id = 30092
    element: dict[object, object] = {
        PropertyId.CONTROL_TYPE: int(ControlType.BUTTON),
        legacy_id: "Close",
    }
    uia = _PropsUia(
        element,
        [PropertyId.CONTROL_TYPE, legacy_id],
        names={legacy_id: "LegacyIAccessiblePattern.Name"},
    )
    el = Element._from_native(uia, element)
    details = el.details()
    assert "  LegacyIAccessiblePattern.Name: 'Close'" in details


# -- Raise-on-unsupported ----------------------------------------------------


def test_unsupported_newer_property_raises() -> None:
    """Accessing a newer (30100+) property that the element doesn't support raises."""
    element: dict[object, object] = {}  # no ARIA_ROLE key -> get_property_or_none returns None
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    with pytest.raises(PropertyNotSupportedError, match="ARIA_ROLE") as info:
        _ = el.aria_role
    assert "Element" in str(info.value)


def test_unsupported_base_property_raises() -> None:
    """Accessing a base (30000-30026) property that the element doesn't support raises."""
    element: dict[object, object] = {}  # no NAME key -> get_property_or_none returns None
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    with pytest.raises(PropertyNotSupportedError, match="NAME"):
        _ = el.name


def test_supported_newer_property_returns_value() -> None:
    """A supported newer property returns its value (no raise)."""
    element: dict[object, object] = {PropertyId.ARIA_ROLE: "button"}
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    assert el.aria_role == "button"


def test_supported_base_property_returns_value() -> None:
    """A supported base property returns its value (no raise)."""
    element: dict[object, object] = {PropertyId.NAME: "OK"}
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    assert el.name == "OK"


# -- Element property surface -------------------------------------------------


def test_element_has_no_public_properties_object() -> None:
    """Properties are read directly from Element; no `element.properties` escape."""
    element: dict[object, object] = {}
    el = Element._from_native(_PropsUia(element, []), element)
    assert not hasattr(el, "properties")


def test_element_properties_return_typed_values() -> None:
    """All typed property accessors live directly on Element."""
    supported: list[PropertyId] = [
        PropertyId.RUNTIME_ID,
        PropertyId.BOUNDING_RECTANGLE,
        PropertyId.PROCESS_ID,
        PropertyId.CONTROL_TYPE,
        PropertyId.LOCALIZED_CONTROL_TYPE,
        PropertyId.NAME,
        PropertyId.ACCELERATOR_KEY,
        PropertyId.ACCESS_KEY,
        PropertyId.HAS_KEYBOARD_FOCUS,
        PropertyId.IS_KEYBOARD_FOCUSABLE,
        PropertyId.IS_ENABLED,
        PropertyId.AUTOMATION_ID,
        PropertyId.CLASS_NAME,
        PropertyId.HELP_TEXT,
        PropertyId.CULTURE,
        PropertyId.IS_CONTROL_ELEMENT,
        PropertyId.IS_CONTENT_ELEMENT,
        PropertyId.IS_PASSWORD,
        PropertyId.NATIVE_WINDOW_HANDLE,
        PropertyId.ITEM_TYPE,
        PropertyId.IS_OFFSCREEN,
        PropertyId.ORIENTATION,
        PropertyId.FRAMEWORK_ID,
        PropertyId.IS_REQUIRED_FOR_FORM,
        PropertyId.ITEM_STATUS,
        PropertyId.ARIA_ROLE,
        PropertyId.ARIA_PROPERTIES,
        PropertyId.IS_DATA_VALID_FOR_FORM,
        PropertyId.PROVIDER_DESCRIPTION,
        PropertyId.OPTIMIZE_FOR_VISUAL_CONTENT,
        PropertyId.IS_PERIPHERAL,
        PropertyId.POSITION_IN_SET,
        PropertyId.SIZE_OF_SET,
        PropertyId.LEVEL,
        PropertyId.ANNOTATION_TYPES,
        PropertyId.LANDMARK_TYPE,
        PropertyId.LOCALIZED_LANDMARK_TYPE,
        PropertyId.FULL_DESCRIPTION,
        PropertyId.FILL_COLOR,
        PropertyId.OUTLINE_COLOR,
        PropertyId.FILL_TYPE,
        PropertyId.VISUAL_EFFECTS,
        PropertyId.OUTLINE_THICKNESS,
        PropertyId.CENTER_POINT,
        PropertyId.ROTATION,
        PropertyId.SIZE,
        PropertyId.LIVE_SETTING,
        PropertyId.HEADING_LEVEL,
        PropertyId.IS_DIALOG,
    ]
    element: dict[object, object] = {
        PropertyId.RUNTIME_ID: (42, 65548),
        PropertyId.BOUNDING_RECTANGLE: (0.0, 0.0, 100.0, 50.0),
        PropertyId.PROCESS_ID: 1234,
        PropertyId.CONTROL_TYPE: int(ControlType.BUTTON),
        PropertyId.LOCALIZED_CONTROL_TYPE: "button",
        PropertyId.NAME: "OK",
        PropertyId.ACCELERATOR_KEY: "Ctrl+O",
        PropertyId.ACCESS_KEY: "O",
        PropertyId.HAS_KEYBOARD_FOCUS: False,
        PropertyId.IS_KEYBOARD_FOCUSABLE: True,
        PropertyId.IS_ENABLED: True,
        PropertyId.AUTOMATION_ID: "okBtn",
        PropertyId.CLASS_NAME: "Button",
        PropertyId.HELP_TEXT: "click me",
        PropertyId.CULTURE: 1033,
        PropertyId.IS_CONTROL_ELEMENT: True,
        PropertyId.IS_CONTENT_ELEMENT: True,
        PropertyId.IS_PASSWORD: False,
        PropertyId.NATIVE_WINDOW_HANDLE: 65548,
        PropertyId.ITEM_TYPE: "Button",
        PropertyId.IS_OFFSCREEN: False,
        PropertyId.ORIENTATION: int(OrientationType.HORIZONTAL),
        PropertyId.FRAMEWORK_ID: "Win32",
        PropertyId.IS_REQUIRED_FOR_FORM: False,
        PropertyId.ITEM_STATUS: "Ready",
        PropertyId.ARIA_ROLE: "button",
        PropertyId.ARIA_PROPERTIES: "checked=true;disabled=false",
        PropertyId.IS_DATA_VALID_FOR_FORM: True,
        PropertyId.PROVIDER_DESCRIPTION: "provider",
        PropertyId.OPTIMIZE_FOR_VISUAL_CONTENT: False,
        PropertyId.IS_PERIPHERAL: False,
        PropertyId.POSITION_IN_SET: 1,
        PropertyId.SIZE_OF_SET: 3,
        PropertyId.LEVEL: 2,
        PropertyId.ANNOTATION_TYPES: (int(AnnotationType.COMMENT),),
        PropertyId.LANDMARK_TYPE: int(LandmarkType.MAIN),
        PropertyId.LOCALIZED_LANDMARK_TYPE: "main",
        PropertyId.FULL_DESCRIPTION: "full description",
        PropertyId.FILL_COLOR: 255,
        PropertyId.OUTLINE_COLOR: (255,),
        PropertyId.FILL_TYPE: int(FillType.COLOR),
        PropertyId.VISUAL_EFFECTS: int(VisualEffects.SHADOW),
        PropertyId.OUTLINE_THICKNESS: (1.5,),
        PropertyId.CENTER_POINT: (10, 20),
        PropertyId.ROTATION: 45.5,
        PropertyId.SIZE: (100.0, 50.0),
        PropertyId.LIVE_SETTING: int(LiveSetting.POLITE),
        PropertyId.HEADING_LEVEL: int(HeadingLevel.LEVEL2),
        PropertyId.IS_DIALOG: True,
    }
    uia = _PropsUia(element, supported)
    el = Element._from_native(uia, element)
    assert el.runtime_id == (42, 65548)
    assert el.bounding_rectangle == Rectangle(0.0, 0.0, 100.0, 50.0)
    assert el.process_id == 1234
    assert el.control_type is ControlType.BUTTON
    assert el.localized_control_type == "button"
    assert el.name == "OK"
    assert el.accelerator_key == "Ctrl+O"
    assert el.access_key == "O"
    assert el.has_keyboard_focus is False
    assert el.is_keyboard_focusable is True
    assert el.is_enabled is True
    assert el.automation_id == "okBtn"
    assert el.class_name == "Button"
    assert el.help_text == "click me"
    assert el.culture == 1033
    assert el.is_control_element is True
    assert el.is_content_element is True
    assert el.is_password is False
    assert el.native_window_handle == 65548
    assert el.item_type == "Button"
    assert el.is_offscreen is False
    assert el.orientation is OrientationType.HORIZONTAL
    assert el.framework_id == "Win32"
    assert el.is_required_for_form is False
    assert el.item_status == "Ready"
    assert el.aria_role == "button"
    assert el.aria_properties == "checked=true;disabled=false"
    assert el.is_data_valid_for_form is True
    assert el.provider_description == "provider"
    assert el.optimize_for_visual_content is False
    assert el.is_peripheral is False
    assert el.position_in_set == 1
    assert el.size_of_set == 3
    assert el.level == 2
    assert el.annotation_types == (AnnotationType.COMMENT,)
    assert el.landmark_type is LandmarkType.MAIN
    assert el.localized_landmark_type == "main"
    assert el.full_description == "full description"
    assert el.fill_color == 255
    assert el.outline_color == (255,)
    assert el.fill_type is FillType.COLOR
    assert el.visual_effects is VisualEffects.SHADOW
    assert el.outline_thickness == (1.5,)
    assert el.center_point == Point(10, 20)
    assert el.rotation == 45.5
    assert el.size == (100.0, 50.0)
    assert el.live_setting is LiveSetting.POLITE
    assert el.heading_level is HeadingLevel.LEVEL2
    assert el.is_dialog is True


def test_element_property_raises_when_unsupported() -> None:
    """The property accessors on Element raise when the property is unsupported."""
    element: dict[object, object] = {}
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)
    with pytest.raises(PropertyNotSupportedError):
        _ = el.name
    with pytest.raises(PropertyNotSupportedError):
        _ = el.aria_role


# -- Element-reference properties --------------------------------------------


def test_labeled_by_wraps_typed_element() -> None:
    label: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    element: dict[object, object] = {PropertyId.LABELED_BY: label}
    uia = _PropsUia(element, [PropertyId.LABELED_BY])
    el = Element._from_native(uia, element)

    result = el.labeled_by

    assert isinstance(result, Button)
    assert result is not None
    assert result._native_element is label


def test_labeled_by_returns_none_when_null() -> None:
    element: dict[object, object] = {PropertyId.LABELED_BY: None}
    uia = _PropsUia(element, [PropertyId.LABELED_BY])
    el = Element._from_native(uia, element)

    assert el.labeled_by is None


@pytest.mark.parametrize(
    ("attribute", "property_id"),
    [
        ("controller_for", PropertyId.CONTROLLER_FOR),
        ("described_by", PropertyId.DESCRIBED_BY),
        ("flows_to", PropertyId.FLOWS_TO),
        ("flows_from", PropertyId.FLOWS_FROM),
    ],
)
def test_element_array_properties_wrap_elements(attribute: str, property_id: PropertyId) -> None:
    first: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    second: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.TEXT)}
    element: dict[object, object] = {property_id: [first, second]}
    uia = _PropsUia(element, [property_id])
    el = Element._from_native(uia, element)

    result = getattr(el, attribute)

    assert len(result) == 2
    assert isinstance(result[0], Button)
    assert result[0]._native_element is first
    assert type(result[1]) is Element
    assert result[1]._native_element is second


@pytest.mark.parametrize(
    "attribute",
    ["labeled_by", "controller_for", "described_by", "flows_to", "flows_from"],
)
def test_element_reference_property_raises_when_unsupported(attribute: str) -> None:
    element: dict[object, object] = {}
    uia = _PropsUia(element, [])
    el = Element._from_native(uia, element)

    with pytest.raises(PropertyNotSupportedError):
        getattr(el, attribute)


# -- LegacyIAccessible property ids -------------------------------------------


def test_legacy_iaccessible_property_ids_cover_the_standard_range() -> None:
    assert [int(pid) for pid in LegacyIAccessiblePropertyId] == list(range(30091, 30101))


def test_legacy_iaccessible_property_id_works_with_get_property() -> None:
    element: dict[object, object] = {LegacyIAccessiblePropertyId.NAME: "Close"}
    uia = _PropsUia(element, [LegacyIAccessiblePropertyId.NAME])
    el = Element._from_native(uia, element)

    assert el.get_property(LegacyIAccessiblePropertyId.NAME) == "Close"
    assert el.supported_properties() == []
    assert el.raw_supported_properties() == [int(LegacyIAccessiblePropertyId.NAME)]


# -- Custom property ids ------------------------------------------------------


class _CustomPropsUia(_PropsUia):
    def __init__(
        self,
        element: dict[object, object],
        supported: list[PropertyId],
        raw_properties: list[tuple[int, str | None]],
    ) -> None:
        super().__init__(element, supported)
        self._raw_properties = raw_properties

    def get_raw_supported_properties(self, element: object) -> list[tuple[int, str | None]]:  # noqa: ARG002 - required by Uia Protocol
        return self._raw_properties


def test_raw_supported_properties_includes_custom_ids() -> None:
    custom_id = 30199
    element: dict[object, object] = {PropertyId.NAME: "hello", custom_id: "custom"}
    uia = _CustomPropsUia(
        element,
        [PropertyId.NAME],
        [(int(PropertyId.NAME), "Name"), (custom_id, "CustomProperty")],
    )
    el = Element._from_native(uia, element)

    assert el.supported_properties() == [PropertyId.NAME]
    assert el.raw_supported_properties() == [int(PropertyId.NAME), custom_id]
    assert el.get_property(custom_id) == "custom"
