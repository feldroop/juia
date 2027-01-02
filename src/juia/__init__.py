"""juia: a modern, statically-typed Windows UI Automation library."""

import logging

from juia import config, draw, keyboard, mouse, win32
from juia._com.dpi import enable_process_dpi_awareness as _enable_process_dpi_awareness
from juia.application import Application
from juia.conditions import Contains, IgnoreCase, Matches, StringMatch
from juia.controls import Button, CheckBox, Edit, Slider, Window
from juia.draw import Color
from juia.element import Element
from juia.enums import (
    AnnotationType,
    ControlType,
    FillType,
    HeadingLevel,
    LandmarkType,
    LegacyIAccessiblePropertyId,
    LiveSetting,
    OrientationType,
    PatternId,
    PropertyId,
    TreeScope,
    VisualEffects,
)
from juia.exceptions import (
    ApplicationNotAttachedError,
    ApplicationStartError,
    ApplicationStillRunningError,
    ComCallError,
    ElementAmbiguousError,
    ElementCountError,
    ElementNotAvailableError,
    ElementNotEnabledError,
    ElementNotFoundError,
    ExpectationError,
    JuiaError,
    NativeWindowError,
    NativeWindowNotAvailableError,
    NativeWindowTimeoutError,
    NoClickablePointError,
    NotSupportedError,
    PatternNotSupportedError,
    ProcessAccessDeniedError,
    ProcessNotFoundError,
    PropertyNotSupportedError,
    ScreenshotExpectationError,
    UiaTimeoutError,
    WaitTimeoutError,
)
from juia.expect import ElementExpectation, expect
from juia.geometry import Point, Rectangle
from juia.key_sequence import KeySequence
from juia.keyboard import Key
from juia.locator import Locator
from juia.mouse import MouseButton, WheelDirection
from juia.patterns.toggle import ToggleState
from juia.subtree import TreeNode, render_subtree, write_subtree
from juia.timing import PollResult, WaitConfig, WaitDefaults, poll

# Process-wide DPI awareness is a one-shot setting that Windows requires before
# any window is created; importing juia is the earliest point we control.
# Without it, UIA, mouse input and GDI use virtualized coordinates on scaled
# multi-monitor setups. See `juia._com.dpi`.
_enable_process_dpi_awareness()

# Satisfy the stdlib's "no valid handler" guidance for
# applications that do not configure logging.
logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "AnnotationType",
    "Application",
    "ApplicationNotAttachedError",
    "ApplicationStartError",
    "ApplicationStillRunningError",
    "Button",
    "CheckBox",
    "Color",
    "ComCallError",
    "Contains",
    "ControlType",
    "Edit",
    "Element",
    "ElementAmbiguousError",
    "ElementCountError",
    "ElementExpectation",
    "ElementNotAvailableError",
    "ElementNotEnabledError",
    "ElementNotFoundError",
    "ExpectationError",
    "FillType",
    "HeadingLevel",
    "IgnoreCase",
    "JuiaError",
    "Key",
    "KeySequence",
    "LandmarkType",
    "LegacyIAccessiblePropertyId",
    "LiveSetting",
    "Locator",
    "Matches",
    "MouseButton",
    "NativeWindowError",
    "NativeWindowNotAvailableError",
    "NativeWindowTimeoutError",
    "NoClickablePointError",
    "NotSupportedError",
    "OrientationType",
    "PatternId",
    "PatternNotSupportedError",
    "Point",
    "PollResult",
    "ProcessAccessDeniedError",
    "ProcessNotFoundError",
    "PropertyId",
    "PropertyNotSupportedError",
    "Rectangle",
    "ScreenshotExpectationError",
    "Slider",
    "StringMatch",
    "ToggleState",
    "TreeNode",
    "TreeScope",
    "UiaTimeoutError",
    "VisualEffects",
    "WaitConfig",
    "WaitDefaults",
    "WaitTimeoutError",
    "WheelDirection",
    "Window",
    "config",
    "draw",
    "expect",
    "keyboard",
    "mouse",
    "poll",
    "render_subtree",
    "win32",
    "write_subtree",
]
