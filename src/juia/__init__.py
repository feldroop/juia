"""juia: a modern, statically-typed Windows UI Automation library."""

from juia import keyboard, mouse
from juia.conditions import (
    Match,
    NameContains,
    NameMatches,
)
from juia.controls import Button, CheckBox, TextBox, Window
from juia.element import Element
from juia.enums import ControlType, Key, PatternId, PropertyId, ToggleState, TreeScope
from juia.exceptions import (
    ComCallError,
    ElementAmbiguousError,
    ElementNotAvailableError,
    ElementNotEnabledError,
    ElementNotFoundError,
    JuiaError,
    NoClickablePointError,
    PatternNotSupportedError,
    UiaTimeoutError,
    WaitTimeoutError,
)
from juia.geometry import Point, Rectangle
from juia.key_sequence import KeySequence
from juia.locator import Locator, desktop
from juia.mouse import MouseButton
from juia.subtree import TreeNode, collect_subtree, render_subtree, write_subtree
from juia.timing import (
    FixedDelay,
    NoWait,
    Poll,
    WaitStrategy,
    default_find_all_wait,
    default_find_wait,
)

__all__ = [
    "Button",
    "CheckBox",
    "ComCallError",
    "ControlType",
    "Element",
    "ElementAmbiguousError",
    "ElementNotAvailableError",
    "ElementNotEnabledError",
    "ElementNotFoundError",
    "FixedDelay",
    "JuiaError",
    "Key",
    "KeySequence",
    "Locator",
    "Match",
    "MouseButton",
    "NameContains",
    "NameMatches",
    "NoClickablePointError",
    "NoWait",
    "PatternId",
    "PatternNotSupportedError",
    "Point",
    "Poll",
    "PropertyId",
    "Rectangle",
    "TextBox",
    "ToggleState",
    "TreeNode",
    "TreeScope",
    "UiaTimeoutError",
    "WaitStrategy",
    "WaitTimeoutError",
    "Window",
    "collect_subtree",
    "default_find_all_wait",
    "default_find_wait",
    "desktop",
    "keyboard",
    "mouse",
    "render_subtree",
    "write_subtree",
]
