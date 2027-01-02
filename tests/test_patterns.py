"""Shared behaviour of pattern capability objects."""

from typing import TYPE_CHECKING

import pytest

from juia.patterns.invoke import InvokePattern
from juia.patterns.range_value import RangeValuePattern
from juia.patterns.toggle import TogglePattern
from juia.patterns.value import ValuePattern
from juia.patterns.window import WindowPattern

if TYPE_CHECKING:
    from juia.patterns._base import _Pattern


@pytest.mark.parametrize(
    "pattern_cls",
    [InvokePattern, ValuePattern, TogglePattern, RangeValuePattern, WindowPattern],
)
def test_pattern_construction_is_internal(pattern_cls: type[_Pattern]) -> None:
    with pytest.raises(TypeError, match=r"obtained from element\.patterns"):
        pattern_cls()


def test_from_native_stores_native_pattern_and_element() -> None:
    native = object()
    element = object()
    pattern = InvokePattern._from_native(native, element)  # ty: ignore[invalid-argument-type] - fake native element/element
    assert pattern._native_pattern is native
    assert pattern._element is element
