"""Unit tests for the synthesized-keyboard module.

The low-level Win32 primitives in ``juia._com.input`` are monkeypatched so
these tests run anywhere (no real input injection) and can assert exactly which
events would be sent to ``SendInput``.
"""

import pytest

from juia import config, keyboard
from juia._com import input as win_input
from juia.keyboard import Key


class FakeInput:
    """Records SendInput batches and simulates VkKeyScan."""

    def __init__(self, *, vk_scan: int | None = None) -> None:
        self.sent: list[list[win_input._INPUT]] = []
        self._vk_scan = vk_scan

    def send_keyboard_events(self, events: list[win_input._INPUT]) -> None:
        self.sent.append(list(events))

    def vk_key_scan(self, character: str) -> int:
        if self._vk_scan is not None:
            return self._vk_scan
        # Default: pretend every char maps to its lowercase ord + no modifiers.
        return ord(character.lower())

    # Re-expose the flag constants + _keyboard_input builder the module reads.
    KEYEVENTF_KEYUP = win_input.KEYEVENTF_KEYUP
    KEYEVENTF_UNICODE = win_input.KEYEVENTF_UNICODE
    KEYEVENTF_EXTENDEDKEY = win_input.KEYEVENTF_EXTENDEDKEY
    KEYEVENTF_SCANCODE = win_input.KEYEVENTF_SCANCODE

    def _keyboard_input(self, vk: int, scan: int = 0, flags: int = 0) -> win_input._INPUT:
        return win_input._keyboard_input(vk, scan=scan, flags=flags)


def _sent_vk_flags(fake: FakeInput) -> list[list[tuple[int, int, int]]]:
    """Extract ``(vk, scan, flags)`` tuples from each recorded batch."""
    return [[(e.ki.wVk, e.ki.wScan, e.ki.dwFlags) for e in batch] for batch in fake.sent]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeInput:
    fake = FakeInput()
    monkeypatch.setattr(keyboard, "_input", fake)
    monkeypatch.setattr(config.keyboard, "after_input_delay", 0.0)
    monkeypatch.setattr(config.keyboard, "default_pause", 0.0)
    return fake


def test_press_sends_single_keydown(fake: FakeInput) -> None:
    keyboard.press(Key.CONTROL)
    assert _sent_vk_flags(fake) == [[(int(Key.CONTROL), 0, 0)]]


def test_release_sends_single_keyup(fake: FakeInput) -> None:
    keyboard.release(Key.CONTROL)
    assert _sent_vk_flags(fake) == [[(int(Key.CONTROL), 0, win_input.KEYEVENTF_KEYUP)]]


def test_tap_sends_down_up_as_one_batch(fake: FakeInput) -> None:
    keyboard.tap(Key.ENTER)
    vk = int(Key.ENTER)
    assert _sent_vk_flags(fake) == [[(vk, 0, 0), (vk, 0, win_input.KEYEVENTF_KEYUP)]]


def test_hotkey_sends_chord_as_one_batch(fake: FakeInput) -> None:
    keyboard.hotkey(Key.CONTROL, Key.KEY_C)
    ctrl, c = int(Key.CONTROL), int(Key.KEY_C)
    up = win_input.KEYEVENTF_KEYUP
    # Ctrl down, C down, C up, Ctrl up -- all in one batch.
    assert _sent_vk_flags(fake) == [[(ctrl, 0, 0), (c, 0, 0), (c, 0, up), (ctrl, 0, up)]]


def test_hotkey_empty_is_noop(fake: FakeInput) -> None:
    keyboard.hotkey()
    assert fake.sent == []


def test_hotkey_single_key_is_tap(fake: FakeInput) -> None:
    keyboard.hotkey(Key.F5)
    vk = int(Key.F5)
    up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [[(vk, 0, 0), (vk, 0, up)]]


def test_hotkey_three_keys(fake: FakeInput) -> None:
    keyboard.hotkey(Key.CONTROL, Key.SHIFT, Key.KEY_S)
    ctrl, shift, s = int(Key.CONTROL), int(Key.SHIFT), int(Key.KEY_S)
    up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [
        [
            (ctrl, 0, 0),
            (shift, 0, 0),
            (s, 0, 0),
            (s, 0, up),
            (shift, 0, up),
            (ctrl, 0, up),
        ]
    ]


def test_holding_presses_and_releases_in_reverse(fake: FakeInput) -> None:
    with keyboard.holding(Key.CONTROL, Key.SHIFT):
        pass
    ctrl, shift = int(Key.CONTROL), int(Key.SHIFT)
    up = win_input.KEYEVENTF_KEYUP
    # Pressed in order, released in reverse.
    assert _sent_vk_flags(fake) == [
        [(ctrl, 0, 0)],
        [(shift, 0, 0)],
        [(shift, 0, up)],
        [(ctrl, 0, up)],
    ]


def test_holding_releases_even_on_exception(fake: FakeInput) -> None:
    with pytest.raises(RuntimeError, match="boom"), keyboard.holding(Key.CONTROL):
        raise RuntimeError("boom")
    ctrl = int(Key.CONTROL)
    up = win_input.KEYEVENTF_KEYUP
    # Must have released the key despite the exception.
    assert (ctrl, 0, up) in _sent_vk_flags(fake)[-1]


def test_type_ascii_uses_vk_key_scan(fake: FakeInput) -> None:
    # VkKeyScan returns the VK for 'a' (=0x41) with no modifiers.
    fake._vk_scan = int(Key.KEY_A)
    keyboard.type("a")
    vk = int(Key.KEY_A)
    up = win_input.KEYEVENTF_KEYUP
    # Down + up as one batch, no modifiers.
    assert _sent_vk_flags(fake) == [[(vk, 0, 0), (vk, 0, up)]]


def test_type_ascii_with_shift(fake: FakeInput) -> None:
    # VkKeyScan returns the VK for 'A' with shift modifier (high byte bit 0).
    fake._vk_scan = int(Key.KEY_A) | (0x01 << 8)
    keyboard.type("A")
    vk = int(Key.KEY_A)
    shift = int(Key.LSHIFT)
    up = win_input.KEYEVENTF_KEYUP
    # Shift down, A down, A up, Shift up -- all in one batch.
    assert _sent_vk_flags(fake) == [[(shift, 0, 0), (vk, 0, 0), (vk, 0, up), (shift, 0, up)]]


def test_type_unicode_fallback_for_high_codepoint(fake: FakeInput) -> None:
    # A char above 0xFE should use KEYEVENTF_UNICODE regardless of VkKeyScan.
    fake._vk_scan = -1
    keyboard.type("é")
    code = ord("é")
    u = win_input.KEYEVENTF_UNICODE
    up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [[(0, code, u), (0, code, u | up)]]


def test_type_unicode_fallback_when_vkkeyscan_returns_minus_one(fake: FakeInput) -> None:
    fake._vk_scan = -1
    # 'x' is below 0xFE, but VkKeyScan says -1, so unicode fallback.
    keyboard.type("x")
    code = ord("x")
    u = win_input.KEYEVENTF_UNICODE
    up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [[(0, code, u), (0, code, u | up)]]


def test_type_newline_becomes_return(fake: FakeInput) -> None:
    fake._vk_scan = int(Key.KEY_H)  # for 'h'
    keyboard.type("hi\n")
    h = int(Key.KEY_H)
    ret = int(Key.RETURN)
    up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [
        [(h, 0, 0), (h, 0, up)],  # 'h'
        [(h, 0, 0), (h, 0, up)],  # 'i' (same VK; fake)
        [(ret, 0, 0), (ret, 0, up)],  # '\n' -> RETURN
    ]


def test_type_normalizes_crlf(fake: FakeInput) -> None:
    fake._vk_scan = -1  # unicode fallback
    keyboard.type("a\r\nb")
    a_code = ord("a")
    b_code = ord("b")
    ret = int(Key.RETURN)
    u = win_input.KEYEVENTF_UNICODE
    up = win_input.KEYEVENTF_KEYUP
    vk_up = win_input.KEYEVENTF_KEYUP
    assert _sent_vk_flags(fake) == [
        [(0, a_code, u), (0, a_code, u | up)],
        [(ret, 0, 0), (ret, 0, vk_up)],
        [(0, b_code, u), (0, b_code, u | up)],
    ]


def test_pause_between_keystrokes(fake: FakeInput, monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(keyboard.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(config.keyboard, "after_input_delay", 0.0)
    fake._vk_scan = int(Key.KEY_A)

    keyboard.type("ab", pause=0.02)
    # One pause between the two chars; no drain (after_input_delay=0).
    assert sleeps == [0.02]


def test_type_reads_default_pause_from_config_at_call_time(
    fake: FakeInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(keyboard.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(config.keyboard, "after_input_delay", 0.0)
    config.keyboard.default_pause = 0.03
    fake._vk_scan = int(Key.KEY_A)

    keyboard.type("ab")

    assert sleeps == [0.03]
