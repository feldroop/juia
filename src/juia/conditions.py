"""Search constraints and their translation into native UIA conditions.

All match constraints are expressed as kwargs on :meth:`Locator.child
<juia.locator.Locator.child>` and combined with AND. Each kwarg maps to a UIA
property; the value type controls the match mode:

* A bare ``str`` is an **exact, case-sensitive** match (native
  ``CreatePropertyCondition``).
* :class:`Contains` is a **substring** match (native
  ``CreatePropertyConditionEx`` with ``PropertyConditionFlags.MATCH_SUBSTRING``,
  Windows 10 1809+).
* :class:`IgnoreCase` is a **case-insensitive exact** match (native
  ``IGNORE_CASE``).
* :class:`Matches` is a **regex** match (always a Python-side post-filter, since
  UIA has no native regex condition).
* ``bool`` / ``int`` properties accept a plain ``bool`` / ``int`` (native exact).

A :class:`Criteria` holds all the kwargs, builds the best native condition (to
narrow the query), and exposes the post-filter predicate for whatever cannot be
expressed natively (regex).
"""

import re
from dataclasses import dataclass, fields
from enum import Enum
from typing import TYPE_CHECKING, Protocol

from juia.enums import ControlType, PropertyConditionFlags, PropertyId

if TYPE_CHECKING:
    from juia._com.uia import NativeCondition


class ConditionBuilder(Protocol):
    """The subset of :class:`~juia._com.uia.Uia` used to build conditions."""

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

    Natively expressible via ``CreatePropertyConditionEx`` with
    ``PropertyConditionFlags.MATCH_SUBSTRING`` (Windows 10 1809+). When combined
    with ``ignore_case=True``, the ``IGNORE_CASE`` flag is added too.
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

    Natively expressible via ``CreatePropertyConditionEx`` with
    ``PropertyConditionFlags.IGNORE_CASE``.
    """

    value: str

    @property
    def flags(self) -> PropertyConditionFlags:
        return PropertyConditionFlags.IGNORE_CASE


@dataclass(frozen=True, slots=True)
class Matches:
    """Regex match for a string property.

    UIA has no native regex condition, so this is always a Python-side
    post-filter. Accepts a pattern string or a compiled :class:`re.Pattern`.
    """

    pattern: re.Pattern[str]

    def __init__(self, pattern: str | re.Pattern[str]) -> None:
        compiled = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern)
        object.__setattr__(self, "pattern", compiled)


#: The accepted value type for a matchable string property.
StringMatch = str | Contains | IgnoreCase | Matches


def string_matches(actual: str, expected: StringMatch) -> bool:
    """Compare a live string in Python using the locator matcher semantics."""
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
    properties accept a bare ``str`` (exact, native), :class:`Contains`
    (substring, native on 1809+), :class:`IgnoreCase` (case-insensitive exact,
    native), or :class:`Matches` (regex, post-filter). Boolean and integer
    properties accept plain values (native exact).
    """

    control_type: ControlType | None = None
    name: StringMatch | None = None
    automation_id: StringMatch | None = None
    class_name: str | None = None
    help_text: StringMatch | None = None
    aria_role: str | None = None
    is_enabled: bool | None = None
    is_offscreen: bool | None = None
    has_keyboard_focus: bool | None = None
    process_id: int | None = None
    native_window_handle: int | None = None
    found_index: int | None = None

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self})"

    def __str__(self) -> str:
        """The set constraints without the wrapper, e.g. ``control_type=BUTTON, name='OK'``.

        The shared readable form: what :class:`~juia.element.Element` and
        :class:`~juia.locator.Locator` reprs and the find-error messages show.
        """
        return ", ".join(
            f"{f.name}={self._repr_value(getattr(self, f.name))}"
            for f in fields(self)
            if getattr(self, f.name) is not None
        )

    @staticmethod
    def _repr_value(value: object) -> str:
        """Enum members by name (``BUTTON``), everything else by repr."""
        return value.name if isinstance(value, Enum) else repr(value)

    @property
    def is_empty(self) -> bool:
        """Whether no constraint is set (matches every element)."""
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

        :class:`Matches` (regex) is excluded -- it is post-filter only.
        """
        result: list[tuple[PropertyId, str | Contains | IgnoreCase]] = []
        for prop, value in self._string_constraints():
            if not isinstance(value, Matches):
                result.append((prop, value))
        # Plain-str-only string properties.
        for prop, value in (
            (PropertyId.CLASS_NAME, self.class_name),
            (PropertyId.ARIA_ROLE, self.aria_role),
        ):
            if value is not None:
                result.append((prop, value))
        return result

    def _string_constraints(self) -> list[tuple[PropertyId, StringMatch]]:
        """All non-None matchable string properties."""
        result: list[tuple[PropertyId, StringMatch]] = []
        for prop, value in (
            (PropertyId.NAME, self.name),
            (PropertyId.AUTOMATION_ID, self.automation_id),
            (PropertyId.HELP_TEXT, self.help_text),
        ):
            if value is not None:
                result.append((prop, value))
        return result

    def _string_condition(
        self, uia: ConditionBuilder, prop: PropertyId, value: str | Contains | IgnoreCase
    ) -> NativeCondition:
        """Build a native condition for one string property.

        * bare ``str`` -> exact (``CreatePropertyCondition``)
        * :class:`Contains` -> substring (``CreatePropertyConditionEx`` with
          ``MATCH_SUBSTRING``, + ``IGNORE_CASE`` if set)
        * :class:`IgnoreCase` -> case-insensitive exact (``CreatePropertyConditionEx``
          with ``IGNORE_CASE``)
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
            (PropertyId.HAS_KEYBOARD_FOCUS, self.has_keyboard_focus),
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
        """Apply Python-side post-filters (only :class:`Matches` needs this)."""
        for prop, value in self._string_constraints():
            if isinstance(value, Matches) and not string_matches(str(read(prop)), value):
                return False
        return True
