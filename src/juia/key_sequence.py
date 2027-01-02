"""Declarative key-sequence builder.

A `KeySequence` is an immutable specification of a sequence of keyboard actions
(chords, text, sequential key taps). It performs no input until resolved by
`juia.element.Element.enter`.

Usage:

```
element.enter(
    KeySequence()
    .chord(Key.CONTROL, Key.KEY_A)
    .text("hello")
    .keys(Key.ENTER)
)
```

Start from `KeySequence()` (empty) and append steps with `chord`, `text`, and
`keys`; each returns a new `KeySequence`.

See `docs/decisions/input-synthesis.md` for implementation notes.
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
    keys: tuple[Key, ...]


_Step = _ChordStep | _TextStep | _KeysStep


@dataclass(frozen=True, slots=True)
class KeySequence:
    """An immutable specification of a keyboard input sequence.

    Start from `KeySequence()` (empty) and append steps with `chord`, `text`,
    and `keys`; each returns a new `KeySequence`. Resolve it with
    `Element.enter`.
    """

    _steps: tuple[_Step, ...] = ()

    def chord(self, *keys: Key | int) -> KeySequence:
        """Append a chord: hold all keys, tap the last, release in reverse order.

        For example, `chord(Key.CONTROL, Key.KEY_C)` is Ctrl+C. The chord is
        delivered atomically when the sequence is resolved. `keys` are
        `juia.keyboard.Key` members or raw virtual-key codes that correspond to
        one. Raises `ValueError` if no keys are given or a code is not a known
        virtual key.
        """
        if not keys:
            raise ValueError("chord() requires at least one key")
        return KeySequence(_steps=(*self._steps, _ChordStep(keys=_coerce_keys("chord()", keys))))

    def text(self, text: str) -> KeySequence:
        """Append text to type.

        Line endings are normalized and newlines are typed as `Key.RETURN`.
        Characters above U+00FE or not producible by the current keyboard
        layout are delivered as Unicode input; other characters are delivered
        as real virtual-key presses.
        """
        return KeySequence(_steps=(*self._steps, _TextStep(text=text)))

    def keys(self, *keys: Key | int) -> KeySequence:
        """Append sequential key taps (press and release each, without holding).

        `keys` are `juia.keyboard.Key` members or raw virtual-key codes that
        correspond to one. Raises `ValueError` if no keys are given or a code is
        not a known virtual key.
        """
        if not keys:
            raise ValueError("keys() requires at least one key")
        return KeySequence(_steps=(*self._steps, _KeysStep(keys=_coerce_keys("keys()", keys))))


def _coerce_keys(method: str, keys: tuple[Key | int, ...]) -> tuple[Key, ...]:
    """Coerce raw virtual-key codes to `Key`, with method context."""
    try:
        return tuple(Key(int(key)) for key in keys)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{method}: {exc}") from exc
