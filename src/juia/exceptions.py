"""Typed exceptions for juia.

Native COM ``HRESULT`` failures are translated into these by the COM layer so
call sites never deal with raw :class:`comtypes.COMError`.

The hierarchy separates the failure layers:

* **Application / process** -- handling a logical application and its process.
* **Element resolution** -- searching for an element (not found / ambiguous).
* **Element state** -- a live element handle became stale or cannot act.
* **Native windows** -- direct HWND operations (independent of UIA).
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
    """Launching an executable for :meth:`Application.start` failed."""


class ProcessNotFoundError(JuiaError):
    """No running process matched the requested pid or executable image."""


class ProcessAccessDeniedError(JuiaError):
    """The process exists but the OS refused to terminate it (e.g. protected)."""


class NativeWindowError(JuiaError):
    """A native Win32 window operation failed (``juia.win32``)."""


class NativeWindowNotAvailableError(NativeWindowError):
    """A raw HWND no longer identifies an existing window."""


class NativeWindowTimeoutError(NativeWindowError):
    """A native window did not process a sent message within the timeout."""


class ElementNotFoundError(JuiaError):
    """A search (``find`` / ``find_all``) produced no matching element.

    This is a *resolution* failure: the criteria were not satisfied in the
    current tree. The element may appear later, so retrying or widening the
    wait/criteria can help. Use :class:`ElementNotAvailableError` when an
    already-resolved live handle went stale.
    """


class ElementCountError(ElementNotFoundError):
    """A ``find_all`` search did not meet its count bounds in time.

    Subclasses :class:`ElementNotFoundError` so existing not-found handlers keep
    working. ``min_count`` and ``max_count`` are the inclusive bounds
    (``max_count=None`` means unbounded), ``found`` is the number present at the
    last attempt, and ``matches`` holds those elements.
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
    """A UIA operation/property/pattern is not supported by the provider.

    The COM layer maps ``UIA_E_NOTSUPPORTED`` here because it cannot know
    whether a property or a pattern was requested. Typed accessors reclassify
    this into :class:`PropertyNotSupportedError` or
    :class:`PatternNotSupportedError`.
    """


class PatternNotSupportedError(NotSupportedError):
    """The requested control pattern is not supported by the element."""


class PropertyNotSupportedError(NotSupportedError):
    """The requested element property is not supported by the element."""


class ElementNotAvailableError(JuiaError):
    """A resolved element handle is stale (removed, closed, or otherwise gone).

    This is a *state* failure: the element existed when resolved but no longer
    can be used. Retrying the same handle cannot help; re-resolve a
    :class:`~juia.locator.Locator` instead. Distinct from
    :class:`ElementNotFoundError`, which means a search matched nothing.
    """


class ElementNotEnabledError(JuiaError):
    """The element is disabled and cannot be interacted with."""


class NoClickablePointError(JuiaError):
    """The element does not expose a usable clickable point."""


class WaitTimeoutError(JuiaError):
    """A juia-level wait condition was not satisfied within the timeout."""


class ExpectationError(AssertionError):
    """An auto-retrying expectation was not satisfied within its wait budget.

    Deliberately subclasses :class:`AssertionError` rather than
    :class:`JuiaError` so test frameworks treat it as an assertion failure.
    """


class ScreenshotExpectationError(ExpectationError):
    """A screenshot expectation did not match its reference image in time.

    ``reference`` is the expected image and ``actual`` is the last captured
    screenshot; both are Pillow images.
    """

    def __init__(self, message: str, *, reference: Image.Image, actual: Image.Image) -> None:
        super().__init__(message)
        self.reference = reference
        self.actual = actual


class UiaTimeoutError(JuiaError):
    """A UIA COM operation itself timed out."""


class ComCallError(JuiaError):
    """An untranslated COM failure occurred during a UIA call."""


def _raise_with_context(exc: JuiaError, context: str) -> NoReturn:
    """Re-raise a juia exception with a short context prefix.

    Used at API boundaries (elements, patterns, finders, lifecycle methods) so a
    test failure says *what* was being attempted, while keeping the original
    exception as ``__cause__``. Prefer this over embedding state in every
    low-level call.
    """
    raise type(exc)(f"{context}: {exc}") from exc
