"""Invoke pattern."""

from __future__ import annotations

from simple_uia._com.errors import com_call
from simple_uia._com.uia import NativeElement


class InvokePattern:
    """Wraps ``IUIAutomationInvokePattern``."""

    def __init__(self, native_pattern: NativeElement) -> None:
        self._native = native_pattern

    def invoke(self) -> None:
        """Invoke the control (e.g. click a button)."""
        com_call(self._native.Invoke)
