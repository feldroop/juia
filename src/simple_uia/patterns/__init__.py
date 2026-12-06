"""Control pattern capability objects.

Each pattern is a standalone class composing an :class:`~simple_uia.element.Element`.
They are created lazily via the :class:`~simple_uia.patterns.registry.Patterns`
accessor, never through inheritance.
"""

from simple_uia.patterns.invoke import InvokePattern
from simple_uia.patterns.registry import Patterns
from simple_uia.patterns.toggle import TogglePattern
from simple_uia.patterns.value import ValuePattern

__all__ = ["InvokePattern", "Patterns", "TogglePattern", "ValuePattern"]
