"""Search constraints for element finders.

All match constraints are expressed as kwargs on `Locator.child` and combined
with AND. Each kwarg maps to a UIA property; the value type controls the match
mode:

* A bare `str` is an **exact, case-sensitive** match.
* `Contains` is a **substring** match; `ignore_case=True` makes it
  case-insensitive (Windows 10 1809+).
* `IgnoreCase` is a **case-insensitive exact** match.
* `Matches` is a **regex** match, applied as a Python-side post-filter.
* `bool` / `int` properties accept a plain `bool` / `int`, compared exactly.

A `Criteria` holds all the kwargs, narrows the query with the constraints that
can be expressed natively, and exposes the post-filter predicate for the rest.

See `docs/decisions/uia-conditions.md` for implementation notes.
"""

import re
from dataclasses import dataclass, fields
from enum import Enum
from typing import TYPE_CHECKING, Protocol

from juia.enums import ControlType, PropertyConditionFlags, PropertyId

if TYPE_CHECKING:
    from juia._com.uia import NativeCondition


class ConditionBuilder(Protocol):
    """Builds native UIA conditions from finder criteria."""

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition: ...

    def property_condition_ex(
        self, property_id: PropertyId, value: object, flags: PropertyConditionFlags
    ) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...


class PropertyReader(Protocol):
    """Reads a single property value from an element during post-filtering."""

    def __call__(self, property_id: PropertyId, /) -> object: ...


# -- String match modes ------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Contains:
    """Substring match for a string property.

    Matches when the property value contains `value`. Set `ignore_case=True`
    for a case-insensitive match. Native substring matching requires
    Windows 10 1809 or later.
    """

    value: str
    ignore_case: bool = False

    @property
    def flags(self) -> PropertyConditionFlags:
        flags = PropertyConditionFlags.MATCH_SUBSTRING
        if self.ignore_case:
            flags |= PropertyConditionFlags.IGNORE_CASE
        return flags


@dataclass(frozen=True, slots=True)
class IgnoreCase:
    """Case-insensitive exact match for a string property.

    Matches the whole property value regardless of letter case.
    """

    value: str

    @property
    def flags(self) -> PropertyConditionFlags:
        return PropertyConditionFlags.IGNORE_CASE


@dataclass(frozen=True, slots=True)
class Matches:
    """Regex match for a string property.

    The pattern is searched anywhere in the value. Accepts a pattern string or
    a compiled `re.Pattern`; always applied as a Python-side post-filter
    because UIA has no regex condition.
    """

    pattern: re.Pattern[str]

    def __init__(self, pattern: str | re.Pattern[str]) -> None:
        compiled = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern)
        object.__setattr__(self, "pattern", compiled)


#: The accepted value type for a matchable string property.
StringMatch = str | Contains | IgnoreCase | Matches


def string_matches(actual: str, expected: StringMatch) -> bool:
    """Return whether `actual` satisfies the string matcher `expected`.

    Uses the same matching semantics as the locator finder kwargs.
    """
    if isinstance(expected, str):
        return actual == expected
    if isinstance(expected, Contains):
        if expected.ignore_case:
            return expected.value.casefold() in actual.casefold()
        return expected.value in actual
    if isinstance(expected, IgnoreCase):
        return actual.casefold() == expected.value.casefold()
    return expected.pattern.search(actual) is not None


# -- Criteria: all kwargs combined -------------------------------------------


@dataclass(frozen=True, slots=True)
class Criteria:
    """The full constraint of a single find call.

    All fields come from the finder kwargs and are combined with AND. String
    properties accept a bare `str` (exact, case-sensitive), `Contains`
    (substring), `IgnoreCase` (case-insensitive exact), or `Matches` (regex
    post-filter). Boolean and integer properties accept plain values compared
    exactly.
    """

    control_type: ControlType | None = None
    name: StringMatch | None = None
    automation_id: StringMatch | None = None
    class_name: StringMatch | None = None
    help_text: StringMatch | None = None
    aria_role: StringMatch | None = None
    is_enabled: bool | None = None
    is_offscreen: bool | None = None
    process_id: int | None = None
    native_window_handle: int | None = None
    found_index: int | None = None

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self})"

    def __str__(self) -> str:
        """Return the set constraints without the wrapper.

        For example: `control_type=BUTTON, name='OK'`. This is the shared
        readable form shown by `juia.element.Element` and
        `juia.locator.Locator` reprs and by find-error messages.
        """
        return ", ".join(
            f"{f.name}={self._repr_value(getattr(self, f.name))}"
            for f in fields(self)
            if getattr(self, f.name) is not None
        )

    @staticmethod
    def _repr_value(value: object) -> str:
        """Enum members by name (`BUTTON`), everything else by repr."""
        return value.name if isinstance(value, Enum) else repr(value)

    @property
    def is_empty(self) -> bool:
        """Whether no constraint is set, so every element matches."""
        return all(getattr(self, f.name) is None for f in fields(self))

    def to_native(self, uia: ConditionBuilder) -> NativeCondition:
        """Build the combined native condition from all kwargs."""
        parts: list[NativeCondition] = []
        if self.control_type is not None:
            parts.append(uia.property_condition(PropertyId.CONTROL_TYPE, int(self.control_type)))
        for prop, value in self._native_string_constraints():
            parts.append(self._string_condition(uia, prop, value))
        for prop, value in self._bool_constraints():
            parts.append(uia.property_condition(prop, value))
        for prop, value in self._int_constraints():
            parts.append(uia.property_condition(prop, value))
        return uia.and_conditions(parts)

    def _native_string_constraints(self) -> list[tuple[PropertyId, str | Contains | IgnoreCase]]:
        """String properties that contribute a native condition.

        `Matches` (regex) is excluded -- it is post-filter only.
        """
        return [
            (prop, value)
            for prop, value in self._string_constraints()
            if not isinstance(value, Matches)
        ]

    def _string_constraints(self) -> list[tuple[PropertyId, StringMatch]]:
        """All non-None matchable string properties."""
        result: list[tuple[PropertyId, StringMatch]] = []
        for prop, value in (
            (PropertyId.NAME, self.name),
            (PropertyId.AUTOMATION_ID, self.automation_id),
            (PropertyId.CLASS_NAME, self.class_name),
            (PropertyId.HELP_TEXT, self.help_text),
            (PropertyId.ARIA_ROLE, self.aria_role),
        ):
            if value is not None:
                result.append((prop, value))
        return result

    def _string_condition(
        self, uia: ConditionBuilder, prop: PropertyId, value: str | Contains | IgnoreCase
    ) -> NativeCondition:
        """Build a native condition for one string property.

        * bare `str` -> exact (`CreatePropertyCondition`)
        * `Contains` -> substring (`CreatePropertyConditionEx` with
          `MATCH_SUBSTRING`, + `IGNORE_CASE` if set)
        * `IgnoreCase` -> case-insensitive exact (`CreatePropertyConditionEx`
          with `IGNORE_CASE`)
        """
        if isinstance(value, Contains):
            return uia.property_condition_ex(prop, value.value, value.flags)
        if isinstance(value, IgnoreCase):
            return uia.property_condition_ex(prop, value.value, value.flags)
        return uia.property_condition(prop, value)

    def _bool_constraints(self) -> list[tuple[PropertyId, bool]]:
        result: list[tuple[PropertyId, bool]] = []
        for prop, value in (
            (PropertyId.IS_ENABLED, self.is_enabled),
            (PropertyId.IS_OFFSCREEN, self.is_offscreen),
        ):
            if value is not None:
                result.append((prop, value))
        return result

    def _int_constraints(self) -> list[tuple[PropertyId, int]]:
        result: list[tuple[PropertyId, int]] = []
        for prop, value in (
            (PropertyId.PROCESS_ID, self.process_id),
            (PropertyId.NATIVE_WINDOW_HANDLE, self.native_window_handle),
        ):
            if value is not None:
                result.append((prop, value))
        return result

    @property
    def needs_post_filter(self) -> bool:
        """Whether any part of the criteria cannot be expressed natively."""
        return any(isinstance(value, Matches) for _, value in self._string_constraints())

    def matches(self, read: PropertyReader) -> bool:
        """Apply Python-side post-filters (only `Matches` needs this)."""
        for prop, value in self._string_constraints():
            if isinstance(value, Matches) and not string_matches(str(read(prop)), value):
                return False
        return True
