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
    UiaTimeoutError,
)

_log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Callable

# Native UIA HRESULT values.
_UIA_E_ELEMENTNOTENABLED = -0x7FFBFE00  # 0x80040200
_UIA_E_ELEMENTNOTAVAILABLE = -0x7FFBFDFF  # 0x80040201
_UIA_E_NOCLICKABLEPOINT = -0x7FFBFDFE  # 0x80040202
_UIA_E_TIMEOUT = -0x7FECEAFB  # 0x80131505


def _as_signed_hresult(hresult: int) -> int:
    """Normalize an HRESULT to its signed 32-bit representation."""
    return ctypes.c_int32(hresult).value


def com_call[T](func: Callable[[], T]) -> T:
    """Invoke ``func`` and translate any :class:`COMError` into a typed error.

    All native UIA calls should be routed through this so that call sites raise
    juia exceptions rather than raw COM errors.
    """
    try:
        return func()
    except COMError as exc:
        hresult = _as_signed_hresult(exc.hresult)
        match hresult:
            case c if c == _UIA_E_ELEMENTNOTENABLED:
                translated: JuiaError = ElementNotEnabledError(str(exc))
            case c if c == _UIA_E_ELEMENTNOTAVAILABLE:
                translated = ElementNotAvailableError(str(exc))
            case c if c == _UIA_E_NOCLICKABLEPOINT:
                translated = NoClickablePointError(str(exc))
            case c if c == _UIA_E_TIMEOUT:
                translated = UiaTimeoutError(str(exc))
            case _:
                translated = ComCallError(str(exc))
        _log.debug(
            "Native call failed hresult=0x%08X -> %s",
            hresult & 0xFFFFFFFF,
            type(translated).__name__,
        )
        raise translated from exc
