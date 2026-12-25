"""Control pattern capability objects.

Each pattern is a standalone class composing an :class:`~juia.element.Element`.
They are created lazily via the :class:`~juia.patterns.registry.Patterns`
accessor, never through inheritance.
"""

from juia.patterns.invoke import InvokePattern
from juia.patterns.range_value import RangeValuePattern
from juia.patterns.registry import Patterns
from juia.patterns.toggle import TogglePattern
from juia.patterns.value import ValuePattern
from juia.patterns.window import WindowPattern

__all__ = [
    "InvokePattern",
    "Patterns",
    "RangeValuePattern",
    "TogglePattern",
    "ValuePattern",
    "WindowPattern",
]
