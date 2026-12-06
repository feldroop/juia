"""Search constraints and their translation into native UIA conditions.

There are two, deliberately disjoint ways to constrain a search:

* **kwargs** on the finders (``name=``, ``automation_id=``, ``class_name=``)
  are the *native-only* fast path. They only ever produce exact-match UIA
  conditions, so a kwargs-only search is fully evaluated by UIA.
* **``refine=``** takes a :class:`Match` object, which is a *Python-side post-filter*
  applied to the elements UIA returns. Use it for what UIA cannot express
  natively (e.g. :class:`NameContains` substring, :class:`NameMatches` regex).

A :class:`Criteria` combines the kwargs and the optional ``refine`` matcher with AND.
It exposes the best native condition (to narrow the query) plus the post-filter
predicate for whatever cannot be expressed natively.
"""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from juia.enums import ControlType, PropertyId

if TYPE_CHECKING:
    from juia._com.uia import NativeCondition


class ConditionBuilder(Protocol):
    """The subset of :class:`~juia._com.uia.Uia` used to build conditions."""

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...


class PropertyReader(Protocol):
    """Reads a single property value from an element during post-filtering."""

    def __call__(self, property_id: PropertyId, /) -> object: ...


@runtime_checkable
class Match(Protocol):
    """A single Python-side post-filter constraint on found elements.

    A matcher is *never* translated into a native UIA condition (that is what
    the finder kwargs are for); it only decides, per element UIA returned,
    whether the element satisfies the non-native part of the match.
    """

    def matches(self, read: PropertyReader) -> bool:
        """Return whether an element satisfies this (non-native) constraint."""
        ...


# -- Concrete name post-filters ----------------------------------------------


@dataclass(frozen=True, slots=True)
class NameContains:
    """Match when the Name property contains ``value`` as a substring.

    UIA has no native substring condition, so this is a Python-side post-filter.
    """

    value: str

    def matches(self, read: PropertyReader) -> bool:
        return self.value in str(read(PropertyId.NAME))


@dataclass(frozen=True, slots=True)
class NameMatches:
    """Match the Name property against a regular expression.

    Accepts a pattern string or a compiled :class:`re.Pattern`. This is a
    Python-side post-filter (UIA has no native regex condition).
    """

    pattern: re.Pattern[str]

    def __init__(self, pattern: str | re.Pattern[str]) -> None:
        compiled = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern)
        object.__setattr__(self, "pattern", compiled)

    def matches(self, read: PropertyReader) -> bool:
        return self.pattern.search(str(read(PropertyId.NAME))) is not None


# -- Criteria: kwargs + optional post-filter matcher --------------------------


@dataclass(frozen=True, slots=True)
class Criteria:
    """The full constraint of a single find call.

    The ``control_type``/``name``/``automation_id``/``class_name`` fields come
    from the ergonomic finder kwargs and are always *native* exact matches. The
    optional ``refine`` matcher adds a Python-side post-filter; it never contributes
    to the native condition. All parts are combined with AND.
    """

    control_type: ControlType | None = None
    name: str | None = None
    automation_id: str | None = None
    class_name: str | None = None
    refine: Match | None = field(default=None)

    def to_native(self, uia: ConditionBuilder) -> NativeCondition:
        """Build the combined native condition (only the kwargs are native)."""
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

    @property
    def needs_post_filter(self) -> bool:
        """Whether any part of the criteria cannot be expressed natively."""
        return self.refine is not None

    def matches(self, read: PropertyReader) -> bool:
        """Apply the Python-side matcher (only the ``refine`` matcher can have any)."""
        if self.refine is None:
            return True
        return self.refine.matches(read)
