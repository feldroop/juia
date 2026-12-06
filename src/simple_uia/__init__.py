"""simple-uia: a modern, statically-typed Windows UI Automation library."""

from simple_uia import keyboard, mouse
from simple_uia.conditions import (
    Match,
    NameContains,
    NameIs,
    NameMatches,
)
from simple_uia.controls import Button, CheckBox, TextBox, Window
from simple_uia.desktop import Desktop
from simple_uia.element import Element
from simple_uia.enums import ControlType, Key, PatternId, PropertyId, ToggleState, TreeScope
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
from simple_uia.geometry import Point, Rectangle
from simple_uia.key_sequence import KeySequence
from simple_uia.locator import Locator
from simple_uia.mouse import MouseButton
from simple_uia.subtree import TreeNode, collect_subtree, render_subtree, write_subtree
from simple_uia.timing import (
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
    "Desktop",
    "Element",
    "ElementAmbiguousError",
    "ElementNotAvailableError",
    "ElementNotEnabledError",
    "ElementNotFoundError",
    "FixedDelay",
    "Key",
    "KeySequence",
    "Locator",
    "Match",
    "MouseButton",
    "NameContains",
    "NameIs",
    "NameMatches",
    "NoClickablePointError",
    "NoWait",
    "PatternId",
    "PatternNotSupportedError",
    "Point",
    "Poll",
    "PropertyId",
    "Rectangle",
    "SimpleUiaError",
    "TextBox",
    "ToggleState",
    "TreeNode",
    "TreeScope",
    "UiaTimeoutError",
    "WaitStrategy",
    "Window",
    "collect_subtree",
    "default_find_all_wait",
    "default_find_wait",
    "keyboard",
    "mouse",
    "render_subtree",
    "write_subtree",
]
