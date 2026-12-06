"""Synthesized keyboard input on raw virtual keys / strings.

A thin, explicit keyboard-control API modelled on FlaUI's ``Keyboard`` (and
avoiding pywinauto's mixed ``SendInput``/``keybd_event`` and string-grammar
design). It operates purely on virtual keys and characters; see
:meth:`~simple_uia.element.Element.enter` for typing into a UIA element (which
focuses first and optionally clears).

Design notes (see ``DESIGN.md`` and ``research/keyboard-input-research.md`` for
the full rationale):

* Key events go through the modern, batched ``SendInput`` (see
  :mod:`simple_uia._com.input`), never the deprecated ``keybd_event``.
* A whole chord (modifier-down ... key-down ... key-up ... modifier-up) is sent
  as a single ``SendInput`` call so the OS delivers it atomically -- neither
  pywinauto nor FlaUI batch chords, which is a correctness gap we close.
* For ``type(str)``: ``VkKeyScan`` first (so ASCII-range chars land as real
  virtual keys, which shortcuts like Ctrl+S need), ``KEYEVENTF_UNICODE``
  fallback for non-translatable chars (layout-independent, immune to dead
  keys/IME).
* No implicit focus. Callers focus explicitly (via :meth:`Element.focus`) if
  they need to; :meth:`Element.enter` does it for the element-typing case.
* Two timing knobs: per-keystroke ``pause`` (pacing, default 0.0) and a
  per-call ``after_input_delay`` drain (default 0.05s, mirrors the mouse side).
"""

import time
from contextlib import contextmanager
from typing import TYPE_CHECKING

from simple_uia._com import input as _input
from simple_uia.enums import Key

if TYPE_CHECKING:
    from collections.abc import Iterator

#: Seconds to wait between each keystroke within a sequence (pacing). Default
#: off (0.0); set higher only when an app genuinely needs slow typing.
default_pause: float = 0.0

#: Seconds to wait after an action for the OS input queue to be processed.
#: Mirrors the mouse side's ``after_input_delay`` and FlaUI's
#: ``Wait.UntilInputIsProcessed``. Bounded and adjustable; set to ``0.0`` to
#: disable.
after_input_delay: float = 0.05

#: Surrogate-range start; chars at/above this use the ``KEYEVENTF_UNICODE``
#: path unconditionally (VkKeyScan cannot translate them).
_UNICODE_FALLBACK_FLOOR = 0xFE


def _settle() -> None:
    if after_input_delay > 0:
        time.sleep(after_input_delay)


def _pace(pause: float) -> None:
    if pause > 0:
        time.sleep(pause)


# -- Single-key primitives ---------------------------------------------------


def press(key: Key) -> None:
    """Press (and hold) ``key``. No focus, no drain (mid-sequence primitive)."""
    _input.send_keyboard_events([_input._keyboard_input(int(key))])


def release(key: Key) -> None:
    """Release ``key``. No focus, no drain (mid-sequence primitive)."""
    _input.send_keyboard_events([_input._keyboard_input(int(key), flags=_input.KEYEVENTF_KEYUP)])


def tap(key: Key, *, pause: float = default_pause) -> None:
    """Press and release ``key`` once, as one atomic batch, then drain.

    ``pause`` here is not used for pacing (a tap is a single keystroke) but is
    accepted for API symmetry; it is applied *before* the drain.
    """
    vk = int(key)
    _input.send_keyboard_events(
        [
            _input._keyboard_input(vk),
            _input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP),
        ]
    )
    _pace(pause)
    _settle()


@contextmanager
def holding(*keys: Key) -> Iterator[None]:
    """Press all ``keys`` on enter, release them (reverse order) on exit.

    Use for modifier-held spans that span multiple subsequent calls, e.g.::

        with keyboard.holding(Key.CONTROL):
            keyboard.tap(Key.C)
    """
    for key in keys:
        press(key)
    try:
        yield
    finally:
        for key in reversed(keys):
            release(key)


# -- Chords ------------------------------------------------------------------


def hotkey(*keys: Key, pause: float = default_pause) -> None:
    """Send a chord (e.g. ``hotkey(Key.CONTROL, Key.C)``) as one atomic batch.

    All keys are pressed in order, the last key is tapped, then all keys are
    released in reverse order -- all within a single ``SendInput`` call so the
    OS cannot interleave other input between the modifier-down and the key-up.
    """
    if not keys:
        return
    vks = [int(k) for k in keys]
    events = [_input._keyboard_input(vk) for vk in vks]
    last = vks[-1]
    events.append(_input._keyboard_input(last, flags=_input.KEYEVENTF_KEYUP))
    for vk in reversed(vks[:-1]):
        events.append(_input._keyboard_input(vk, flags=_input.KEYEVENTF_KEYUP))
    _input.send_keyboard_events(events)
    _pace(pause)
    _settle()


# -- Text typing -------------------------------------------------------------


def _char_events(character: str) -> list[_input._INPUT]:
    """Build the down/up ``INPUT`` pair for one character.

    Uses ``VkKeyScan`` first (real virtual key + modifiers) so ASCII-range
    chars land as real keystrokes (needed for shortcuts like Ctrl+S); falls back
    to ``KEYEVENTF_UNICODE`` for chars above 0xFE or when ``VkKeyScan`` cannot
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
    # Unicode fallback: VK_PACKET via KEYEVENTF_UNICODE.
    scan = ord(character)
    return [
        _input._keyboard_input(0, scan=scan, flags=_input.KEYEVENTF_UNICODE),
        _input._keyboard_input(
            0, scan=scan, flags=_input.KEYEVENTF_UNICODE | _input.KEYEVENTF_KEYUP
        ),
    ]


def type(text: str, *, pause: float = default_pause) -> None:
    """Type ``text``, one character at a time, into whatever has keyboard focus.

    Each character's down/up pair is sent as one atomic ``SendInput`` batch.
    ``\\n`` in the text becomes a :attr:`Key.RETURN` tap; ``\\r\\n`` is normalized
    to ``\\n`` first. ``pause`` is applied between each keystroke.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    first = True
    for character in normalized:
        if not first and pause > 0:
            time.sleep(pause)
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
