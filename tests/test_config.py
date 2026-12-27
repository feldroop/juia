"""Unit tests for the process-wide config module and its presets."""

from juia import config
from juia.config import DelayConfig, HighlightConfig, KeyboardConfig, MouseConfig
from juia.draw import Color
from juia.timing import WaitConfig, WaitDefaults


def test_builtin_defaults() -> None:
    assert isinstance(config.waits, WaitDefaults)
    assert config.waits.find == WaitConfig()
    assert config.waits.expect == WaitConfig()
    assert config.waits.expect_screenshot == WaitConfig(interval=0.2, settle=0.2)
    assert config.waits.poll == WaitConfig()

    assert config.delays == DelayConfig()
    assert config.highlight == HighlightConfig()
    assert config.highlight.read_color is Color.GREEN
    assert config.highlight.pattern_color is Color.RED
    assert config.highlight.physical_color is Color.BLUE
    assert config.highlight.thickness == 5
    assert config.highlight.pointer_dot is True
    assert config.highlight.dot_radius == 8
    assert config.mouse == MouseConfig()
    assert config.keyboard == KeyboardConfig()


def test_make_observable_sets_highlight_delays_and_ten_second_waits() -> None:
    config.make_observable()

    assert config.highlight.enabled is True
    assert config.delays.pre_read == 0.3
    assert config.delays.pre_action == 1.0
    assert config.delays.app_start == 0.5
    assert config.delays.window_open == 1.0
    assert config.delays.window_close == 0.5

    assert config.waits.find == WaitConfig(timeout=10.0)
    assert config.waits.expect == WaitConfig(timeout=10.0)
    assert config.waits.expect_screenshot == WaitConfig(timeout=10.0, interval=0.2, settle=0.2)
    assert config.waits.poll == WaitConfig(timeout=10.0)

    # Input pacing is not part of the observation preset.
    assert config.mouse == MouseConfig()
    assert config.keyboard == KeyboardConfig()


def test_reset_restores_every_builtin_knob() -> None:
    replacement_waits = WaitDefaults(
        find=WaitConfig(1.0, 0.2),
        expect=WaitConfig(2.0, 0.3),
        expect_screenshot=WaitConfig(3.0, 0.4, 0.1),
        poll=WaitConfig(4.0, 0.5),
    )
    config.waits.find = replacement_waits.find
    config.waits.expect = replacement_waits.expect
    config.waits.expect_screenshot = replacement_waits.expect_screenshot
    config.waits.poll = replacement_waits.poll
    config.highlight.enabled = True
    config.highlight.read_color = Color.MAGENTA
    config.highlight.pattern_color = Color.CYAN
    config.highlight.physical_color = Color.YELLOW
    config.highlight.thickness = 9
    config.highlight.pointer_dot = False
    config.highlight.dot_radius = 99
    config.delays.pre_read = 9.0
    config.delays.pre_action = 9.0
    config.delays.app_start = 9.0
    config.delays.window_open = 9.0
    config.delays.window_close = 9.0
    config.mouse.after_input_delay = 9.0
    config.mouse.move_pixels_per_step = 9.0
    config.mouse.move_pixels_per_millisecond = 9.0
    config.keyboard.default_pause = 9.0
    config.keyboard.after_input_delay = 9.0

    config.reset()

    assert config.waits.find == WaitConfig()
    assert config.waits.expect == WaitConfig()
    assert config.waits.expect_screenshot == WaitConfig(interval=0.2, settle=0.2)
    assert config.waits.poll == WaitConfig()
    assert config.highlight == HighlightConfig()
    assert config.delays == DelayConfig()
    assert config.mouse == MouseConfig()
    assert config.keyboard == KeyboardConfig()


def test_presets_keep_existing_section_objects() -> None:
    waits, delays, mouse, keyboard, highlight = (
        config.waits,
        config.delays,
        config.mouse,
        config.keyboard,
        config.highlight,
    )

    config.make_observable()
    config.reset()

    assert config.waits is waits
    assert config.delays is delays
    assert config.mouse is mouse
    assert config.keyboard is keyboard
    assert config.highlight is highlight
