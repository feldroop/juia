"""Typed exceptions for juia.

Native COM ``HRESULT`` failures are translated into these by the COM layer so
call sites never deal with raw :class:`comtypes.COMError`.
"""


class JuiaError(Exception):
    """Base class for all juia errors."""


class ApplicationNotAttachedError(JuiaError):
    """An app-scoped locator was resolved while its Application is unattached."""


class ApplicationStillRunningError(JuiaError):
    """A new attach/start was attempted while the launched process still runs."""


class ProcessNotFoundError(JuiaError):
    """No running process matched the requested pid or executable image."""


class ElementNotFoundError(JuiaError):
    """No element matched the given criteria within the timeout."""


class ElementAmbiguousError(JuiaError):
    """More than one element matched a strict single-element query."""


class PatternNotSupportedError(JuiaError):
    """The requested control pattern is not supported by the element."""


class PropertyNotSupportedError(JuiaError):
    """The requested element property is not supported by the element."""


class ElementNotAvailableError(JuiaError):
    """The element is no longer available (e.g. its window was closed)."""


class ElementNotEnabledError(JuiaError):
    """The element is disabled and cannot be interacted with."""


class NoClickablePointError(JuiaError):
    """The element does not expose a clickable point."""


class WaitTimeoutError(JuiaError):
    """A :meth:`~juia.element.Element.wait_until` condition was not satisfied
    within the timeout."""


class UiaTimeoutError(JuiaError):
    """A UIA operation timed out."""


class ComCallError(JuiaError):
    """An untranslated COM failure occurred during a UIA call."""
