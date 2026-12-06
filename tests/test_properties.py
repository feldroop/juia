"""Unit tests for property formatting, discovery, and the ``details()`` dump.

The formatters are pure functions tested on hand-built values; the discovery
and ``details()`` tests use a fake ``Uia`` so no COM is involved.
"""

import pytest

from juia import ControlType, Element, PatternId, PropertyId
from juia.exceptions import PropertyNotSupportedError
from juia.properties import (
    collect_properties,
    format_property_name,
    format_property_value,
)
from tests._fakes import FakeUia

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
    assert format_property_value(PropertyId.IS_ENABLED, False) is None  # noqa: FBT003


def test_format_value_true_bool_returns_true() -> None:
    assert format_property_value(PropertyId.IS_ENABLED, True) == "True"  # noqa: FBT003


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


# -- collect_properties ------------------------------------------------------


class _PropsUia(FakeUia):
    """A FakeUia that returns canned supported-property lists."""

    def __init__(self, element: dict[object, object], supported: list[PropertyId]) -> None:
        super().__init__()
        self._element = element
        self._supported = supported

    def get_supported_properties(self, element: object) -> list[PropertyId]:  # noqa: ARG002
        return self._supported

    def get_property(self, element: object, property_id: PropertyId) -> object:  # noqa: ARG002
        return self._element.get(property_id)

    def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002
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
    # All values must be ASCII.
    for _, value in result:
        assert value.isascii()


# -- Element property discovery & details ------------------------------------


def test_get_property_delegates_to_uia() -> None:
    element: dict[object, object] = {PropertyId.NAME: "hello"}
    uia = _PropsUia(element, [PropertyId.NAME])
    el = Element(uia, element)
    assert el.properties.get(PropertyId.NAME) == "hello"


def test_supported_properties_delegates_to_uia() -> None:
    element: dict[object, object] = {}
    uia = _PropsUia(element, [PropertyId.NAME, PropertyId.AUTOMATION_ID])
    el = Element(uia, element)
    result = el.properties.supported()
    assert PropertyId.NAME in result
    assert PropertyId.AUTOMATION_ID in result


def test_supported_patterns_delegates_to_uia() -> None:
    class _PatternsUia(_PropsUia):
        def __init__(self, element: dict[object, object], patterns: list[PatternId]) -> None:
            super().__init__(element, [])
            self._patterns = patterns

        def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002
            return self._patterns

    element: dict[object, object] = {}
    uia = _PatternsUia(element, [PatternId.INVOKE, PatternId.VALUE])
    el = Element(uia, element)
    result = el.patterns.supported()
    assert PatternId.INVOKE in result
    assert PatternId.VALUE in result


def test_details_header_uses_control_type_name() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element(uia, element)
    details = el.details()
    assert details.startswith("Element (BUTTON)")


def test_details_header_unknown_for_no_control_type() -> None:
    element: dict[object, object] = {}
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    details = el.details()
    assert details.startswith("Element (UNKNOWN)")


def test_details_includes_property_lines() -> None:
    element: dict[object, object] = {
        PropertyId.NAME: "OK",
        PropertyId.IS_ENABLED: True,
        PropertyId.PROCESS_ID: 1234,
    }
    uia = _PropsUia(element, [PropertyId.NAME, PropertyId.IS_ENABLED, PropertyId.PROCESS_ID])
    el = Element(uia, element)
    details = el.details()
    assert "  name: 'OK'" in details
    assert "  is_enabled: True" in details
    assert "  process_id: 1234" in details


def test_details_includes_supported_patterns() -> None:
    class _PatternsUia(_PropsUia):
        def __init__(self, element: dict[object, object], patterns: list[PatternId]) -> None:
            super().__init__(element, [])
            self._patterns = patterns

        def get_supported_patterns(self, element: object) -> list[PatternId]:  # noqa: ARG002
            return self._patterns

    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    uia = _PatternsUia(element, [PatternId.INVOKE, PatternId.VALUE])
    el = Element(uia, element)
    details = el.details()
    assert "supported_patterns:" in details
    assert "invoke" in details
    assert "value" in details


def test_details_omits_patterns_line_when_none() -> None:
    element: dict[object, object] = {PropertyId.CONTROL_TYPE: int(ControlType.PANE)}
    uia = _PropsUia(element, [PropertyId.CONTROL_TYPE])
    el = Element(uia, element)
    details = el.details()
    assert "supported_patterns" not in details


# -- Raise-on-unsupported ----------------------------------------------------


def test_unsupported_newer_property_raises() -> None:
    """Accessing a newer (30100+) property that the element doesn't support raises."""
    element: dict[object, object] = {}  # no ARIA_ROLE key -> get_property_or_none returns None
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    with pytest.raises(PropertyNotSupportedError, match="ARIA_ROLE") as info:
        _ = el.properties.aria_role
    assert "Element" in str(info.value)


def test_unsupported_base_property_raises() -> None:
    """Accessing a base (30000-30026) property that the element doesn't support raises."""
    element: dict[object, object] = {}  # no NAME key -> get_property_or_none returns None
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    with pytest.raises(PropertyNotSupportedError, match="NAME"):
        _ = el.properties.name


def test_supported_newer_property_returns_value() -> None:
    """A supported newer property returns its value (no raise)."""
    element: dict[object, object] = {PropertyId.ARIA_ROLE: "button"}
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    assert el.properties.aria_role == "button"


def test_supported_base_property_returns_value() -> None:
    """A supported base property returns its value (no raise)."""
    element: dict[object, object] = {PropertyId.NAME: "OK"}
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    assert el.properties.name == "OK"


# -- Element shortcut properties delegate to self.properties ------------------


def test_element_shortcut_properties_delegate_to_properties() -> None:
    """The re-exposed properties on Element return the same as self.properties.*."""
    supported: list[PropertyId] = [
        PropertyId.NAME,
        PropertyId.AUTOMATION_ID,
        PropertyId.CLASS_NAME,
        PropertyId.HELP_TEXT,
        PropertyId.ARIA_ROLE,
        PropertyId.ARIA_PROPERTIES,
        PropertyId.CONTROL_TYPE,
        PropertyId.IS_ENABLED,
        PropertyId.IS_OFFSCREEN,
        PropertyId.HAS_KEYBOARD_FOCUS,
        PropertyId.PROCESS_ID,
        PropertyId.NATIVE_WINDOW_HANDLE,
        PropertyId.RUNTIME_ID,
        PropertyId.BOUNDING_RECTANGLE,
    ]
    element: dict[object, object] = {
        PropertyId.NAME: "OK",
        PropertyId.AUTOMATION_ID: "okBtn",
        PropertyId.CLASS_NAME: "Button",
        PropertyId.HELP_TEXT: "click me",
        PropertyId.ARIA_ROLE: "button",
        PropertyId.ARIA_PROPERTIES: "checked=true;disabled=false",
        PropertyId.CONTROL_TYPE: int(ControlType.BUTTON),
        PropertyId.IS_ENABLED: True,
        PropertyId.IS_OFFSCREEN: False,
        PropertyId.HAS_KEYBOARD_FOCUS: False,
        PropertyId.PROCESS_ID: 1234,
        PropertyId.NATIVE_WINDOW_HANDLE: 65548,
        PropertyId.RUNTIME_ID: (42, 65548),
        PropertyId.BOUNDING_RECTANGLE: (0.0, 0.0, 100.0, 50.0),
    }
    uia = _PropsUia(element, supported)
    el = Element(uia, element)
    assert el.name == el.properties.name == "OK"
    assert el.automation_id == el.properties.automation_id == "okBtn"
    assert el.class_name == el.properties.class_name == "Button"
    assert el.help_text == el.properties.help_text == "click me"
    assert el.aria_role == el.properties.aria_role == "button"
    assert el.aria_properties == el.properties.aria_properties == "checked=true;disabled=false"
    assert el.control_type == el.properties.control_type == ControlType.BUTTON
    assert el.is_enabled == el.properties.is_enabled is True
    assert el.is_offscreen == el.properties.is_offscreen is False
    assert el.has_keyboard_focus == el.properties.has_keyboard_focus is False
    assert el.process_id == el.properties.process_id == 1234
    assert el.native_window_handle == el.properties.native_window_handle == 65548
    assert el.runtime_id == el.properties.runtime_id == (42, 65548)
    assert el.bounding_rectangle == el.properties.bounding_rectangle


def test_element_shortcut_raises_when_unsupported() -> None:
    """The shortcut properties surface raises when the property is unsupported."""
    element: dict[object, object] = {}
    uia = _PropsUia(element, [])
    el = Element(uia, element)
    with pytest.raises(PropertyNotSupportedError):
        _ = el.name
    with pytest.raises(PropertyNotSupportedError):
        _ = el.aria_role
