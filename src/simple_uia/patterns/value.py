"""Value pattern."""

from typing import TYPE_CHECKING

from simple_uia._com.errors import com_call

if TYPE_CHECKING:
    from simple_uia._com.uia import NativeElement


class ValuePattern:
    """Wraps ``IUIAutomationValuePattern``."""

    def __init__(self, native_pattern: NativeElement) -> None:
        self._native = native_pattern

    @property
    def value(self) -> str:
        """The current value as a string."""
        return str(com_call(lambda: self._native.CurrentValue))

    @property
    def is_read_only(self) -> bool:
        return bool(com_call(lambda: self._native.CurrentIsReadOnly))

    def set_value(self, value: str) -> None:
        com_call(lambda: self._native.SetValue(value))
