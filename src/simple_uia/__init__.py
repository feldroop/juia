"""simple-uia: a modern, statically-typed Windows UI Automation library."""

from __future__ import annotations

from simple_uia.conditions import (
    Match,
    NameContains,
    NameIs,
    NameMatches,
)
from simple_uia.controls import Button, CheckBox, Control, TextBox, Window
from simple_uia.desktop import Desktop
from simple_uia.element import Element
from simple_uia.enums import ControlType, PatternId, PropertyId, ToggleState, TreeScope
from simple_uia.exceptions import (
    ComCallError,
    ElementAmbiguousError,
    ElementNotAvailableError,
    ElementNotEnabledError,
    ElementNotFoundError,
    NoClickablePointError,
    PatternNotSupportedError,
    SimpleUiaError,
    UiaTimeoutError,
)
from simple_uia.geometry import Rectangle
from simple_uia.timing import (
    FixedDelay,
    NoWait,
    Poll,
    WaitStrategy,
    default_child_wait,
    default_children_wait,
)

__all__ = [
    "Button",
    "CheckBox",
    "ComCallError",
    "Control",
    "ControlType",
    "Desktop",
    "Element",
    "ElementAmbiguousError",
    "ElementNotAvailableError",
    "ElementNotEnabledError",
    "ElementNotFoundError",
    "FixedDelay",
    "Match",
    "NameContains",
    "NameIs",
    "NameMatches",
    "NoClickablePointError",
    "NoWait",
    "PatternId",
    "PatternNotSupportedError",
    "Poll",
    "PropertyId",
    "Rectangle",
    "SimpleUiaError",
    "TextBox",
    "ToggleState",
    "TreeScope",
    "UiaTimeoutError",
    "WaitStrategy",
    "Window",
    "default_child_wait",
    "default_children_wait",
]
