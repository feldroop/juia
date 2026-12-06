"""Lazy, typed access to an element's control patterns.

``Patterns`` is composed by :class:`~juia.element.Element` (``element.patterns``)
and creates pattern capability objects on demand.
"""

from typing import TYPE_CHECKING

from juia.enums import PatternId
from juia.exceptions import PatternNotSupportedError
from juia.patterns.invoke import InvokePattern
from juia.patterns.range_value import RangeValuePattern
from juia.patterns.toggle import TogglePattern
from juia.patterns.value import ValuePattern

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

# Interface names to QueryInterface for each pattern.
_INVOKE_IFACE = "IUIAutomationInvokePattern"
_VALUE_IFACE = "IUIAutomationValuePattern"
_TOGGLE_IFACE = "IUIAutomationTogglePattern"
_RANGE_VALUE_IFACE = "IUIAutomationRangeValuePattern"


class Patterns:
    """Accessor exposing an element's patterns as typed capability objects."""

    def __init__(self, element: Element) -> None:
        self._element = element
        self._uia = element._uia
        self._native_element = element._native_element

    def _acquire(self, pattern_id: PatternId, interface_name: str) -> NativeElement | None:
        native_pattern = self._uia.get_pattern(self._native_element, pattern_id)
        if native_pattern is None:
            return None
        return self._uia.query_pattern_interface(native_pattern, interface_name)

    def _require(self, pattern_id: PatternId, interface_name: str) -> NativeElement:
        pattern = self._acquire(pattern_id, interface_name)
        if pattern is None:
            raise PatternNotSupportedError(f"Pattern {pattern_id.name} is not supported.")
        return pattern

    # -- Availability --------------------------------------------------------

    def supports(self, pattern_id: PatternId) -> bool:
        return pattern_id in self.supported()

    def supported(self) -> list[PatternId]:
        """Return the pattern ids this element reports as supported.

        Wraps ``IUIAutomation::PollForPotentialSupportedPatterns``. Custom
        pattern ids (not in :class:`~juia.enums.PatternId`) are filtered out.
        """
        return self._uia.get_supported_patterns(self._native_element)

    # -- Typed accessors -----------------------------------------------------

    @property
    def invoke(self) -> InvokePattern:
        return InvokePattern(self._require(PatternId.INVOKE, _INVOKE_IFACE), self._element)

    @property
    def value(self) -> ValuePattern:
        return ValuePattern(self._require(PatternId.VALUE, _VALUE_IFACE), self._element)

    @property
    def toggle(self) -> TogglePattern:
        return TogglePattern(self._require(PatternId.TOGGLE, _TOGGLE_IFACE), self._element)

    @property
    def range_value(self) -> RangeValuePattern:
        return RangeValuePattern(
            self._require(PatternId.RANGE_VALUE, _RANGE_VALUE_IFACE), self._element
        )
