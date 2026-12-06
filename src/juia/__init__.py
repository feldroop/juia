"""juia: a modern, statically-typed Windows UI Automation library."""

from juia import draw, keyboard, mouse
from juia.conditions import Contains, IgnoreCase, Matches, StringMatch
from juia.controls import Button, CheckBox, TextBox, Window
from juia.draw import Color
from juia.element import Element
from juia.enums import (
    ControlType,
    PatternId,
    PropertyConditionFlags,
    PropertyId,
    TreeScope,
)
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
from juia.keyboard import Key
from juia.locator import Locator, desktop
from juia.mouse import MouseButton
from juia.patterns.toggle import ToggleState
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
    "Color",
    "ComCallError",
    "Contains",
    "ControlType",
    "Element",
    "ElementAmbiguousError",
    "ElementNotAvailableError",
    "ElementNotEnabledError",
    "ElementNotFoundError",
    "FixedDelay",
    "IgnoreCase",
    "JuiaError",
    "Key",
    "KeySequence",
    "Locator",
    "Matches",
    "MouseButton",
    "NoClickablePointError",
    "NoWait",
    "PatternId",
    "PatternNotSupportedError",
    "Point",
    "Poll",
    "PropertyConditionFlags",
    "PropertyId",
    "Rectangle",
    "StringMatch",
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
    "draw",
    "keyboard",
    "mouse",
    "render_subtree",
    "write_subtree",
]
