"""Search matchers and their translation into native UIA conditions.

There are two ways to constrain a search:

* **kwargs** on the finders (``name=``, ``automation_id=``, ``class_name=``)
  are the ergonomic fast path. They only ever produce *native* UIA conditions
  (exact matches), so a kwargs-only search is fully evaluated by UIA.
* **`by=`** takes a richer :class:`Match` object. A matcher may map onto a native
  condition (e.g. :class:`NameIs`) *or* require a Python-side post-filter
  (e.g. :class:`NameContains`, :class:`NameMatches`), because UIA has no native
  substring/regex conditions.

A :class:`Criteria` combines the kwargs and the optional ``by`` matcher with AND.
It exposes the best native condition (to narrow the query) plus a post-filter
predicate for whatever cannot be expressed natively.
"""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from simple_uia.enums import ControlType, PropertyId

if TYPE_CHECKING:
    from simple_uia._com.uia import NativeCondition


class ConditionBuilder(Protocol):
    """The subset of :class:`~simple_uia._com.uia.Uia` used to build conditions."""

    def property_condition(self, property_id: PropertyId, value: object) -> NativeCondition: ...

    def and_conditions(self, conditions: list[NativeCondition]) -> NativeCondition: ...


class PropertyReader(Protocol):
    """Reads a single property value from an element during post-filtering."""

    def __call__(self, property_id: PropertyId, /) -> object: ...


@runtime_checkable
class Match(Protocol):
    """A single, composable search constraint.

    A matcher contributes a native UIA condition when it can (via
    :meth:`native_conditions`) and/or a Python-side predicate when it cannot
    (via :meth:`matches`). A matcher that is fully native returns ``True`` from
    :meth:`matches` unconditionally; a matcher that is purely post-filtered
    returns an empty list from :meth:`native_conditions`.
    """

    def native_conditions(self, uia: ConditionBuilder) -> list[NativeCondition]:
        """Return native conditions that narrow the query (may be empty)."""
        ...

    @property
    def needs_post_filter(self) -> bool:
        """Whether :meth:`matches` must be consulted after the native query."""
        ...

    def matches(self, read: PropertyReader) -> bool:
        """Return whether an element satisfies the non-native part of the match."""
        ...


# -- Concrete name matchers -------------------------------------------------


@dataclass(frozen=True, slots=True)
class NameIs:
    """Match the Name property exactly. Fully native."""

    value: str

    def native_conditions(self, uia: ConditionBuilder) -> list[NativeCondition]:
        return [uia.property_condition(PropertyId.NAME, self.value)]

    @property
    def needs_post_filter(self) -> bool:
        return False

    def matches(self, read: PropertyReader) -> bool:  # noqa: ARG002
        return True


@dataclass(frozen=True, slots=True)
class NameContains:
    """Match when the Name property contains ``value`` as a substring.

    UIA has no native substring condition, so this is a Python-side post-filter.
    """

    value: str

    def native_conditions(self, uia: ConditionBuilder) -> list[NativeCondition]:  # noqa: ARG002
        return []

    @property
    def needs_post_filter(self) -> bool:
        return True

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

    def native_conditions(self, uia: ConditionBuilder) -> list[NativeCondition]:  # noqa: ARG002
        return []

    @property
    def needs_post_filter(self) -> bool:
        return True

    def matches(self, read: PropertyReader) -> bool:
        return self.pattern.search(str(read(PropertyId.NAME))) is not None


# -- Criteria: kwargs + optional matcher ------------------------------------


@dataclass(frozen=True, slots=True)
class Criteria:
    """The full constraint of a single find call.

    The ``control_type``/``name``/``automation_id``/``class_name`` fields come
    from the ergonomic finder kwargs and are always *native* exact matches. The
    optional ``by`` matcher adds a richer (possibly post-filtered) constraint.
    All parts are combined with AND.
    """

    control_type: ControlType | None = None
    name: str | None = None
    automation_id: str | None = None
    class_name: str | None = None
    by: Match | None = field(default=None)

    def to_native(self, uia: ConditionBuilder) -> NativeCondition:
        """Build the combined native condition (everything expressible natively)."""
        parts: list[NativeCondition] = []
        if self.control_type is not None:
            parts.append(uia.property_condition(PropertyId.CONTROL_TYPE, int(self.control_type)))
        if self.name is not None:
            parts.append(uia.property_condition(PropertyId.NAME, self.name))
        if self.automation_id is not None:
            parts.append(uia.property_condition(PropertyId.AUTOMATION_ID, self.automation_id))
        if self.class_name is not None:
            parts.append(uia.property_condition(PropertyId.CLASS_NAME, self.class_name))
        if self.by is not None:
            parts.extend(self.by.native_conditions(uia))
        return uia.and_conditions(parts)

    @property
    def needs_post_filter(self) -> bool:
        """Whether any part of the criteria cannot be expressed natively."""
        return self.by is not None and self.by.needs_post_filter

    def matches(self, read: PropertyReader) -> bool:
        """Apply the Python-side matchers (only the ``by`` matcher can have any)."""
        if self.by is None:
            return True
        return self.by.matches(read)
