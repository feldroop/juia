"""Window pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging

from juia import _observe, config
from juia._com.errors import com_call
from juia.patterns._base import _Pattern

_log = logging.getLogger(__name__)


class WindowPattern(_Pattern):
    """Capability object for an element's window pattern."""

    def close(self) -> None:
        """Close the window.

        Applies `juia.config.delays.window_close` after closing.
        """
        _log.debug("%s close()", self._element)
        _observe.before_pattern_action(self._element)
        com_call(
            self._native_pattern.Close,
            context=f"while closing {self._element!r}",
        )
        _observe.pause(config.delays.window_close)
