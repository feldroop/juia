"""Shared construction and state for control pattern capability objects."""

from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from juia._com.uia import NativeElement
    from juia.element import Element


class _Pattern:
    """Internal base holding the native pattern handle and owning element."""

    _native_pattern: NativeElement
    _element: Element

    def __init__(self) -> None:
        raise TypeError(f"{type(self).__name__} instances are obtained from element.patterns.")

    @classmethod
    def _from_native(cls, native_pattern: NativeElement, element: Element) -> Self:
        pattern = cls.__new__(cls)
        pattern._native_pattern = native_pattern
        pattern._element = element
        return pattern
