"""Declarative key-sequence builder.

A :class:`KeySequence` is an immutable specification of a sequence of keyboard
actions (chords, text, sequential key taps). It performs no input until resolved
by :meth:`~simple_uia.element.Element.enter`, which focuses the element,
optionally clears it, then translates the sequence into ``SendInput`` batches.

This mirrors the spec-vs-live split used elsewhere in the library (cf.
:class:`~simple_uia.locator.Locator`): build a spec, resolve it explicitly.

Usage::

    element.enter(
        KeySequence.chord(Key.CONTROL, Key.A)
        .text("hello")
        .keys(Key.ENTER)
    )

``KeySequence.chord(...)`` / ``KeySequence.text(...)`` / ``KeySequence.keys(...)``
create a new one-step sequence; calling the same methods on an instance appends
a step and returns a new sequence.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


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


class _SequenceMethod:
    """A descriptor that works both as a classmethod and an instance method.

    Called on the class (``KeySequence.chord(...)``) it builds a new empty
    :class:`KeySequence` and appends a step; called on an instance
    (``seq.chord(...)``) it appends a step to that instance. Both return a new
    :class:`KeySequence` (the builder is immutable).
    """

    def __init__(self, build: Callable[..., KeySequence]) -> None:
        self._build = build
        self.__doc__ = build.__doc__
        self.__name__ = getattr(build, "__name__", "step")

    def __set_name__(self, owner: type, name: str) -> None:
        self.__name__ = name

    def __get__(
        self, instance: KeySequence | None, owner: type | None = None
    ) -> Callable[..., KeySequence]:
        build = self._build

        if instance is None:
            # Class-level access: start from an empty sequence.

            def classmethod_call(*args: object) -> KeySequence:
                return build(KeySequence(steps=()), *args)  # type: ignore[arg-type]

            classmethod_call.__doc__ = self.__doc__
            classmethod_call.__name__ = self.__name__
            return classmethod_call

        # Instance-level access: append to this instance.
        def method_call(*args: object) -> KeySequence:
            return build(instance, *args)  # type: ignore[arg-type]

        method_call.__doc__ = self.__doc__
        method_call.__name__ = self.__name__
        return method_call


@dataclass(frozen=True, slots=True)
class KeySequence:
    """An immutable specification of a keyboard input sequence.

    Start with :class:`KeySequence` (empty) and append steps with
    :meth:`chord`, :meth:`text`, :meth:`keys`; each returns a new
    :class:`KeySequence`. Resolve it with
    :meth:`Element.enter <simple_uia.element.Element.enter>`.
    """

    steps: tuple[Step, ...] = ()

    @_SequenceMethod
    def chord(self: KeySequence, *keys: int) -> KeySequence:
        """Append a chord: hold all keys, tap the last, release in reverse.

        ``chord(Key.CONTROL, Key.C)`` is Ctrl+C. Sent as one atomic
        ``SendInput`` batch at resolution time.
        """
        if not keys:
            raise ValueError("chord() requires at least one key")
        return KeySequence(steps=(*self.steps, _ChordStep(keys=tuple(int(k) for k in keys))))

    @_SequenceMethod
    def text(self: KeySequence, text: str) -> KeySequence:
        """Append text to type (VkKeyScan-first unicode fallback, auto-split ``\\n``)."""
        return KeySequence(steps=(*self.steps, _TextStep(text=text)))

    @_SequenceMethod
    def keys(self: KeySequence, *keys: int) -> KeySequence:
        """Append sequential key taps (press+release each, no holding)."""
        if not keys:
            raise ValueError("keys() requires at least one key")
        return KeySequence(steps=(*self.steps, _KeysStep(keys=tuple(int(k) for k in keys))))
