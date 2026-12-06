"""Typed exceptions for simple-uia.

Native COM ``HRESULT`` failures are translated into these by the COM layer so
call sites never deal with raw :class:`comtypes.COMError`.
"""

from __future__ import annotations


class SimpleUiaError(Exception):
    """Base class for all simple-uia errors."""


class ElementNotFoundError(SimpleUiaError):
    """No element matched the given criteria within the timeout."""


class ElementAmbiguousError(SimpleUiaError):
    """More than one element matched a strict single-element query."""


class PatternNotSupportedError(SimpleUiaError):
    """The requested control pattern is not supported by the element."""


class ElementNotAvailableError(SimpleUiaError):
    """The element is no longer available (e.g. its window was closed)."""


class ElementNotEnabledError(SimpleUiaError):
    """The element is disabled and cannot be interacted with."""


class NoClickablePointError(SimpleUiaError):
    """The element does not expose a clickable point."""


class UiaTimeoutError(SimpleUiaError):
    """A UIA operation timed out."""


class ComCallError(SimpleUiaError):
    """An untranslated COM failure occurred during a UIA call."""
