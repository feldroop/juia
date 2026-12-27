"""Process-wide global knobs.

All mutable process-wide settings live here: wait defaults, observation delays,
highlighting, and input pacing. Every operation reads the knob at call time, so
changing a value takes effect on the next operation.

The presets :func:`make_observable` and :func:`reset` are conveniences that
write whole configurations. They do not introduce a separate mode: there is no
flag to check, only the knob values themselves.
"""

from dataclasses import dataclass

from juia.draw import Color
from juia.timing import WaitConfig, WaitDefaults

__all__ = [
    "DelayConfig",
    "HighlightConfig",
    "KeyboardConfig",
    "MouseConfig",
    "delays",
    "highlight",
    "keyboard",
    "make_observable",
    "mouse",
    "reset",
    "waits",
]

_OBSERVABLE_TIMEOUT = 10.0
_SCREENSHOT_INTERVAL = 0.2
_SCREENSHOT_SETTLE = 0.2


@dataclass(slots=True)
class DelayConfig:
    """Observation pauses, in seconds. ``0`` disables each delay.

    ``pre_read`` and ``pre_action`` are applied after highlighting (when
    highlighting is enabled) and before the operation. The lifecycle delays are
    applied after the named transition completes.
    """

    pre_read: float = 0.0
    pre_action: float = 0.0
    app_start: float = 0.0
    window_open: float = 0.0
    window_close: float = 0.0


@dataclass(slots=True)
class MouseConfig:
    """Pacing knobs for :mod:`juia.mouse`."""

    #: Seconds to wait after an action for the OS input queue to be processed.
    after_input_delay: float = 0.05
    #: How far the cursor travels per interpolation step during stepped moves.
    move_pixels_per_step: float = 10.0
    #: Stepped-travel speed in pixels per millisecond; ``<= 0`` disables stepping.
    move_pixels_per_millisecond: float = 0.5


@dataclass(slots=True)
class KeyboardConfig:
    """Pacing knobs for :mod:`juia.keyboard`."""

    #: Seconds between each keystroke within a sequence.
    default_pause: float = 0.0
    #: Seconds to wait after an action for the OS input queue to be processed.
    after_input_delay: float = 0.05


@dataclass(slots=True)
class HighlightConfig:
    """Observation outline and pointer-marker styling."""

    #: Master switch for all observation drawing.
    enabled: bool = False
    #: Outline color for reads and window results.
    read_color: Color = Color.GREEN
    #: Outline color for UIA pattern actions and focus.
    pattern_color: Color = Color.RED
    #: Outline and dot color for physical input actions.
    physical_color: Color = Color.BLUE
    #: Outline width in pixels.
    thickness: int = 5
    #: Draw pointer dots for physical mouse actions.
    pointer_dot: bool = True
    #: Radius of pointer dots in pixels.
    dot_radius: int = 8


#: Default wait configurations, grouped by operation family.
waits = WaitDefaults()

#: Pauses before reads/actions and after application/window transitions.
delays = DelayConfig()

#: Pacing knobs for the raw mouse module.
mouse = MouseConfig()

#: Pacing knobs for the raw keyboard module.
keyboard = KeyboardConfig()

#: Observation outline and pointer-marker styling.
highlight = HighlightConfig()


def make_observable() -> None:
    """Apply the observation preset.

    Enables element highlighting, sets pauses before reads and actions and after
    application/window transitions, and raises every wait-family timeout to
    10 seconds to accommodate the added pauses. Input pacing knobs are left
    unchanged.
    """
    waits.find = WaitConfig(timeout=_OBSERVABLE_TIMEOUT)
    waits.expect = WaitConfig(timeout=_OBSERVABLE_TIMEOUT)
    waits.expect_screenshot = WaitConfig(
        timeout=_OBSERVABLE_TIMEOUT,
        interval=_SCREENSHOT_INTERVAL,
        settle=_SCREENSHOT_SETTLE,
    )
    waits.poll = WaitConfig(timeout=_OBSERVABLE_TIMEOUT)

    highlight.enabled = True
    delays.pre_read = 0.3
    delays.pre_action = 1.0
    delays.app_start = 0.5
    delays.window_open = 1.0
    delays.window_close = 0.5


def reset() -> None:
    """Restore all knobs to their built-in defaults."""
    waits.find = WaitConfig()
    waits.expect = WaitConfig()
    waits.expect_screenshot = WaitConfig(
        interval=_SCREENSHOT_INTERVAL,
        settle=_SCREENSHOT_SETTLE,
    )
    waits.poll = WaitConfig()

    highlight.enabled = False
    highlight.read_color = Color.GREEN
    highlight.pattern_color = Color.RED
    highlight.physical_color = Color.BLUE
    highlight.thickness = 5
    highlight.pointer_dot = True
    highlight.dot_radius = 8
    delays.pre_read = 0.0
    delays.pre_action = 0.0
    delays.app_start = 0.0
    delays.window_open = 0.0
    delays.window_close = 0.0

    mouse.after_input_delay = 0.05
    mouse.move_pixels_per_step = 10.0
    mouse.move_pixels_per_millisecond = 0.5
    keyboard.default_pause = 0.0
    keyboard.after_input_delay = 0.05
