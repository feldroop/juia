"""Unit tests for the KeySequence builder."""

import pytest

from juia.key_sequence import KeySequence, _ChordStep, _KeysStep, _TextStep
from juia.keyboard import Key


def test_empty_sequence_has_no_steps() -> None:
    seq = KeySequence()
    assert seq._steps == ()


def test_chord_appends_one_step() -> None:
    seq = KeySequence().chord(Key.CONTROL, Key.KEY_C)
    assert len(seq._steps) == 1
    assert isinstance(seq._steps[0], _ChordStep)
    assert seq._steps[0].keys == (Key.CONTROL, Key.KEY_C)


def test_text_appends_one_step() -> None:
    seq = KeySequence().text("hello")
    assert len(seq._steps) == 1
    assert isinstance(seq._steps[0], _TextStep)
    assert seq._steps[0].text == "hello"


def test_keys_appends_one_step() -> None:
    seq = KeySequence().keys(Key.ENTER, Key.TAB)
    assert len(seq._steps) == 1
    assert isinstance(seq._steps[0], _KeysStep)
    assert seq._steps[0].keys == (Key.ENTER, Key.TAB)


def test_chaining_appends_steps() -> None:
    seq = KeySequence().chord(Key.CONTROL, Key.KEY_A).text("hello").keys(Key.ENTER)
    assert len(seq._steps) == 3
    assert isinstance(seq._steps[0], _ChordStep)
    assert isinstance(seq._steps[1], _TextStep)
    assert isinstance(seq._steps[2], _KeysStep)


def test_builder_is_immable() -> None:
    seq1 = KeySequence().text("a")
    seq2 = seq1.text("b")
    assert len(seq1._steps) == 1
    assert len(seq2._steps) == 2


def test_chord_requires_at_least_one_key() -> None:
    with pytest.raises(ValueError, match="at least one key"):
        KeySequence().chord()


def test_keys_requires_at_least_one_key() -> None:
    with pytest.raises(ValueError, match="at least one key"):
        KeySequence().keys()


def test_chord_appends_to_existing() -> None:
    seq = KeySequence().text("a").chord(Key.CONTROL, Key.KEY_C)
    assert len(seq._steps) == 2
    assert isinstance(seq._steps[1], _ChordStep)


def test_text_appends_to_existing() -> None:
    seq = KeySequence().chord(Key.CONTROL, Key.KEY_A).text("replaced")
    assert len(seq._steps) == 2
    assert isinstance(seq._steps[1], _TextStep)


def test_keys_are_stored_as_enum_members() -> None:
    seq = KeySequence().chord(Key.CONTROL, Key.KEY_C)
    step = seq._steps[0]
    assert isinstance(step, _ChordStep)
    assert all(isinstance(k, Key) for k in step.keys)


def test_raw_vk_codes_are_coerced_to_key_members() -> None:
    seq = KeySequence().chord(0x11, 0x43)
    step = seq._steps[0]
    assert isinstance(step, _ChordStep)
    assert step.keys == (Key.CONTROL, Key.KEY_C)


def test_unknown_vk_code_is_rejected() -> None:
    with pytest.raises(ValueError, match=r"keys\(\): .*is not a valid Key"):
        KeySequence().keys(0x99)
