"""Unit tests for Element.enter / Element.enter_text / Element.focus.

Uses a fake Uia and monkeypatches the keyboard module so no real input is
injected; asserts the focus/clear/type delegation is correct.
"""

import pytest

from juia import ExpectationError, WaitConfig, config, keyboard
from juia.element import Element
from juia.enums import PatternId
from juia.exceptions import PatternNotSupportedError
from juia.key_sequence import KeySequence


class FakeUia:
    """Minimal fake Uia for Element.enter tests."""

    def __init__(self, *, supports_value: bool = False) -> None:
        self._supports_value = supports_value
        self.focus_calls: list[object] = []

    def set_focus(self, element: object) -> None:
        self.focus_calls.append(element)


class FakePatterns:
    """Fake Patterns accessor that records ValuePattern usage."""

    def __init__(self, *, supports_value: bool, clear_after_reads: int | None = 0) -> None:
        self._supports_value = supports_value
        self._clear_after_reads = clear_after_reads
        self._pending_clear: str | None = None
        self._reads_since_clear = 0
        self._value = "initial"
        self.set_value_calls: list[str] = []
        self.value = FakeValuePattern(self)

    def supports(self, pattern_id: PatternId) -> bool:
        return pattern_id is PatternId.VALUE and self._supports_value

    def _set_value(self, value: str) -> None:
        self.set_value_calls.append(value)
        self._pending_clear = value
        self._reads_since_clear = 0

    def _read_value(self) -> str:
        if self._pending_clear is not None:
            self._reads_since_clear += 1
            if (
                self._clear_after_reads is not None
                and self._reads_since_clear > self._clear_after_reads
            ):
                self._value = self._pending_clear
                self._pending_clear = None
        return self._value


class FakeValuePattern:
    """Fake ValuePattern with optional async application of set_value."""

    def __init__(self, patterns: FakePatterns) -> None:
        self._patterns = patterns

    @property
    def value(self) -> str:
        return self._patterns._read_value()

    def set_value(self, value: str) -> None:
        self._patterns._set_value(value)


def _element(*, supports_value: bool = False, clear_after_reads: int | None = 0) -> Element:
    uia = FakeUia(supports_value=supports_value)
    element = Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - fake native element
    element._patterns = FakePatterns(  # ty: ignore[invalid-assignment] - partial Patterns test double
        supports_value=supports_value,
        clear_after_reads=clear_after_reads,
    )
    return element


def _make_enterable(
    monkeypatch: pytest.MonkeyPatch,
    *,
    supports_value: bool = False,
    clear_after_reads: int | None = 0,
) -> tuple[Element, list[str], list[list[int]]]:
    """Return (element, type_calls, chord_calls) with keyboard monkeypatched."""
    element = _element(supports_value=supports_value, clear_after_reads=clear_after_reads)
    type_calls: list[str] = []
    chord_calls: list[list[int]] = []
    tap_calls: list[int] = []
    monkeypatch.setattr(
        keyboard,
        "type_text",
        lambda text, *, pause=0.0: type_calls.append(text),  # noqa: ARG005 - unused pause arg
    )
    monkeypatch.setattr(
        keyboard,
        "chord",
        lambda *keys, pause=0.0: chord_calls.append(list(keys)),  # noqa: ARG005 - unused pause arg
    )
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005 - unused pause arg
    )
    monkeypatch.setattr(config.keyboard, "default_pause", 0.0)
    return element, type_calls, chord_calls


def test_enter_focuses_first(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch)
    element.enter(KeySequence().text("hi"))
    assert len(element._uia.focus_calls) == 1  # ty: ignore[missing-attribute] - attribute on test fake


def test_enter_text_calls_keyboard_type_text(monkeypatch: pytest.MonkeyPatch) -> None:
    element, type_calls, _ = _make_enterable(monkeypatch)
    element.enter_text("hello world")
    assert type_calls == ["hello world"]


def test_enter_chord_calls_keyboard_chord(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, chord_calls = _make_enterable(monkeypatch)
    element.enter(KeySequence().chord(keyboard.Key.CONTROL, keyboard.Key.KEY_C))
    assert chord_calls == [[int(keyboard.Key.CONTROL), int(keyboard.Key.KEY_C)]]


def test_enter_keys_calls_keyboard_tap(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch)
    tap_calls: list[int] = []
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005 - unused pause arg
    )
    element.enter(KeySequence().keys(keyboard.Key.ENTER, keyboard.Key.TAB))
    assert tap_calls == [int(keyboard.Key.ENTER), int(keyboard.Key.TAB)]


def test_enter_mixed_sequence(monkeypatch: pytest.MonkeyPatch) -> None:
    element, type_calls, chord_calls = _make_enterable(monkeypatch)
    tap_calls: list[int] = []
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005 - unused pause arg
    )

    element.enter(
        KeySequence()
        .chord(keyboard.Key.CONTROL, keyboard.Key.KEY_A)
        .text("hello")
        .keys(keyboard.Key.ENTER)
    )
    assert chord_calls == [[int(keyboard.Key.CONTROL), int(keyboard.Key.KEY_A)]]
    assert type_calls == ["hello"]
    assert tap_calls == [int(keyboard.Key.ENTER)]


def test_enter_clear_before_none_clears_if_value_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=True)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[missing-attribute] - attribute on test fake
    element.enter_text("hello", clear_before=None)
    assert set_value_calls == [""]


def test_enter_clear_before_none_skips_clear_if_no_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=False)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[missing-attribute] - attribute on test fake
    element.enter_text("hello", clear_before=None)
    assert set_value_calls == []


def test_enter_clear_before_false_never_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=True)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[missing-attribute] - attribute on test fake
    element.enter_text("hello", clear_before=False)
    assert set_value_calls == []


def test_enter_clear_before_true_raises_without_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=False)
    with pytest.raises(PatternNotSupportedError):
        element.enter_text("hello", clear_before=True)


def test_enter_clear_before_true_clears_with_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=True)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[missing-attribute] - attribute on test fake
    element.enter_text("hello", clear_before=True)
    assert set_value_calls == [""]


def test_enter_waits_for_async_clear_before_typing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "expect", WaitConfig(1.0, 0.001))
    element, _, _ = _make_enterable(monkeypatch, supports_value=True, clear_after_reads=1)
    observed: list[tuple[str, str]] = []
    monkeypatch.setattr(
        keyboard,
        "type_text",
        lambda text, *, pause=0.0: observed.append((text, element.patterns.value.value)),  # noqa: ARG005 - unused pause arg
    )

    element.enter_text("hello")

    assert observed == [("hello", "")]


def test_enter_raises_if_clear_never_becomes_observable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "expect", WaitConfig(0.0, 0.001))
    element, type_calls, _ = _make_enterable(
        monkeypatch, supports_value=True, clear_after_reads=None
    )

    with pytest.raises(ExpectationError, match="to have value"):
        element.enter_text("hello")

    assert type_calls == []


def test_focus_calls_uia_set_focus() -> None:
    element = _element()
    element.focus()
    assert len(element._uia.focus_calls) == 1  # ty: ignore[missing-attribute] - attribute on test fake
