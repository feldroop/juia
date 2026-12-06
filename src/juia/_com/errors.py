"""Translation of native COM failures into typed juia exceptions.

This is a plain collaborator (a function), not a base class, in keeping with the
composition-over-inheritance principle.
"""

import ctypes
import logging
from typing import TYPE_CHECKING

from comtypes import COMError

from juia.exceptions import (
    ComCallError,
    ElementNotAvailableError,
    ElementNotEnabledError,
    JuiaError,
    NoClickablePointError,
    NotSupportedError,
    UiaTimeoutError,
)

_log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Callable

# Native UIA HRESULT values (from UIAutomationCore.h).
_UIA_E_ELEMENTNOTENABLED = -0x7FFBFE00  # 0x80040200
_UIA_E_ELEMENTNOTAVAILABLE = -0x7FFBFDFF  # 0x80040201
_UIA_E_NOCLICKABLEPOINT = -0x7FFBFDFE  # 0x80040202
_UIA_E_PROXYASSEMBLYNOTLOADED = -0x7FFBFDFD  # 0x80040203
_UIA_E_NOTSUPPORTED = -0x7FFBFDFC  # 0x80040204
_UIA_E_TIMEOUT = -0x7FECEAFB  # 0x80131505
_UIA_E_INVALIDOPERATION = -0x7FECEAF7  # 0x80131509

#: Known UIA HRESULT -> (typed exception, concise human description).
#:
#: We deliberately supply our own descriptions: providers sometimes return a
#: generic COM text for a UIA-specific code (for example, the text for
#: ``UIA_E_ELEMENTNOTAVAILABLE`` is frequently the unrelated "An event was
#: unable to invoke any of the subscribers").
_UIA_ERRORS: dict[int, tuple[type[JuiaError], str]] = {
    _UIA_E_ELEMENTNOTENABLED: (ElementNotEnabledError, "element is not enabled"),
    _UIA_E_ELEMENTNOTAVAILABLE: (
        ElementNotAvailableError,
        "element is no longer available (it was removed or its window closed)",
    ),
    _UIA_E_NOCLICKABLEPOINT: (NoClickablePointError, "element has no clickable point"),
    _UIA_E_PROXYASSEMBLYNOTLOADED: (
        ComCallError,
        "a client-side UI Automation provider assembly could not be loaded",
    ),
    _UIA_E_NOTSUPPORTED: (NotSupportedError, "operation is not supported by the element"),
    _UIA_E_TIMEOUT: (UiaTimeoutError, "UI Automation operation timed out"),
    _UIA_E_INVALIDOPERATION: (ComCallError, "invalid UI Automation operation"),
}


def _as_signed_hresult(hresult: int) -> int:
    """Normalize an HRESULT to its signed 32-bit representation."""
    return ctypes.c_int32(hresult).value


def _message(hresult: int, exc: COMError, context: str | None) -> tuple[type[JuiaError], str]:
    """Return the exception class and a compact, readable message."""
    known = _UIA_ERRORS.get(hresult)
    if known is not None:
        exception_cls, description = known
    else:
        exception_cls = ComCallError
        description = exc.text or "UI Automation call failed"
    message = f"{description} (HRESULT 0x{hresult & 0xFFFFFFFF:08X})"
    if context:
        message = f"{context}: {message}"
    return exception_cls, message


def com_call[T](func: Callable[[], T], *, context: str | None = None) -> T:
    """Invoke ``func`` and translate any :class:`COMError` into a typed error.

    All native UIA calls should be routed through this so that call sites raise
    juia exceptions rather than raw COM errors.

    ``context`` is an optional short description of the attempted operation
    (e.g. ``"while invoking Button(...)"``); it is prefixed to the message so
    failed tests show what was being done. A few readable words are better than
    a bare verb -- the exception type already carries most of the meaning.
    """
    try:
        return func()
    except COMError as exc:
        hresult = _as_signed_hresult(exc.hresult)
        exception_cls, message = _message(hresult, exc, context)
        translated = exception_cls(message)
        _log.debug(
            "Native call failed hresult=0x%08X -> %s",
            hresult & 0xFFFFFFFF,
            type(translated).__name__,
        )
        raise translated from exc
    except ValueError as exc:
        # comtypes raises a bare ValueError when a method is called through a
        # null COM pointer (for example a stale element or an unsupported
        # pattern returned as a null IUnknown). Treat it as an unavailable
        # element rather than leaking a ValueError from the COM layer.
        if "NULL COM pointer" not in str(exc):
            raise
        message = "element is no longer available (null COM pointer)"
        if context:
            message = f"{context}: {message}"
        _log.debug("Native call failed on a null COM pointer -> ElementNotAvailableError")
        raise ElementNotAvailableError(message) from exc
