"""Typed exceptions for juia.

All domain failures derive from `JuiaError`. Programmer errors keep the
standard `ValueError` / `TypeError`; OS, input, and drawing failures keep
`OSError`.

* **Application / process** -- unattached or still-running handles, launch
  failures, and missing or protected processes.
* **Element resolution** -- `ElementNotFoundError` (an element lookup resolved
  nothing), `ElementCountError` (its `find_all` count-bound subclass), and
  `ElementAmbiguousError` (a strict search matched several elements).
* **Element state** -- `ElementNotAvailableError` (an already-resolved element
  went stale), `ElementNotEnabledError`, `NoClickablePointError`.
* **Unsupported capabilities** -- `NotSupportedError`, with
  `PatternNotSupportedError` and `PropertyNotSupportedError`.
* **Waiting and expectations** -- `WaitTimeoutError` (a juia wait) and
  `UiaTimeoutError` (an automation call) are distinct. `ExpectationError` is an
  `AssertionError`, not a `JuiaError`; `ScreenshotExpectationError` subclasses
  it.
* **Native windows** -- `NativeWindowError` and its subclasses, independent of
  UIA.
* **Other** -- `ComCallError` for an untranslated UIA call failure.

See `docs/decisions/uia-access.md` for implementation notes.
"""

from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PIL import Image

    from juia.element import Element


class JuiaError(Exception):
    """Base class for all juia errors."""


class ApplicationNotAttachedError(JuiaError):
    """An operation needed an attached application, but the handle is unattached."""


class ApplicationStillRunningError(JuiaError):
    """A new attach/start was attempted while the launched process still runs."""


class ApplicationStartError(JuiaError):
    """Launching an executable for `Application.start` failed."""


class ProcessNotFoundError(JuiaError):
    """No running process matched the requested pid or executable image."""


class ProcessAccessDeniedError(JuiaError):
    """The process exists but the OS refused to terminate it (e.g. protected)."""


class NativeWindowError(JuiaError):
    """A native Win32 window operation failed (`juia.win32`)."""


class NativeWindowNotAvailableError(NativeWindowError):
    """A raw HWND no longer identifies an existing window."""


class NativeWindowTimeoutError(NativeWindowError):
    """A native window did not process a sent message within the timeout."""


class ElementNotFoundError(JuiaError):
    """An element lookup produced no matching element.

    This is a *resolution* failure: no element was found for the requested
    criteria or source (`find` / `find_all`, `Element.parent`, `from_point`,
    `from_handle`, `focused`). For search-based lookups the element may appear
    later, so retrying or widening the wait/criteria can help. Use
    `ElementNotAvailableError` when an already-resolved live handle went stale.
    """


class ElementCountError(ElementNotFoundError):
    """A `find_all` search did not meet its count bounds in time.

    Subclasses `ElementNotFoundError` so existing not-found handlers keep
    working. `min_count` and `max_count` are the inclusive bounds
    (`max_count=None` means unbounded), `found` is the number present at the
    last attempt, and `matches` holds those elements.
    """

    def __init__(
        self,
        message: str,
        *,
        min_count: int,
        max_count: int | None,
        found: int,
        matches: Sequence[Element] = (),
    ) -> None:
        super().__init__(message)
        self.min_count = min_count
        self.max_count = max_count
        self.found = found
        self.matches: list[Element] = list(matches)


class ElementAmbiguousError(JuiaError):
    """A strict single-element search matched more than one element."""


class NotSupportedError(JuiaError):
    """A UIA operation, property, or pattern is not supported by the provider.

    The shared base for `PatternNotSupportedError` and
    `PropertyNotSupportedError`.
    """


class PatternNotSupportedError(NotSupportedError):
    """The requested control pattern is not supported by the element."""


class PropertyNotSupportedError(NotSupportedError):
    """The requested element property is not supported by the element."""


class ElementNotAvailableError(JuiaError):
    """A resolved element handle is stale (removed, closed, or otherwise gone).

    This is a *state* failure: the element existed when resolved but no longer
    can be used. Retrying the same handle cannot help; re-resolve a
    `juia.locator.Locator` instead. Distinct from `ElementNotFoundError`,
    which means an element lookup found nothing.
    """


class ElementNotEnabledError(JuiaError):
    """The element is disabled and cannot be interacted with."""


class NoClickablePointError(JuiaError):
    """The element does not expose a usable clickable point."""


class WaitTimeoutError(JuiaError):
    """A juia-level wait condition was not satisfied within the timeout."""


class ExpectationError(AssertionError):
    """An auto-retrying expectation was not satisfied within its wait budget.

    Deliberately subclasses `AssertionError` rather than
    `JuiaError` so test frameworks treat it as an assertion failure.
    """


class ScreenshotExpectationError(ExpectationError):
    """A screenshot expectation did not match its reference image in time.

    `reference` is the expected image and `actual` is the last captured
    screenshot; both are Pillow images.
    """

    def __init__(self, message: str, *, reference: Image.Image, actual: Image.Image) -> None:
        super().__init__(message)
        self.reference = reference
        self.actual = actual


class UiaTimeoutError(JuiaError):
    """A UIA automation call itself timed out (distinct from `WaitTimeoutError`)."""


class ComCallError(JuiaError):
    """A UIA call failed without a more specific typed error."""


def _raise_with_context(exc: JuiaError, context: str) -> NoReturn:
    """Re-raise a juia exception with a short context prefix.

    Used at API boundaries (elements, patterns, finders, lifecycle methods) so a
    test failure says *what* was being attempted, while keeping the original
    exception as `__cause__`. Prefer this over embedding state in every
    low-level call.
    """
    raise type(exc)(f"{context}: {exc}") from exc
