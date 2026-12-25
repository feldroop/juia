"""Auto-retrying assertions for live elements.

``expect(element)`` wraps a live :class:`~juia.element.Element` in an
:class:`ElementExpectation` whose methods poll current property values until
the assertion holds or the wait budget elapses. ``expect(locator)`` resolves
the locator once, lazily on the first assertion, and then behaves the same.
Failures raise :class:`~juia.exceptions.ExpectationError`, an
:class:`AssertionError`.
"""

import logging
from typing import TYPE_CHECKING

from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import (
    ElementNotAvailableError,
    ExpectationError,
    JuiaError,
    _raise_with_context,
)
from juia.timing import WaitConfig, _poll, _resolve_wait_config, defaults

if TYPE_CHECKING:
    from collections.abc import Callable

    from juia.locator import Locator

_log = logging.getLogger(__name__)


def expect[E: Element](target: E | Locator[E]) -> ElementExpectation[E]:
    """Return an expectation helper for a live element or a locator.

    Creating the helper performs no COM work and resolves no locator. A locator
    is resolved on the first assertion with ``find()`` and ``timing.defaults.find``,
    then the resolved element is reused for the lifetime of this helper. The
    expectation never resolves the locator again, so a stale element raises
    :class:`~juia.exceptions.ElementNotAvailableError` instead of being replaced.
    """
    return ElementExpectation(target)


class ElementExpectation[E: Element]:
    """Auto-retrying assertions on one live element.

    Every assertion takes a keyword-only ``wait``; when omitted, the current
    :attr:`~juia.timing.defaults.expect` config is used. Polling reads the
    property live on each attempt, and property-access exceptions propagate
    unchanged. A failed assertion raises :class:`ExpectationError` with the
    expected condition, the last observed value, and the timeout.
    """

    __slots__ = ("_element", "_locator")

    def __init__(self, target: E | Locator[E]) -> None:
        from juia.locator import Locator

        self._element: E | None
        self._locator: Locator[E] | None
        if isinstance(target, Locator):
            self._element = None
            self._locator = target
        else:
            self._element = target
            self._locator = None

    def _resolved_element(self) -> E:
        element = self._element
        if element is None:
            locator = self._locator
            if locator is None:
                raise RuntimeError("expectation has neither an element nor a locator")
            element = locator.find()
            self._element = element
            self._locator = None
        return element

    # -- Shared assertion engine ---------------------------------------------

    def _assert[T](
        self,
        read: Callable[[E], T],
        is_satisfied: Callable[[T], bool],
        *,
        expected: str,
        actual_label: str,
        wait: WaitConfig | None,
    ) -> None:
        element = self._resolved_element()
        config = _resolve_wait_config(wait=wait, default=defaults.expect)
        result = _poll(lambda: read(element), is_satisfied, wait=config)
        _log.debug(
            "%s expect %s -> %s",
            element,
            expected,
            "satisfied" if result.satisfied else "unsatisfied",
        )
        if result.satisfied:
            return
        stability = f" (stable for {config.settle}s)" if config.settle > 0 else ""
        raise ExpectationError(
            f"Expected {element!r} {expected}{stability} within "
            f"{config.timeout}s; last {actual_label}={result.value!r}."
        )

    # -- Element state --------------------------------------------------------

    def to_be_enabled(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element is enabled, polling until it is."""
        self._assert(
            lambda element: element.is_enabled,
            bool,
            expected="to be enabled",
            actual_label="is_enabled",
            wait=wait,
        )

    def not_to_be_enabled(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element is not enabled, polling until it is disabled."""
        self._assert(
            lambda element: element.is_enabled,
            lambda value: not value,
            expected="not to be enabled",
            actual_label="is_enabled",
            wait=wait,
        )

    def to_have_keyboard_focus(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element has keyboard focus, polling until it does."""
        self._assert(
            lambda element: element.has_keyboard_focus,
            bool,
            expected="to have keyboard focus",
            actual_label="has_keyboard_focus",
            wait=wait,
        )

    def not_to_have_keyboard_focus(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element lacks keyboard focus, polling until focus is elsewhere."""
        self._assert(
            lambda element: element.has_keyboard_focus,
            lambda value: not value,
            expected="not to have keyboard focus",
            actual_label="has_keyboard_focus",
            wait=wait,
        )

    # -- Element properties ---------------------------------------------------

    def to_have_name(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name equals ``expected``."""
        self._assert(
            lambda element: element.name,
            lambda value: value == expected,
            expected=f"to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def not_to_have_name(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name does not equal ``expected``."""
        self._assert(
            lambda element: element.name,
            lambda value: value != expected,
            expected=f"not to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def to_have_automation_id(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's automation id equals ``expected``."""
        self._assert(
            lambda element: element.automation_id,
            lambda value: value == expected,
            expected=f"to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )

    def not_to_have_automation_id(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's automation id does not equal ``expected``."""
        self._assert(
            lambda element: element.automation_id,
            lambda value: value != expected,
            expected=f"not to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )

    def to_have_value(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's ValuePattern value equals ``expected``."""
        self._assert(
            lambda element: element.patterns.value.value,
            lambda value: value == expected,
            expected=f"to have value {expected!r}",
            actual_label="value",
            wait=wait,
        )

    def not_to_have_value(self, expected: str, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's ValuePattern value does not equal ``expected``."""
        self._assert(
            lambda element: element.patterns.value.value,
            lambda value: value != expected,
            expected=f"not to have value {expected!r}",
            actual_label="value",
            wait=wait,
        )

    # -- Lifecycle and custom conditions --------------------------------------

    def to_be_gone(self, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's live handle becomes unavailable.

        Probes :attr:`~juia.enums.PropertyId.RUNTIME_ID` until
        :class:`~juia.exceptions.ElementNotAvailableError` reports that the
        resolved element was removed or closed. This asserts handle staleness,
        not that no element matches some criteria. Other errors propagate.

        When this helper wraps a locator, the locator is resolved first, so
        calling it after the element has already disappeared fails at resolution
        with :class:`~juia.exceptions.ElementNotFoundError`.
        """

        def is_gone(element: E) -> bool:
            try:
                element._uia.get_property(element._native_element, PropertyId.RUNTIME_ID)
            except ElementNotAvailableError:
                return True
            except JuiaError as exc:
                _raise_with_context(exc, f"while waiting for {element!r} to disappear")
            return False

        self._assert(
            is_gone,
            bool,
            expected="to be gone",
            actual_label="gone",
            wait=wait,
        )

    def to_satisfy(
        self,
        predicate: Callable[[E], bool],
        *,
        description: str | None = None,
        wait: WaitConfig | None = None,
    ) -> None:
        """Assert that ``predicate(element)`` becomes true.

        The predicate is evaluated repeatedly and should only read live state;
        exceptions propagate unchanged. ``description`` optionally supplies the
        expected-condition phrase in the failure message (for example
        ``"to be enabled and on screen"``); without it the message says
        ``"to satisfy predicate"``.
        """
        self._assert(
            predicate,
            bool,
            expected="to satisfy predicate" if description is None else description,
            actual_label="result",
            wait=wait,
        )
