"""Unit tests for the Slider control and the RangeValue pattern wiring."""

import pytest

from juia.controls.registry import _control_class_for
from juia.controls.slider import Slider
from juia.element import Element
from juia.enums import ControlType, PatternId


class FakeRangeValueNative:
    """Duck-typed stand-in for `IUIAutomationRangeValuePattern`."""

    CurrentValue = 42.0
    CurrentIsReadOnly = False
    CurrentMaximum = 100.0
    CurrentMinimum = 0.0
    CurrentLargeChange = 10.0
    CurrentSmallChange = 1.0

    def __init__(self) -> None:
        self.set_value_calls: list[float] = []

    def SetValue(self, value: float) -> None:  # noqa: N802 - mirrors the COM method name
        self.set_value_calls.append(value)
        self.CurrentValue = float(value)


class FakeUia:
    """Minimal fake exposing what the pattern path needs."""

    def __init__(self, native_pattern: FakeRangeValueNative) -> None:
        self._native_pattern = native_pattern

    def get_pattern(self, _element: object, pattern_id: PatternId) -> object:
        return self._native_pattern if pattern_id is PatternId.RANGE_VALUE else None

    def query_pattern_interface(self, native_pattern: object, _interface_name: str) -> object:
        return native_pattern


def _slider(native_pattern: FakeRangeValueNative) -> Slider:
    slider = Slider._from_native(FakeUia(native_pattern), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    assert isinstance(slider, Element)
    return slider


def test_slider_control_type_is_registered() -> None:
    assert _control_class_for(ControlType.SLIDER) is Slider


def test_slider_value_reads_range_value_pattern() -> None:
    slider = _slider(FakeRangeValueNative())
    assert slider.value == pytest.approx(42.0)
    assert slider.minimum == pytest.approx(0.0)
    assert slider.maximum == pytest.approx(100.0)
    assert slider.large_change == pytest.approx(10.0)
    assert slider.small_change == pytest.approx(1.0)
    assert slider.is_read_only is False


def test_slider_set_value_writes_range_value_pattern() -> None:
    native_pattern = FakeRangeValueNative()
    slider = _slider(native_pattern)

    slider.set_value(99.0)

    assert native_pattern.set_value_calls == [99.0]
    assert slider.value == pytest.approx(99.0)


def test_slider_value_is_read_only() -> None:
    value_property = Slider.value
    assert isinstance(value_property, property)
    assert value_property.fset is None


def test_unsupported_range_value_raises_pattern_not_supported() -> None:
    from juia.exceptions import PatternNotSupportedError

    class NoPatternUia(FakeUia):
        def get_pattern(self, _element: object, pattern_id: PatternId) -> object:
            assert pattern_id is PatternId.RANGE_VALUE
            return None

    element = Element._from_native(NoPatternUia(FakeRangeValueNative()), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    with pytest.raises(PatternNotSupportedError):
        _ = element.patterns.range_value.value


def test_falsy_pattern_pointer_is_unsupported() -> None:
    """A null COM pointer means "unsupported", not a null-pointer crash."""
    from juia.exceptions import PatternNotSupportedError

    class NullPatternUia(FakeUia):
        def get_pattern(self, _element: object, pattern_id: PatternId) -> object:
            assert pattern_id is PatternId.RANGE_VALUE
            return 0  # comtypes represents an unsupported pattern as a falsy pointer

    element = Element._from_native(NullPatternUia(FakeRangeValueNative()), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    with pytest.raises(PatternNotSupportedError, match="RANGE_VALUE"):
        _ = element.patterns.range_value.value
