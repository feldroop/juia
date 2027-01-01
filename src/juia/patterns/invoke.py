"""Invoke pattern.
TODO: Let's not link the decision in every single pattern file.
See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from typing import TYPE_CHECKING

from juia import _observe
from juia._com.errors import com_call

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

_log = logging.getLogger(__name__)


class InvokePattern:
    """Capability object for an element's invoke pattern."""

    def __init__(self, native_pattern: NativeElement, element: Element) -> None:
        self._native_pattern = native_pattern
        self._element = element

    def invoke(self) -> None:
        """Invoke the control (e.g. click a button)."""
        _log.debug("%s invoke()", self._element)
        _observe.before_pattern_action(self._element)
        com_call(
            self._native_pattern.Invoke,
            context=f"while invoking {self._element!r}",
        )
