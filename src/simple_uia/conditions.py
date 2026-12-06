"""Search criteria and their translation into native UIA conditions.

Phase 1 exposes only keyword criteria. Composable ``By`` condition objects
(AND/OR/NOT) are deferred to a later phase.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from simple_uia._com.uia import NativeCondition
from simple_uia.enums import ControlType, PropertyId


class ConditionBuilder(Protocol):
    """The subset of :class:`~simple_uia._com.uia.Uia` used to build conditions."""

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...


@dataclass(frozen=True, slots=True)
class Criteria:
    """A set of property matchers combined with AND.

    A ``None`` field means "do not constrain this property".
    """

    control_type: ControlType | None = None
    name: str | None = None
    automation_id: str | None = None
    class_name: str | None = None

    def to_native(self, uia: ConditionBuilder) -> NativeCondition:
        """Build the equivalent native UIA condition."""
        parts: list[NativeCondition] = []
        if self.control_type is not None:
            parts.append(uia.property_condition(PropertyId.CONTROL_TYPE, int(self.control_type)))
        if self.name is not None:
            parts.append(uia.property_condition(PropertyId.NAME, self.name))
        if self.automation_id is not None:
            parts.append(uia.property_condition(PropertyId.AUTOMATION_ID, self.automation_id))
        if self.class_name is not None:
            parts.append(uia.property_condition(PropertyId.CLASS_NAME, self.class_name))
        return uia.and_conditions(parts)
