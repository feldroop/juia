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
        .chord(Key.CONTROL, Key.A)
        .text("hello")
        .keys(Key.ENTER)
    )

Start from ``KeySequence()`` (empty) and append steps with
:meth:`chord`, :meth:`text`, :meth:`keys`; each returns a new
:class:`KeySequence` (the builder is immutable).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class _ChordStep:
    keys: tuple[int, ...]  # virtual-key codes; all held, last is tapped


@dataclass(frozen=True, slots=True)
class _TextStep:
    text: str


@dataclass(frozen=True, slots=True)
class _KeysStep:
    keys: tuple[int, ...]  # sequential taps (press+release each, no holding)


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

        ``chord(Key.CONTROL, Key.C)`` is Ctrl+C. Sent as one atomic
        ``SendInput`` batch at resolution time.
        """
        if not keys:
            raise ValueError("chord() requires at least one key")
        return KeySequence(steps=(*self.steps, _ChordStep(keys=tuple(int(k) for k in keys))))

    def text(self, text: str) -> KeySequence:
        """Append text to type (VkKeyScan-first unicode fallback, auto-split ``\\n``)."""
        return KeySequence(steps=(*self.steps, _TextStep(text=text)))

    def keys(self, *keys: int) -> KeySequence:
        """Append sequential key taps (press+release each, no holding)."""
        if not keys:
            raise ValueError("keys() requires at least one key")
        return KeySequence(steps=(*self.steps, _KeysStep(keys=tuple(int(k) for k in keys))))
