"""Window pattern.

See `docs/decisions/uia-access.md` for implementation notes.
"""

import logging
from typing import TYPE_CHECKING, Self

from juia import _observe, config
from juia._com.errors import com_call

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element

_log = logging.getLogger(__name__)


class WindowPattern:
    """Capability object for an element's window pattern."""

    _native_pattern: NativeElement
    _element: Element

    def __init__(self) -> None:
        raise TypeError("WindowPattern instances are obtained from element.patterns.window.")

    @classmethod
    def _from_native(cls, native_pattern: NativeElement, element: Element) -> Self:
        pattern = cls.__new__(cls)
        pattern._native_pattern = native_pattern
        pattern._element = element
        return pattern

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
