"""Unit tests for Element.enter / Element.enter_text / Element.focus.

Uses a fake Uia and monkeypatches the keyboard module so no real input is
injected; asserts the focus/clear/type delegation is correct.
"""

import pytest

from juia import keyboard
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

    def __init__(self, *, supports_value: bool) -> None:
        self._supports_value = supports_value
        self.set_value_calls: list[str] = []

    def supports(self, pattern_id: PatternId) -> bool:
        return pattern_id is PatternId.VALUE and self._supports_value

    @property
    def value(self) -> FakeValuePattern:
        return FakeValuePattern(self.set_value_calls)


class FakeValuePattern:
    """Fake ValuePattern."""

    def __init__(self, set_value_calls: list[str]) -> None:
        self._set_value_calls = set_value_calls

    def set_value(self, value: str) -> None:
        self._set_value_calls.append(value)


def _element(*, supports_value: bool = False) -> Element:
    uia = FakeUia(supports_value=supports_value)
    element = Element(uia, {"fake": True})  # ty: ignore[invalid-argument-type]
    # Replace the real Patterns accessor with a fake (no COM needed).
    element._patterns = FakePatterns(supports_value=supports_value)  # ty: ignore[invalid-assignment]
    return element


def _make_enterable(
    monkeypatch: pytest.MonkeyPatch, *, supports_value: bool = False
) -> tuple[Element, list[str], list[list[int]]]:
    """Return (element, type_calls, hotkey_calls) with keyboard monkeypatched."""
    element = _element(supports_value=supports_value)
    # Monkeypatch keyboard functions to record calls.
    type_calls: list[str] = []
    hotkey_calls: list[list[int]] = []
    tap_calls: list[int] = []
    monkeypatch.setattr(
        keyboard,
        "type",
        lambda text, *, pause=0.0: type_calls.append(text),  # noqa: ARG005
    )
    monkeypatch.setattr(
        keyboard,
        "hotkey",
        lambda *keys, pause=0.0: hotkey_calls.append(list(keys)),  # noqa: ARG005
    )
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005
    )
    monkeypatch.setattr(keyboard, "default_pause", 0.0)
    return element, type_calls, hotkey_calls


def test_enter_focuses_first(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch)
    element.enter(KeySequence().text("hi"))
    assert len(element._uia.focus_calls) == 1  # ty: ignore[unresolved-attribute]


def test_enter_text_calls_keyboard_type(monkeypatch: pytest.MonkeyPatch) -> None:
    element, type_calls, _ = _make_enterable(monkeypatch)
    element.enter_text("hello world")
    assert type_calls == ["hello world"]


def test_enter_chord_calls_keyboard_hotkey(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, hotkey_calls = _make_enterable(monkeypatch)
    element.enter(KeySequence().chord(keyboard.Key.CONTROL, keyboard.Key.KEY_C))
    assert hotkey_calls == [[int(keyboard.Key.CONTROL), int(keyboard.Key.KEY_C)]]


def test_enter_keys_calls_keyboard_tap(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch)
    tap_calls: list[int] = []
    # Re-patch tap to capture calls.
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005
    )
    element.enter(KeySequence().keys(keyboard.Key.ENTER, keyboard.Key.TAB))
    assert tap_calls == [int(keyboard.Key.ENTER), int(keyboard.Key.TAB)]


def test_enter_mixed_sequence(monkeypatch: pytest.MonkeyPatch) -> None:
    element, type_calls, hotkey_calls = _make_enterable(monkeypatch)
    tap_calls: list[int] = []
    monkeypatch.setattr(
        keyboard,
        "tap",
        lambda key, *, pause=0.0: tap_calls.append(int(key)),  # noqa: ARG005
    )

    element.enter(
        KeySequence()
        .chord(keyboard.Key.CONTROL, keyboard.Key.KEY_A)
        .text("hello")
        .keys(keyboard.Key.ENTER)
    )
    assert hotkey_calls == [[int(keyboard.Key.CONTROL), int(keyboard.Key.KEY_A)]]
    assert type_calls == ["hello"]
    assert tap_calls == [int(keyboard.Key.ENTER)]


def test_enter_clear_before_none_clears_if_value_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=True)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[unresolved-attribute]
    element.enter_text("hello", clear_before=None)
    assert set_value_calls == [""]


def test_enter_clear_before_none_skips_clear_if_no_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=False)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[unresolved-attribute]
    element.enter_text("hello", clear_before=None)
    assert set_value_calls == []


def test_enter_clear_before_false_never_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    element, _, _ = _make_enterable(monkeypatch, supports_value=True)
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[unresolved-attribute]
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
    set_value_calls: list[str] = element._patterns.set_value_calls  # ty: ignore[unresolved-attribute]
    element.enter_text("hello", clear_before=True)
    assert set_value_calls == [""]


def test_focus_calls_uia_set_focus() -> None:
    element = _element()
    element.focus()
    assert len(element._uia.focus_calls) == 1  # ty: ignore[unresolved-attribute]
