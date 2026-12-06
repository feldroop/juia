"""Slider control."""

from juia.element import Element


class Slider(Element):
    """A slider. Exposes the RangeValue pattern."""

    # TODO: aren't a few functions from the pattern missing?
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
    def is_read_only(self) -> bool:
        return self.patterns.range_value.is_read_only
