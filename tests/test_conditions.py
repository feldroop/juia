"""Unit tests for Criteria -> native condition building (with a fake Uia)."""

import re
from typing import TYPE_CHECKING

from tests._fakes import FakeUia

from juia.conditions import Contains, Criteria, IgnoreCase, Matches
from juia.enums import ControlType, PropertyConditionFlags, PropertyId

if TYPE_CHECKING:
    from collections.abc import Callable


def _reader(**props: object) -> Callable[[PropertyId], object]:
    """Build a PropertyReader over a dict of {PropertyId: value}."""

    def read(property_id: PropertyId) -> object:
        return props[str(property_id)]

    return read


# -- Empty criteria ----------------------------------------------------------


def test_empty_criteria_is_true_condition() -> None:
    uia = FakeUia()
    result = Criteria().to_native(uia)
    assert result == ("true",)
    assert uia.property_calls == []
    assert uia.property_ex_calls == []


# -- Exact string match (bare str, native) -----------------------------------


def test_bare_str_name_uses_property_condition() -> None:
    uia = FakeUia()
    result = Criteria(name="OK").to_native(uia)
    assert result == ("prop", (PropertyId.NAME, "OK"))
    assert uia.property_calls == [(PropertyId.NAME, "OK")]
    assert uia.property_ex_calls == []


def test_bare_str_with_ignore_case_uses_property_condition_ex() -> None:
    uia = FakeUia()
    result = Criteria(name=IgnoreCase("OK")).to_native(uia)
    assert result == ("propex", (PropertyId.NAME, "OK"), PropertyConditionFlags.IGNORE_CASE)
    assert uia.property_ex_calls == [(PropertyId.NAME, "OK", PropertyConditionFlags.IGNORE_CASE)]
    assert uia.property_calls == []


def test_framework_id_is_str_only() -> None:
    """framework_id accepts a bare str only; no mode objects."""
    uia = FakeUia()
    result = Criteria(framework_id="Win32").to_native(uia)
    assert result == ("prop", (PropertyId.FRAMEWORK_ID, "Win32"))
    assert uia.property_calls == [(PropertyId.FRAMEWORK_ID, "Win32")]
    assert uia.property_ex_calls == []


def test_automation_id_is_str_only() -> None:
    """automation_id is str-only."""
    uia = FakeUia()
    result = Criteria(automation_id="myid").to_native(uia)
    assert result == ("prop", (PropertyId.AUTOMATION_ID, "myid"))
    assert uia.property_calls == [(PropertyId.AUTOMATION_ID, "myid")]
    assert uia.property_ex_calls == []


def test_class_name_is_str_only() -> None:
    """class_name is str-only."""
    uia = FakeUia()
    result = Criteria(class_name="myclass").to_native(uia)
    assert result == ("prop", (PropertyId.CLASS_NAME, "myclass"))
    assert uia.property_calls == [(PropertyId.CLASS_NAME, "myclass")]
    assert uia.property_ex_calls == []


# -- Contains (native substring) ---------------------------------------------


def test_contains_uses_property_condition_ex_with_match_substring() -> None:
    uia = FakeUia()
    result = Criteria(name=Contains("foo")).to_native(uia)
    assert result == ("propex", (PropertyId.NAME, "foo"), PropertyConditionFlags.MATCH_SUBSTRING)
    assert uia.property_ex_calls == [
        (PropertyId.NAME, "foo", PropertyConditionFlags.MATCH_SUBSTRING)
    ]


def test_contains_with_ignore_case_combines_flags() -> None:
    uia = FakeUia()
    Criteria(name=Contains("foo", ignore_case=True)).to_native(uia)
    expected_flags = PropertyConditionFlags.MATCH_SUBSTRING | PropertyConditionFlags.IGNORE_CASE
    assert uia.property_ex_calls == [(PropertyId.NAME, "foo", expected_flags)]


# -- Matches (regex, post-filter) --------------------------------------------


def test_matches_accepts_str_and_pattern() -> None:
    assert isinstance(Matches("x").pattern, re.Pattern)
    compiled = re.compile("y")
    assert Matches(compiled).pattern is compiled


def test_matches_contributes_no_native_condition() -> None:
    uia = FakeUia()
    result = Criteria(name=Matches(r"foo-\d+")).to_native(uia)
    assert result == ("true",)
    assert uia.property_calls == []
    assert uia.property_ex_calls == []


def test_matches_needs_post_filter() -> None:
    criteria = Criteria(name=Matches(r"foo-\d+"))
    assert criteria.needs_post_filter is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "x foo-42 y"})) is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "foobar"})) is False


# -- Control type + bool + int (native exact) --------------------------------


def test_control_type_is_native() -> None:
    uia = FakeUia()
    result = Criteria(control_type=ControlType.BUTTON).to_native(uia)
    assert result == ("prop", (PropertyId.CONTROL_TYPE, int(ControlType.BUTTON)))
    assert (PropertyId.CONTROL_TYPE, int(ControlType.BUTTON)) in uia.property_calls


def test_bool_property_is_native() -> None:
    uia = FakeUia()
    result = Criteria(is_enabled=True).to_native(uia)
    assert result == ("prop", (PropertyId.IS_ENABLED, True))
    assert (PropertyId.IS_ENABLED, True) in uia.property_calls


def test_int_property_is_native() -> None:
    uia = FakeUia()
    result = Criteria(process_id=1234).to_native(uia)
    assert result == ("prop", (PropertyId.PROCESS_ID, 1234))
    assert (PropertyId.PROCESS_ID, 1234) in uia.property_calls


def test_native_window_handle_is_native() -> None:
    uia = FakeUia()
    result = Criteria(native_window_handle=12345).to_native(uia)
    assert result == ("prop", (PropertyId.NATIVE_WINDOW_HANDLE, 12345))
    assert (PropertyId.NATIVE_WINDOW_HANDLE, 12345) in uia.property_calls


def test_aria_role_is_str_only() -> None:
    """aria_role accepts a bare str only."""
    uia = FakeUia()
    result = Criteria(aria_role="button").to_native(uia)
    assert result == ("prop", (PropertyId.ARIA_ROLE, "button"))
    assert (PropertyId.ARIA_ROLE, "button") in uia.property_calls
    assert uia.property_ex_calls == []


def test_found_index_contributes_no_native_condition() -> None:
    uia = FakeUia()
    result = Criteria(found_index=2).to_native(uia)
    assert result == ("true",)
    assert uia.property_calls == []
    assert uia.property_ex_calls == []


def test_found_index_does_not_need_post_filter() -> None:
    assert Criteria(found_index=2).needs_post_filter is False


# -- Combined criteria --------------------------------------------------------


def test_multiple_native_criteria_combined_with_and() -> None:
    uia = FakeUia()
    criteria = Criteria(control_type=ControlType.BUTTON, name="OK")
    result = criteria.to_native(uia)
    assert result[0] == "and"
    assert (PropertyId.CONTROL_TYPE, int(ControlType.BUTTON)) in uia.property_calls
    assert (PropertyId.NAME, "OK") in uia.property_calls


def test_kwargs_only_never_need_post_filter() -> None:
    assert Criteria(name="OK").needs_post_filter is False
    assert Criteria(name=Contains("foo")).needs_post_filter is False
    assert Criteria(is_enabled=True).needs_post_filter is False
    assert Criteria().needs_post_filter is False


def test_matches_mixed_with_native_kwargs() -> None:
    """When Matches is mixed with native kwargs, native part narrows the query."""
    uia = FakeUia()
    criteria = Criteria(
        control_type=ControlType.WINDOW,
        name=Matches(r".*Edge"),
    )
    # control_type is native; name=Matches is not.
    result = criteria.to_native(uia)
    assert result == ("prop", (PropertyId.CONTROL_TYPE, int(ControlType.WINDOW)))
    assert criteria.needs_post_filter is True
    assert (PropertyId.CONTROL_TYPE, int(ControlType.WINDOW)) in uia.property_calls


def test_contains_mixed_with_matches() -> None:
    """Contains (native) + Matches (post-filter) on different properties."""
    uia = FakeUia()
    criteria = Criteria(
        help_text=Contains("Button"),
        name=Matches(r"Save"),
    )
    # help_text=Contains contributes a native condition.
    result = criteria.to_native(uia)
    assert result == (
        "propex",
        (PropertyId.HELP_TEXT, "Button"),
        PropertyConditionFlags.MATCH_SUBSTRING,
    )
    # name=Matches requires post-filtering.
    assert criteria.needs_post_filter is True
    assert criteria.matches(
        _reader(**{str(PropertyId.NAME): "Save me", str(PropertyId.HELP_TEXT): "x"})
    )


# -- String property coverage ------------------------------------------------


def test_string_properties_accept_bare_str() -> None:
    uia = FakeUia()
    criteria = Criteria(
        name="N",
        automation_id="A",
        class_name="C",
        help_text="H",
        framework_id="F",
    )
    criteria.to_native(uia)
    assert (PropertyId.NAME, "N") in uia.property_calls
    assert (PropertyId.AUTOMATION_ID, "A") in uia.property_calls
    assert (PropertyId.CLASS_NAME, "C") in uia.property_calls
    assert (PropertyId.HELP_TEXT, "H") in uia.property_calls
    assert (PropertyId.FRAMEWORK_ID, "F") in uia.property_calls


def test_name_and_help_text_accept_contains() -> None:
    uia = FakeUia()
    criteria = Criteria(
        name=Contains("N"),
        help_text=Contains("H"),
    )
    criteria.to_native(uia)
    props_in_ex = [call[0] for call in uia.property_ex_calls]
    assert PropertyId.NAME in props_in_ex
    assert PropertyId.HELP_TEXT in props_in_ex


def test_name_and_help_text_accept_ignore_case() -> None:
    uia = FakeUia()
    criteria = Criteria(
        name=IgnoreCase("N"),
        help_text=IgnoreCase("H"),
    )
    criteria.to_native(uia)
    for _prop, _value, flags in uia.property_ex_calls:
        assert flags == PropertyConditionFlags.IGNORE_CASE
    props_in_ex = [call[0] for call in uia.property_ex_calls]
    assert PropertyId.NAME in props_in_ex
    assert PropertyId.HELP_TEXT in props_in_ex


def test_name_and_help_text_accept_matches() -> None:
    criteria = Criteria(
        name=Matches("N"),
        help_text=Matches("H"),
    )
    assert criteria.needs_post_filter is True
