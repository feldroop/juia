"""Invoke pattern.
TODO: Let's not link the decision in every single pattern file.
See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging

from juia import _observe
from juia._com.errors import com_call
from juia.patterns._base import _Pattern

_log = logging.getLogger(__name__)


class InvokePattern(_Pattern):
    """Capability object for an element's invoke pattern."""

    def invoke(self) -> None:
        """Invoke the control (e.g. click a button)."""
        _log.debug("%s invoke()", self._element)
        _observe.before_pattern_action(self._element)
        com_call(
            self._native_pattern.Invoke,
            context=f"while invoking {self._element!r}",
        )
