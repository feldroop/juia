"""Value pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from typing import TYPE_CHECKING, Self

from juia import _observe
from juia._com.errors import com_call

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

_log = logging.getLogger(__name__)


class ValuePattern:
    """Capability object for an element's value pattern (a string value)."""

    _native_pattern: NativeElement
    _element: Element

    def __init__(self) -> None:
        raise TypeError("ValuePattern instances are obtained from element.patterns.value.")

    @classmethod
    def _from_native(cls, native_pattern: NativeElement, element: Element) -> Self:
        pattern = cls.__new__(cls)
        pattern._native_pattern = native_pattern
        pattern._element = element
        return pattern

    @property
    def value(self) -> str:
        """The current value as a string."""
        _observe.before_read(self._element)
        result = str(
            com_call(
                lambda: self._native_pattern.CurrentValue,
                context=f"while reading the value of {self._element!r}",
            )
        )
        _log.debug("%s read value = %r", self._element, result)
        return result

    @property
    def is_read_only(self) -> bool:
        """Whether the element's value is read-only."""
        _observe.before_read(self._element)
        result = bool(
            com_call(
                lambda: self._native_pattern.CurrentIsReadOnly,
                context=f"while reading the read-only state of {self._element!r}",
            )
        )
        _log.debug("%s read is_read_only = %s", self._element, result)
        return result

    def set_value(self, value: str) -> None:
        """Set the element's value synchronously."""
        _log.debug("%s set_value text=%r", self._element, value)
        _observe.before_pattern_action(self._element)
        com_call(
            lambda: self._native_pattern.SetValue(value),
            context=f"while setting the value of {self._element!r}",
        )
