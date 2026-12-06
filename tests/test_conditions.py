"""Unit tests for Criteria -> native condition building (with a fake Uia)."""

from __future__ import annotations

from typing import Any

from simple_uia.conditions import Criteria
from simple_uia.enums import ControlType, PropertyId


class FakeUia:
    """Records the conditions requested so we can assert on them."""

    def __init__(self) -> None:
        self.property_calls: list[tuple[PropertyId, object]] = []
        self.and_calls: list[list[Any]] = []
        self.true_calls = 0

    def property_condition(self, property_id: PropertyId, value: object) -> tuple[str, Any]:
        self.property_calls.append((property_id, value))
        return ("prop", (property_id, value))

    def and_conditions(self, conditions: list[Any]) -> Any:
        self.and_calls.append(conditions)
        if not conditions:
            self.true_calls += 1
            return ("true",)
        if len(conditions) == 1:
            return conditions[0]
        return ("and", conditions)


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
