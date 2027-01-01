"""Synthesized keyboard input on virtual keys and text.

A thin, explicit keyboard-control API that injects into whatever has keyboard
focus. It never changes focus itself; see `juia.element.Element.enter` for
typing into a UIA element (which focuses first and optionally clears it).

Chords are delivered atomically. Per-keystroke pacing and the drain delay after
`tap`, `hotkey`, and `type` are configured through
`juia.config.keyboard.default_pause` and `juia.config.keyboard.after_input_delay`;
`press` and `release` (and `holding`) do not drain.

See `docs/decisions/input-synthesis.md` for implementation notes.
"""

import logging
import time
from contextlib import contextmanager
from enum import IntEnum
from typing import TYPE_CHECKING

from juia import _observe, config
from juia._com import input as _input

_log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Generator


class Key(IntEnum):
    """Win32 virtual-key codes.

    Used with the `juia.keyboard` module and the `KeySequence` builder. Values
    are the raw virtual-key codes; aliases such as `ENTER = RETURN` and
    `CTRL = CONTROL` are provided for convenience.
    """

    def __repr__(self) -> str:
        return f"Key.{self.name}"

    # Mouse buttons (rarely sent as keyboard input, but defined for completeness).
    LBUTTON = 0x01
    RBUTTON = 0x02
    CANCEL = 0x03
    MBUTTON = 0x04
    XBUTTON1 = 0x05
    XBUTTON2 = 0x06

    BACK = 0x08
    TAB = 0x09
    CLEAR = 0x0C
    RETURN = 0x0D
    ENTER = 0x0D  # alias of RETURN

    SHIFT = 0x10
    CONTROL = 0x11
    CTRL = 0x11  # alias of CONTROL
    MENU = 0x12  # Alt
    ALT = 0x12  # alias of MENU
    PAUSE = 0x13
    CAPITAL = 0x14
    CAPSLOCK = 0x14  # alias of CAPITAL
    KANA = 0x15
    HANGEUL = 0x15
    HANGUL = 0x15
    IME_ON = 0x16
    JUNJA = 0x17
    FINAL = 0x18
    HANJA = 0x19
    KANJI = 0x19
    IME_OFF = 0x1A
    ESCAPE = 0x1B
    ESC = 0x1B  # alias of ESCAPE
    CONVERT = 0x1C
    NONCONVERT = 0x1D
    ACCEPT = 0x1E
    MODECHANGE = 0x1F

    SPACE = 0x20
    PRIOR = 0x21
    PAGE_UP = 0x21  # alias of PRIOR
    NEXT = 0x22
    PAGE_DOWN = 0x22  # alias of NEXT
    END = 0x23
    HOME = 0x24
    LEFT = 0x25
    UP = 0x26
    RIGHT = 0x27
    DOWN = 0x28
    SELECT = 0x29
    PRINT = 0x2A
    EXECUTE = 0x2B
    SNAPSHOT = 0x2C
    PRINT_SCREEN = 0x2C  # alias of SNAPSHOT
    INSERT = 0x2D
    DELETE = 0x2E
    HELP = 0x2F

    # 0x30-0x39: digit keys '0'-'9' (use ord('0')..ord('9') directly).
    KEY_0 = 0x30
    KEY_1 = 0x31
    KEY_2 = 0x32
    KEY_3 = 0x33
    KEY_4 = 0x34
    KEY_5 = 0x35
    KEY_6 = 0x36
    KEY_7 = 0x37
    KEY_8 = 0x38
    KEY_9 = 0x39

    # 0x41-0x5A: letter keys 'A'-'Z' (use ord('A')..ord('Z') directly).
    KEY_A = 0x41
    KEY_B = 0x42
    KEY_C = 0x43
    KEY_D = 0x44
    KEY_E = 0x45
    KEY_F = 0x46
    KEY_G = 0x47
    KEY_H = 0x48
    KEY_I = 0x49
    KEY_J = 0x4A
    KEY_K = 0x4B
    KEY_L = 0x4C
    KEY_M = 0x4D
    KEY_N = 0x4E
    KEY_O = 0x4F
    KEY_P = 0x50
    KEY_Q = 0x51
    KEY_R = 0x52
    KEY_S = 0x53
    KEY_T = 0x54
    KEY_U = 0x55
    KEY_V = 0x56
    KEY_W = 0x57
    KEY_X = 0x58
    KEY_Y = 0x59
    KEY_Z = 0x5A

    LWIN = 0x5B
    RWIN = 0x5C
    APPS = 0x5D

    SLEEP = 0x5F

    NUMPAD0 = 0x60
    NUMPAD1 = 0x61
    NUMPAD2 = 0x62
    NUMPAD3 = 0x63
    NUMPAD4 = 0x64
    NUMPAD5 = 0x65
    NUMPAD6 = 0x66
    NUMPAD7 = 0x67
    NUMPAD8 = 0x68
    NUMPAD9 = 0x69
    MULTIPLY = 0x6A
    ADD = 0x6B
    SEPARATOR = 0x6C
    SUBTRACT = 0x6D
    DECIMAL = 0x6E
    DIVIDE = 0x6F

    F1 = 0x70
    F2 = 0x71
    F3 = 0x72
    F4 = 0x73
    F5 = 0x74
    F6 = 0x75
    F7 = 0x76
    F8 = 0x77
    F9 = 0x78
    F10 = 0x79
    F11 = 0x7A
    F12 = 0x7B
    F13 = 0x7C
    F14 = 0x7D
    F15 = 0x7E
    F16 = 0x7F
    F17 = 0x80
    F18 = 0x81
    F19 = 0x82
    F20 = 0x83
    F21 = 0x84
    F22 = 0x85
    F23 = 0x86
    F24 = 0x87

    NUMLOCK = 0x90
    SCROLL = 0x91
    SCROLLLOCK = 0x91  # alias of SCROLL

    LSHIFT = 0xA0
    RSHIFT = 0xA1
    LCONTROL = 0xA2
    LCTRL = 0xA2  # alias of LCONTROL
    RCONTROL = 0xA3
    RCTRL = 0xA3  # alias of RCONTROL
    LMENU = 0xA4
    LALT = 0xA4  # alias of LMENU
    RMENU = 0xA5
    RALT = 0xA5  # alias of RMENU

    BROWSER_BACK = 0xA6
    BROWSER_FORWARD = 0xA7
    BROWSER_REFRESH = 0xA8
    BROWSER_STOP = 0xA9
    BROWSER_SEARCH = 0xAA
    BROWSER_FAVORITES = 0xAB
    BROWSER_HOME = 0xAC

    VOLUME_MUTE = 0xAD
    VOLUME_DOWN = 0xAE
    VOLUME_UP = 0xAF
    MEDIA_NEXT_TRACK = 0xB0
    MEDIA_PREV_TRACK = 0xB1
    MEDIA_STOP = 0xB2
    MEDIA_PLAY_PAUSE = 0xB3
    LAUNCH_MAIL = 0xB4
    LAUNCH_MEDIA_SELECT = 0xB5
    LAUNCH_APP1 = 0xB6
    LAUNCH_APP2 = 0xB7

    OEM_1 = 0xBA  # ';:' on US keyboard
    OEM_PLUS = 0xBB  # '+'/'='
    OEM_COMMA = 0xBC  # ','
    OEM_MINUS = 0xBD  # '-'/'_'
    OEM_PERIOD = 0xBE  # '.'
    OEM_2 = 0xBF  # '/?'
    OEM_3 = 0xC0  # '`~'
    OEM_4 = 0xDB  # '[{'
    OEM_5 = 0xDC  # '\|'
    OEM_6 = 0xDD  # ']}'
    OEM_7 = 0xDE  # '\'"'
    OEM_8 = 0xDF
    OEM_102 = 0xE2  # '<>' or '\|' on non-US keyboards
    ICO_HELP = 0xE3
    ICO_00 = 0xE4
    PROCESSKEY = 0xE5
    ICO_CLEAR = 0xE6
    PACKET = 0xE7

    OEM_RESET = 0xE9
    OEM_JUMP = 0xEA
    OEM_PA1 = 0xEB
    OEM_PA2 = 0xEC
    OEM_PA3 = 0xED
    OEM_WSCTRL = 0xEE
    OEM_CUSEL = 0xEF
    OEM_ATTN = 0xF0
    OEM_FINISH = 0xF1
    OEM_COPY = 0xF2
    OEM_AUTO = 0xF3
    OEM_ENLW = 0xF4
    OEM_BACKTAB = 0xF5

    ATTN = 0xF6
    CRSEL = 0xF7
    EXSEL = 0xF8
    EREOF = 0xF9
    PLAY = 0xFA
    ZOOM = 0xFB
    NONAME = 0xFC
    PA1 = 0xFD
    OEM_CLEAR = 0xFE


#: Highest character code whose `VkKeyScan` result is used; higher chars always
#: use the `KEYEVENTF_UNICODE` fallback.
_UNICODE_FALLBACK_FLOOR = 0xFE


def _settle() -> None:
    if config.keyboard.after_input_delay > 0:
        time.sleep(config.keyboard.after_input_delay)


def _pace(pause: float) -> None:
    if pause > 0:
        time.sleep(pause)


def _effective_pause(pause: float | None) -> float:
    return config.keyboard.default_pause if pause is None else pause


# -- Single-key primitives ---------------------------------------------------


def press(key: Key) -> None:
    """Press and hold `key`.

    A low-level primitive for spans that outlive a single call (see `holding`):
    it does not wait for the input queue to drain and does not change focus.
    """
    _observe.before_physical_action()
    _input.send_keyboard_events([_input._keyboard_input(int(key))])


def release(key: Key) -> None:
    """Release `key`.

    Pairs with `press`; it does not wait for the input queue to drain and does
    not change focus.
    """
    _observe.before_physical_action()
    _input.send_keyboard_events([_input._keyboard_input(int(key), flags=_input.KEYEVENTF_KEYUP)])


def tap(key: Key, *, pause: float | None = None) -> None:
    """Press and release `key` once atomically, then wait for the input queue to drain.

    `pause` is accepted for API symmetry but does not pace anything, since a tap
    is a single keystroke; it is applied before the drain. When omitted,
    `config.keyboard.default_pause` is used. No implicit focus.
    """
    effective_pause = _effective_pause(pause)
    vk = int(key)
    _log.debug("keyboard tap key=%s pause=%s", key.name, effective_pause)
    _observe.before_physical_action()
    _input.send_keyboard_events(
        [
            _input._keyboard_input(vk),
            _input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP),
        ]
    )
    _pace(effective_pause)
    _settle()


@contextmanager
def holding(*keys: Key) -> Generator[None]:
    """Press all `keys` on entry and release them in reverse order on exit.

    Use for modifier-held spans that span multiple subsequent calls, e.g.:

    ```
    with keyboard.holding(Key.CONTROL):
        keyboard.tap(Key.KEY_C)
    ```

    Keys are released even if the body raises.
    """
    for key in keys:
        press(key)
    try:
        yield
    finally:
        for key in reversed(keys):
            release(key)


# -- Chords ------------------------------------------------------------------

# TODO: is hotkey a good name? Why not just chord?
def hotkey(*keys: Key, pause: float | None = None) -> None:
    """Send a chord, e.g. `hotkey(Key.CONTROL, Key.KEY_C)`, atomically.

    All keys are pressed in order, the last key is tapped, and all keys are
    released in reverse order as one indivisible action, so other input cannot
    interleave with the chord. `pause` is applied before the drain and defaults
    to `config.keyboard.default_pause`. Does nothing when no keys are given. No
    implicit focus.
    """
    if not keys:
        return
    effective_pause = _effective_pause(pause)
    vks = [int(k) for k in keys]
    chord = "+".join(Key(vk).name for vk in vks)
    _log.debug("keyboard hotkey %s (one atomic batch, pause=%s)", chord, effective_pause)
    _observe.before_physical_action()
    events = [_input._keyboard_input(vk) for vk in vks]
    last = vks[-1]
    events.append(_input._keyboard_input(last, flags=_input.KEYEVENTF_KEYUP))
    events.extend(
        _input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP) for vk in reversed(vks[:-1])
    )
    _input.send_keyboard_events(events)
    _pace(effective_pause)
    _settle()


# -- Text typing -------------------------------------------------------------


def _char_events(character: str) -> list[_input._INPUT]:
    """Build the down/up `INPUT` pair for one character.

    Uses `VkKeyScan` first (real virtual key + modifiers) so ASCII-range
    chars land as real keystrokes (needed for shortcuts like Ctrl+S); falls back
    to `KEYEVENTF_UNICODE` for chars above 0xFE or when `VkKeyScan` cannot
    translate the char (layout-independent, immune to dead keys/IME).
    """
    code = _input.vk_key_scan(character)
    if ord(character) <= _UNICODE_FALLBACK_FLOOR and code != -1:
        vk = code & 0xFF
        mods = (code >> 8) & 0xFF
        mod_vks: list[int] = []
        if mods & 0x01:
            mod_vks.append(int(Key.LSHIFT))
        if mods & 0x02:
            mod_vks.append(int(Key.LCONTROL))
        if mods & 0x04:
            mod_vks.append(int(Key.LMENU))
        events = [_input._keyboard_input(vk) for vk in mod_vks]
        events.append(_input._keyboard_input(vk))
        events.append(_input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP))
        events.extend(
            _input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP) for vk in reversed(mod_vks)
        )
        return events
    scan = ord(character)
    return [
        _input._keyboard_input(0, scan=scan, flags=_input.KEYEVENTF_UNICODE),
        _input._keyboard_input(
            0, scan=scan, flags=_input.KEYEVENTF_UNICODE | _input.KEYEVENTF_KEYUP
        ),
    ]


# TODO: let's choose another name to not shadow type()
def type(text: str, *, pause: float | None = None) -> None:
    """Type `text` into whatever has keyboard focus, one character at a time.

    Each character's press and release are delivered atomically. `\\n` types
    `Key.RETURN`; `\\r\\n` and lone `\\r` are normalized to `\\n` first.
    Characters producible by the current keyboard layout are typed as real
    virtual-key presses, so application shortcuts observe them. Characters
    above U+00FE or not producible by the current layout use layout-independent
    Unicode input. `pause` is applied between keystrokes and defaults to
    `config.keyboard.default_pause`. The call waits for the input queue to
    drain after the last character. No implicit focus.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    effective_pause = _effective_pause(pause)
    _log.debug(
        "keyboard type %d char(s) pause=%s text=%r",
        len(normalized),
        effective_pause,
        normalized,
    )
    _observe.before_physical_action()
    first = True
    for character in normalized:
        if not first and effective_pause > 0:
            time.sleep(effective_pause)
        first = False
        if character == "\n":
            vk = int(Key.RETURN)
            _input.send_keyboard_events(
                [
                    _input._keyboard_input(vk),
                    _input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP),
                ]
            )
        else:
            _input.send_keyboard_events(_char_events(character))
    _settle()
