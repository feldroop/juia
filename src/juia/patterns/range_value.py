"""RangeValue pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from typing import TYPE_CHECKING

from juia import _observe
from juia._com.errors import com_call

if TYPE_CHECKING:
    from collections.abc import Callable

    from juia._com.uia import NativeElement
    from juia.element import Element

_log = logging.getLogger(__name__)


class RangeValuePattern:
    """Capability object for an element's numeric range-value pattern.

    The numeric counterpart of `ValuePattern`, exposed by sliders and similar
    controls with a bounded range.
    """

    def __init__(self, native_pattern: NativeElement, element: Element) -> None:
        self._native_pattern = native_pattern
        self._element = element

    @property
    def value(self) -> float:
        """The current value."""
        result = float(self._read(lambda: self._native_pattern.CurrentValue, "range value"))
        _log.debug("%s read range value = %r", self._element, result)
        return result

    @property
    def is_read_only(self) -> bool:
        """Whether the value is read-only."""
        result = bool(self._read(lambda: self._native_pattern.CurrentIsReadOnly, "read-only state"))
        _log.debug("%s read range is_read_only = %s", self._element, result)
        return result

    @property
    def maximum(self) -> float:
        """The maximum value in the element's range."""
        result = float(self._read(lambda: self._native_pattern.CurrentMaximum, "range maximum"))
        _log.debug("%s read range maximum = %r", self._element, result)
        return result

    @property
    def minimum(self) -> float:
        """The minimum value in the element's range."""
        result = float(self._read(lambda: self._native_pattern.CurrentMinimum, "range minimum"))
        _log.debug("%s read range minimum = %r", self._element, result)
        return result

    @property
    def large_change(self) -> float:
        """The value change produced by a large step (e.g. a page click)."""
        result = float(
            self._read(lambda: self._native_pattern.CurrentLargeChange, "large-change step")
        )
        _log.debug("%s read range large_change = %r", self._element, result)
        return result

    @property
    def small_change(self) -> float:
        """The value change produced by a small step (e.g. an arrow key)."""
        result = float(
            self._read(lambda: self._native_pattern.CurrentSmallChange, "small-change step")
        )
        _log.debug("%s read range small_change = %r", self._element, result)
        return result

    def set_value(self, value: float) -> None:
        """Set the value synchronously (clamped by the provider to the range)."""
        _log.debug("%s set range value = %r", self._element, value)
        _observe.before_pattern_action(self._element)
        com_call(
            lambda: self._native_pattern.SetValue(value),
            context=f"while setting the range value of {self._element!r}",
        )

    def _read[T](self, func: Callable[[], T], name: str) -> T:
        _observe.before_read(self._element)
        return com_call(func, context=f"while reading the {name} of {self._element!r}")
