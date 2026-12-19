"""Auto-retrying assertions for live elements.

``expect(element)`` wraps a live :class:`~juia.element.Element` in an
:class:`ElementExpectation` whose methods poll current property values until
the assertion holds or the wait budget elapses. Failures raise
:class:`~juia.exceptions.ExpectationError`, an :class:`AssertionError`.
"""

import logging
from typing import TYPE_CHECKING

from juia.element import Element
from juia.exceptions import ExpectationError
from juia.timing import WaitConfig, _poll, _resolve_wait_config

if TYPE_CHECKING:
    from collections.abc import Callable

_log = logging.getLogger(__name__)


def expect(element: Element) -> ElementExpectation:
    """Return an expectation helper for a live element.

    Creating the helper performs no COM work; each assertion reads the
    element's properties afresh on every poll.
    """
    # TODO: does this guard make sense? assuming the code type checks.
    if not isinstance(element, Element):
        raise TypeError(f"expect() requires an Element, got {type(element).__name__}.")
    return ElementExpectation(element)


class ElementExpectation:
    """Auto-retrying assertions on one live element.

    Every assertion takes a keyword-only ``wait``; when omitted, the current
    :data:`~juia.timing.default_wait_config` is used. Polling reads the
    property live on each attempt, and property-access exceptions propagate
    unchanged. A failed assertion raises :class:`ExpectationError` with the
    expected condition, the last observed value, and the timeout.
    """

    __slots__ = ("_element",)

    def __init__(self, element: Element) -> None:
        self._element = element

    # -- Shared assertion engine ---------------------------------------------

    def _assert[T](
        self,
        produce: Callable[[], T],
        is_satisfied: Callable[[T], bool],
        *,
        expected: str,
        actual_label: str,
        wait: WaitConfig | None,
    ) -> None:
        config = _resolve_wait_config(wait=wait)
        actual, satisfied = _poll(produce, is_satisfied, wait=config)
        _log.debug(
            "%s expect %s -> %s",
            self._element,
            expected,
            "satisfied" if satisfied else "unsatisfied",
        )
        if satisfied:
            return
        stability = f" (stable for {config.settle}s)" if config.settle > 0 else ""
        raise ExpectationError(
            f"Expected {self._element!r} {expected}{stability} within "
            f"{config.timeout}s; last {actual_label}={actual!r}."
        )

    # -- Element state --------------------------------------------------------

    def to_be_enabled(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element is enabled, polling until it is."""
        self._assert(
            lambda: self._element.is_enabled,
            bool,
            expected="to be enabled",
            actual_label="is_enabled",
            wait=wait,
        )

    def not_to_be_enabled(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element is not enabled, polling until it is disabled."""
        self._assert(
            lambda: self._element.is_enabled,
            lambda value: not value,
            expected="not to be enabled",
            actual_label="is_enabled",
            wait=wait,
        )

    def to_have_keyboard_focus(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element has keyboard focus, polling until it does."""
        self._assert(
            lambda: self._element.has_keyboard_focus,
            bool,
            expected="to have keyboard focus",
            actual_label="has_keyboard_focus",
            wait=wait,
        )

    def not_to_have_keyboard_focus(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element lacks keyboard focus, polling until focus is elsewhere."""
        self._assert(
            lambda: self._element.has_keyboard_focus,
            lambda value: not value,
            expected="not to have keyboard focus",
            actual_label="has_keyboard_focus",
            wait=wait,
        )

    # -- Element properties ---------------------------------------------------

    def to_have_name(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name equals ``expected``."""
        self._assert(
            lambda: self._element.name,
            lambda value: value == expected,
            expected=f"to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def not_to_have_name(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name does not equal ``expected``."""
        self._assert(
            lambda: self._element.name,
            lambda value: value != expected,
            expected=f"not to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def to_have_automation_id(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's automation id equals ``expected``."""
        self._assert(
            lambda: self._element.automation_id,
            lambda value: value == expected,
            expected=f"to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )

    def not_to_have_automation_id(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's automation id does not equal ``expected``."""
        self._assert(
            lambda: self._element.automation_id,
            lambda value: value != expected,
            expected=f"not to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )
