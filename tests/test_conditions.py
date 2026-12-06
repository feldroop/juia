"""Unit tests for Criteria/matchers -> native condition building (with a fake Uia)."""

import re
from typing import TYPE_CHECKING

from simple_uia.conditions import Criteria, NameContains, NameIs, NameMatches
from simple_uia.enums import ControlType, PropertyId

if TYPE_CHECKING:
    from collections.abc import Callable


class FakeUia:
    """Records the conditions requested so we can assert on them."""

    def __init__(self) -> None:
        self.property_calls: list[tuple[PropertyId, object]] = []
        self.and_calls: list[list[object]] = []
        self.true_calls = 0

    def property_condition(self, property_id: PropertyId, value: object) -> tuple[str, object]:
        self.property_calls.append((property_id, value))
        return ("prop", (property_id, value))

    def and_conditions(self, conditions: list[object]) -> object:
        self.and_calls.append(conditions)
        if not conditions:
            self.true_calls += 1
            return ("true",)
        if len(conditions) == 1:
            return conditions[0]
        return ("and", conditions)


def _reader(**props: object) -> Callable[[PropertyId], object]:
    """Build a PropertyReader over a dict of {PropertyId: value}."""

    def read(property_id: PropertyId) -> object:
        return props[str(property_id)]

    return read


# -- kwargs (native-only) ----------------------------------------------------


def test_empty_criteria_is_true_condition() -> None:
    uia = FakeUia()
    result = Criteria().to_native(uia)
    assert result == ("true",)
    assert uia.property_calls == []


def test_single_criterion_no_and_wrapper() -> None:
    uia = FakeUia()
    result = Criteria(name="OK").to_native(uia)
    assert result == ("prop", (PropertyId.NAME, "OK"))


def test_multiple_criteria_combined_with_and() -> None:
    uia = FakeUia()
    criteria = Criteria(control_type=ControlType.BUTTON, automation_id="ok")
    result = criteria.to_native(uia)
    assert result[0] == "and"
    assert (PropertyId.CONTROL_TYPE, int(ControlType.BUTTON)) in uia.property_calls
    assert (PropertyId.AUTOMATION_ID, "ok") in uia.property_calls


def test_kwargs_never_need_post_filter() -> None:
    assert Criteria(name="OK").needs_post_filter is False
    assert Criteria().needs_post_filter is False


# -- NameIs (native matcher) -------------------------------------------------


def test_name_is_is_native() -> None:
    uia = FakeUia()
    criteria = Criteria(by=NameIs("OK"))
    assert criteria.to_native(uia) == ("prop", (PropertyId.NAME, "OK"))
    assert criteria.needs_post_filter is False


# -- NameContains (post-filter matcher) --------------------------------------


def test_name_contains_is_post_filtered() -> None:
    uia = FakeUia()
    criteria = Criteria(by=NameContains("foo"))
    # Contributes nothing to the native condition ...
    assert criteria.to_native(uia) == ("true",)
    assert uia.property_calls == []
    # ... but requires a post-filter.
    assert criteria.needs_post_filter is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "a foo b"})) is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "bar"})) is False


# -- NameMatches (post-filter matcher) ---------------------------------------


def test_name_matches_accepts_str_and_pattern() -> None:
    assert isinstance(NameMatches("x").pattern, re.Pattern)
    compiled = re.compile("y")
    assert NameMatches(compiled).pattern is compiled


def test_name_matches_is_post_filtered() -> None:
    uia = FakeUia()
    criteria = Criteria(by=NameMatches(r"foo-\d+"))
    assert criteria.to_native(uia) == ("true",)
    assert criteria.needs_post_filter is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "x foo-42 y"})) is True
    assert criteria.matches(_reader(**{str(PropertyId.NAME): "foobar"})) is False


# -- kwargs + by combined ----------------------------------------------------


def test_by_matcher_combines_with_native_kwargs() -> None:
    uia = FakeUia()
    criteria = Criteria(control_type=ControlType.WINDOW, by=NameContains("Edge"))
    # Only the natively-matchable control_type is in the condition.
    assert criteria.to_native(uia) == ("prop", (PropertyId.CONTROL_TYPE, int(ControlType.WINDOW)))
    assert criteria.needs_post_filter is True


def test_native_by_matcher_added_to_and() -> None:
    uia = FakeUia()
    criteria = Criteria(control_type=ControlType.BUTTON, by=NameIs("OK"))
    result = criteria.to_native(uia)
    assert result[0] == "and"
    assert (PropertyId.CONTROL_TYPE, int(ControlType.BUTTON)) in uia.property_calls
    assert (PropertyId.NAME, "OK") in uia.property_calls
    assert criteria.needs_post_filter is False
