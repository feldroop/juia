"""Declarative key-sequence builder.

A :class:`KeySequence` is an immutable specification of a sequence of keyboard
actions (chords, text, sequential key taps). It performs no input until resolved
by :meth:`~juia.element.Element.enter`, which focuses the element,
optionally clears it, then translates the sequence into ``SendInput`` batches.

This mirrors the spec-vs-live split used elsewhere in the library (cf.
:class:`~juia.locator.Locator`): build a spec, resolve it explicitly.

Usage::

    element.enter(
        KeySequence()
        .chord(Key.CONTROL, Key.KEY_A)
        .text("hello")
        .keys(Key.ENTER)
    )

Start from ``KeySequence()`` (empty) and append steps with
:meth:`chord`, :meth:`text`, :meth:`keys`; each returns a new
:class:`KeySequence` (the builder is immutable).
"""

from dataclasses import dataclass

from juia.keyboard import Key


@dataclass(frozen=True, slots=True)
class _ChordStep:
    keys: tuple[Key, ...]  # all held, last is tapped


@dataclass(frozen=True, slots=True)
class _TextStep:
    text: str


@dataclass(frozen=True, slots=True)
class _KeysStep:
    keys: tuple[Key, ...]  # sequential taps (press+release each, no holding)


# A single step in a sequence. Discriminated union of the three step types.
Step = _ChordStep | _TextStep | _KeysStep


@dataclass(frozen=True, slots=True)
class KeySequence:
    """An immutable specification of a keyboard input sequence.

    Start from ``KeySequence()`` (empty) and append steps with
    :meth:`chord`, :meth:`text`, :meth:`keys`; each returns a new
    :class:`KeySequence`. Resolve it with
    :meth:`Element.enter <juia.element.Element.enter>`.
    """

    steps: tuple[Step, ...] = ()

    def chord(self, *keys: int) -> KeySequence:
        """Append a chord: hold all keys, tap the last, release in reverse.

        ``chord(Key.CONTROL, Key.KEY_C)`` is Ctrl+C. Sent as one atomic
        ``SendInput`` batch at resolution time. ``keys`` are
        :class:`~juia.keyboard.Key` members or raw VK codes that exist in it.
        """
        if not keys:
            raise ValueError("chord() requires at least one key")
        return KeySequence(steps=(*self.steps, _ChordStep(keys=_coerce_keys("chord()", keys))))

    def text(self, text: str) -> KeySequence:
        """Append text to type (VkKeyScan-first unicode fallback, auto-split ``\\n``)."""
        return KeySequence(steps=(*self.steps, _TextStep(text=text)))

    def keys(self, *keys: int) -> KeySequence:
        """Append sequential key taps (press+release each, no holding).

        ``keys`` are :class:`~juia.keyboard.Key` members or raw VK codes
        that exist in it.
        """
        if not keys:
            raise ValueError("keys() requires at least one key")
        return KeySequence(steps=(*self.steps, _KeysStep(keys=_coerce_keys("keys()", keys))))


def _coerce_keys(method: str, keys: tuple[int, ...]) -> tuple[Key, ...]:
    """Coerce raw virtual-key codes to :class:`Key`, with method context."""
    try:
        return tuple(Key(int(key)) for key in keys)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{method}: {exc}") from exc
