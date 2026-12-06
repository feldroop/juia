"""Unit tests for the KeySequence builder."""

import pytest

from juia.enums import Key
from juia.key_sequence import KeySequence, _ChordStep, _KeysStep, _TextStep


def test_empty_sequence_has_no_steps() -> None:
    seq = KeySequence()
    assert seq.steps == ()


def test_chord_classmethod_creates_one_step() -> None:
    seq = KeySequence.chord(Key.CONTROL, Key.KEY_C)
    assert len(seq.steps) == 1
    assert isinstance(seq.steps[0], _ChordStep)
    assert seq.steps[0].keys == (int(Key.CONTROL), int(Key.KEY_C))


def test_text_classmethod_creates_one_step() -> None:
    seq = KeySequence.text("hello")
    assert len(seq.steps) == 1
    assert isinstance(seq.steps[0], _TextStep)
    assert seq.steps[0].text == "hello"


def test_keys_classmethod_creates_one_step() -> None:
    seq = KeySequence.keys(Key.ENTER, Key.TAB)
    assert len(seq.steps) == 1
    assert isinstance(seq.steps[0], _KeysStep)
    assert seq.steps[0].keys == (int(Key.ENTER), int(Key.TAB))


def test_chaining_appends_steps() -> None:
    seq = KeySequence.chord(Key.CONTROL, Key.KEY_A).text("hello").keys(Key.ENTER)
    assert len(seq.steps) == 3
    assert isinstance(seq.steps[0], _ChordStep)
    assert isinstance(seq.steps[1], _TextStep)
    assert isinstance(seq.steps[2], _KeysStep)


def test_builder_is_immable() -> None:
    seq1 = KeySequence.text("a")
    seq2 = seq1.text("b")
    assert len(seq1.steps) == 1
    assert len(seq2.steps) == 2


def test_chord_requires_at_least_one_key() -> None:
    with pytest.raises(ValueError, match="at least one key"):
        KeySequence.chord()


def test_keys_requires_at_least_one_key() -> None:
    with pytest.raises(ValueError, match="at least one key"):
        KeySequence.keys()


def test_instance_method_chord_appends() -> None:
    seq = KeySequence.text("a").chord(Key.CONTROL, Key.KEY_C)
    assert len(seq.steps) == 2
    assert isinstance(seq.steps[1], _ChordStep)


def test_instance_method_text_appends() -> None:
    seq = KeySequence.chord(Key.CONTROL, Key.KEY_A).text("replaced")
    assert len(seq.steps) == 2
    assert isinstance(seq.steps[1], _TextStep)


def test_keys_are_converted_to_int() -> None:
    seq = KeySequence.chord(Key.CONTROL, Key.KEY_C)
    step = seq.steps[0]
    assert isinstance(step, _ChordStep)
    assert all(isinstance(k, int) for k in step.keys)
