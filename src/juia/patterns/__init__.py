"""Control pattern capability objects.

Typed capabilities for UIA control patterns, accessed through an element's
`patterns` accessor.

See `docs/decisions/uia-access.md` for implementation notes.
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
