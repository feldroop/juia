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

from juia import config
from juia.conditions import StringMatch, string_matches
from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import (
    ElementNotAvailableError,
    ExpectationError,
    JuiaError,
    ScreenshotExpectationError,
    _raise_with_context,
)
from juia.timing import PollResult, WaitConfig, _poll, _resolve_wait_config

if TYPE_CHECKING:
    from collections.abc import Callable

    from PIL import Image

    from juia.locator import Locator

_log = logging.getLogger(__name__)


def expect[E: Element](target: E | Locator[E], message: str | None = None) -> ElementExpectation[E]:
    """Return an expectation helper for a live element or a locator.

    Creating the helper performs no COM work and resolves no locator. A locator
    is resolved on the first assertion with ``find()`` and ``config.waits.find``,
    then the resolved element is reused for the lifetime of this helper. The
    expectation never resolves the locator again, so a stale element raises
    :class:`~juia.exceptions.ElementNotAvailableError` instead of being replaced.
    ``message`` optionally prefixes every expectation failure with that text.
    """
    return ElementExpectation(target, message=message)


class ElementExpectation[E: Element]:
    """Auto-retrying assertions on one live element.

    Every assertion takes a keyword-only ``wait``; when omitted, non-screenshot
    assertions use :attr:`~juia.config.waits.expect` and screenshot
    assertions use :attr:`~juia.config.waits.expect_screenshot`. Polling reads the
    property live on each attempt, and property-access exceptions propagate
    unchanged. A failed assertion raises :class:`ExpectationError` with the
    expected condition, the last observed value, and the timeout.
    """

    __slots__ = ("_element", "_locator", "_message")

    def __init__(self, target: E | Locator[E], *, message: str | None = None) -> None:
        from juia.locator import Locator

        self._element: E | None
        self._locator: Locator[E] | None
        if isinstance(target, Locator):
            self._element = None
            self._locator = target
        else:
            self._element = target
            self._locator = None
        self._message = message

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

    def _poll_assertion[T](
        self,
        read: Callable[[E], T],
        is_satisfied: Callable[[T], bool],
        *,
        expected: str,
        default: WaitConfig,
        wait: WaitConfig | None,
    ) -> tuple[E, WaitConfig, PollResult[T]]:
        element = self._resolved_element()
        config = _resolve_wait_config(wait=wait, default=default)
        result = _poll(lambda: read(element), is_satisfied, wait=config)
        _log.debug(
            "%s expect %s -> %s",
            element,
            expected,
            "satisfied" if result.satisfied else "unsatisfied",
        )
        return element, config, result

    def _failure_message(
        self,
        element: E,
        expected: str,
        config: WaitConfig,
        detail: str,
    ) -> str:
        stability = f" (stable for {config.settle}s)" if config.settle > 0 else ""
        prefix = f"{self._message}: " if self._message else ""
        return (
            f"{prefix}Expected {element!r} {expected}{stability} within {config.timeout}s{detail}"
        )

    def _assert[T](
        self,
        read: Callable[[E], T],
        is_satisfied: Callable[[T], bool],
        *,
        expected: str,
        actual_label: str,
        wait: WaitConfig | None,
    ) -> None:
        element, wait_config, result = self._poll_assertion(
            read, is_satisfied, expected=expected, default=config.waits.expect, wait=wait
        )
        if result.satisfied:
            return
        raise ExpectationError(
            self._failure_message(
                element,
                expected,
                wait_config,
                f"; last {actual_label}={result.value!r}.",
            )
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

    def to_have_name(self, expected: StringMatch, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name matches ``expected``."""
        self._assert(
            lambda element: element.name,
            lambda value: string_matches(value, expected),
            expected=f"to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def not_to_have_name(self, expected: StringMatch, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's name does not match ``expected``."""
        self._assert(
            lambda element: element.name,
            lambda value: not string_matches(value, expected),
            expected=f"not to have name {expected!r}",
            actual_label="name",
            wait=wait,
        )

    def to_have_automation_id(
        self, expected: StringMatch, *, wait: WaitConfig | None = None
    ) -> None:
        """Assert that the element's automation id matches ``expected``."""
        self._assert(
            lambda element: element.automation_id,
            lambda value: string_matches(value, expected),
            expected=f"to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )

    def not_to_have_automation_id(
        self, expected: StringMatch, *, wait: WaitConfig | None = None
    ) -> None:
        """Assert that the element's automation id does not match ``expected``."""
        self._assert(
            lambda element: element.automation_id,
            lambda value: not string_matches(value, expected),
            expected=f"not to have automation_id {expected!r}",
            actual_label="automation_id",
            wait=wait,
        )

    def to_have_value(self, expected: StringMatch, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's ValuePattern value matches ``expected``."""
        self._assert(
            lambda element: element.patterns.value.value,
            lambda value: string_matches(value, expected),
            expected=f"to have value {expected!r}",
            actual_label="value",
            wait=wait,
        )

    def not_to_have_value(self, expected: StringMatch, *, wait: WaitConfig | None = None) -> None:
        """Assert that the element's ValuePattern value does not match ``expected``."""
        self._assert(
            lambda element: element.patterns.value.value,
            lambda value: not string_matches(value, expected),
            expected=f"not to have value {expected!r}",
            actual_label="value",
            wait=wait,
        )

    def to_match_screenshot(
        self, reference: Image.Image, *, wait: WaitConfig | None = None
    ) -> None:
        """Assert that a fresh screenshot exactly matches ``reference``.

        Compares size and pixels exactly after converting both images to RGBA
        (which can be lossy for unusual reference modes); there is no tolerance
        or masking. On timeout raises
        :class:`~juia.exceptions.ScreenshotExpectationError` carrying the
        ``reference`` and last captured screenshot as ``actual``. For looser
        comparisons, use :func:`~juia.timing.poll` with ``take_screenshot()``.
        """
        self._assert_screenshot(reference, negated=False, wait=wait)

    def not_to_match_screenshot(
        self, reference: Image.Image, *, wait: WaitConfig | None = None
    ) -> None:
        """Assert that a fresh screenshot does not match ``reference``.

        Polls until the captured screenshot differs from ``reference``. On
        timeout raises
        :class:`~juia.exceptions.ScreenshotExpectationError` with the last
        (still matching) screenshot attached as ``actual``.
        """
        self._assert_screenshot(reference, negated=True, wait=wait)

    def _assert_screenshot(
        self,
        reference: Image.Image,
        *,
        negated: bool,
        wait: WaitConfig | None,
    ) -> None:
        warn_cursor = True

        def capture(element: E) -> Image.Image:
            nonlocal warn_cursor
            image = element._take_screenshot(warn_cursor=warn_cursor)
            warn_cursor = False
            return image

        expected = (
            "not to match the reference screenshot"
            if negated
            else "to match the reference screenshot"
        )

        def is_satisfied(actual: Image.Image) -> bool:
            matches = _screenshots_match(reference, actual)
            return not matches if negated else matches

        element, wait_config, result = self._poll_assertion(
            capture,
            is_satisfied,
            expected=expected,
            default=config.waits.expect_screenshot,
            wait=wait,
        )
        if result.satisfied:
            return
        actual = result.value
        if negated:
            detail = "; last screenshot matches reference."
        elif actual.size != reference.size:
            detail = f"; last screenshot size={actual.size}, reference size={reference.size}."
        else:
            detail = "; last screenshot differs from reference."
        raise ScreenshotExpectationError(
            self._failure_message(element, expected, wait_config, detail),
            reference=reference,
            actual=actual,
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


def _screenshots_match(reference: Image.Image, actual: Image.Image) -> bool:
    if reference.size != actual.size:
        return False
    reference_rgba = reference.convert("RGBA")
    actual_rgba = actual.convert("RGBA")
    return reference_rgba.get_flattened_data() == actual_rgba.get_flattened_data()
