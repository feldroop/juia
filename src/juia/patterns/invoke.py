"""Invoke pattern.
TODO: Let's not link the decision in every single pattern file.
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


class InvokePattern:
    """Capability object for an element's invoke pattern."""

    _native_pattern: NativeElement
    _element: Element

    def __init__(self) -> None:
        raise TypeError("InvokePattern instances are obtained from element.patterns.invoke.")

    @classmethod
    def _from_native(cls, native_pattern: NativeElement, element: Element) -> Self:
        pattern = cls.__new__(cls)
        pattern._native_pattern = native_pattern
        pattern._element = element
        return pattern

    def invoke(self) -> None:
        """Invoke the control (e.g. click a button)."""
        _log.debug("%s invoke()", self._element)
        _observe.before_pattern_action(self._element)
        com_call(
            self._native_pattern.Invoke,
            context=f"while invoking {self._element!r}",
        )
