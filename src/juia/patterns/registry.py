"""Lazy, typed access to an element's control patterns.

`Patterns` exposes an element's patterns (`element.patterns`) as capability
objects created on demand.

See `docs/decisions/uia-access.md` for implementation notes.
"""

from typing import TYPE_CHECKING

from juia import _observe
from juia.enums import PatternId
from juia.exceptions import (
    JuiaError,
    NotSupportedError,
    PatternNotSupportedError,
    _raise_with_context,
)
from juia.patterns.invoke import InvokePattern
from juia.patterns.range_value import RangeValuePattern
from juia.patterns.toggle import TogglePattern
from juia.patterns.value import ValuePattern
from juia.patterns.window import WindowPattern

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

# Interface names to QueryInterface for each pattern.
_INVOKE_IFACE = "IUIAutomationInvokePattern"
_VALUE_IFACE = "IUIAutomationValuePattern"
_TOGGLE_IFACE = "IUIAutomationTogglePattern"
_RANGE_VALUE_IFACE = "IUIAutomationRangeValuePattern"
_WINDOW_IFACE = "IUIAutomationWindowPattern"


class Patterns:
    """Accessor exposing an element's patterns as typed capability objects."""

    def __init__(self, element: Element) -> None:
        self._element = element
        self._uia = element._uia
        self._native_element = element._native_element

    def _acquire(self, pattern_id: PatternId, interface_name: str) -> NativeElement | None:
        native_pattern = self._uia.get_pattern(self._native_element, pattern_id)
        if not native_pattern:
            return None
        return self._uia.query_pattern_interface(native_pattern, interface_name)

    def _require(self, pattern_id: PatternId, interface_name: str) -> NativeElement:
        try:
            pattern = self._acquire(pattern_id, interface_name)
        except NotSupportedError as exc:
            raise PatternNotSupportedError(self._unsupported_message(pattern_id)) from exc
        if pattern is None:
            raise PatternNotSupportedError(self._unsupported_message(pattern_id))
        return pattern

    def _unsupported_message(self, pattern_id: PatternId) -> str:
        return (
            f"Pattern {pattern_id.name} is not supported by {self._element!r}. "
            "Use element.patterns.supported() to list supported patterns."
        )

    # -- Availability --------------------------------------------------------

    def supports(self, pattern_id: PatternId) -> bool:
        """Return whether the element supports the given pattern."""
        return pattern_id in self.supported()

    def supported(self) -> list[PatternId]:
        """Return the pattern ids this element reports as supported.

        Custom pattern ids (not in `juia.enums.PatternId`) are filtered out.
        """
        _observe.before_read(self._element)
        try:
            return self._uia.get_supported_patterns(self._native_element)
        except JuiaError as exc:
            _raise_with_context(exc, f"while listing supported patterns of {self._element!r}")

    # -- Typed accessors -----------------------------------------------------

    @property
    def invoke(self) -> InvokePattern:
        """The element's invoke pattern capability.

        - Raises `PatternNotSupportedError`: If the element does not support
            the pattern.
        """
        return InvokePattern._from_native(
            self._require(PatternId.INVOKE, _INVOKE_IFACE), self._element
        )

    @property
    def value(self) -> ValuePattern:
        """The element's value pattern capability.

        - Raises `PatternNotSupportedError`: If the element does not support
            the pattern.
        """
        return ValuePattern._from_native(
            self._require(PatternId.VALUE, _VALUE_IFACE), self._element
        )

    @property
    def toggle(self) -> TogglePattern:
        """The element's toggle pattern capability.

        - Raises `PatternNotSupportedError`: If the element does not support
            the pattern.
        """
        return TogglePattern._from_native(
            self._require(PatternId.TOGGLE, _TOGGLE_IFACE), self._element
        )

    @property
    def range_value(self) -> RangeValuePattern:
        """The element's range-value pattern capability.

        - Raises `PatternNotSupportedError`: If the element does not support
            the pattern.
        """
        return RangeValuePattern._from_native(
            self._require(PatternId.RANGE_VALUE, _RANGE_VALUE_IFACE), self._element
        )

    @property
    def window(self) -> WindowPattern:
        """The element's window pattern capability.

        - Raises `PatternNotSupportedError`: If the element does not support
            the pattern.
        """
        return WindowPattern._from_native(
            self._require(PatternId.WINDOW, _WINDOW_IFACE), self._element
        )
