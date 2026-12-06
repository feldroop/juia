"""Slider control."""

from juia.element import Element


class Slider(Element):
    """A slider. Exposes the RangeValue pattern."""

    @property
    def value(self) -> float:
        """The current numeric value."""
        return self.patterns.range_value.value

    @value.setter
    def value(self, value: float) -> None:
        """Set the value synchronously via ``RangeValuePattern.SetValue``."""
        self.patterns.range_value.set_value(value)

    @property
    def minimum(self) -> float:
        """The minimum value the slider can take."""
        return self.patterns.range_value.minimum

    @property
    def maximum(self) -> float:
        """The maximum value the slider can take."""
        return self.patterns.range_value.maximum

    @property
    def large_change(self) -> float:
        """The value change produced by a large step (e.g. a page click)."""
        return self.patterns.range_value.large_change

    @property
    def small_change(self) -> float:
        """The value change produced by a small step (e.g. an arrow key)."""
        return self.patterns.range_value.small_change

    @property
    def is_read_only(self) -> bool:
        return self.patterns.range_value.is_read_only
