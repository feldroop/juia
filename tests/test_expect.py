"""Unit tests for auto-retrying element expectations."""

import pytest

import juia.timing as timing
from juia import ElementExpectation, ExpectationError, WaitConfig, expect
from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import PropertyNotSupportedError


class StateUia:
    """Fake Uia whose properties are read from a mutable state dict."""

    def __init__(self, state: dict[object, object]) -> None:
        self.state = state
        self.get_property_calls = 0

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        self.get_property_calls += 1
        return self.state.get(property_id)

    def get_property_or_none(self, element: object, property_id: PropertyId) -> object:
        return self.get_property(element, property_id)


class ChangingUia(StateUia):
    """Fake Uia that applies state updates after a number of property reads."""

    def __init__(
        self,
        state: dict[object, object],
        *,
        after_calls: int,
        updates: dict[object, object],
    ) -> None:
        super().__init__(state)
        self._after_calls = after_calls
        self._updates = updates

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        value = super().get_property(_element, property_id)
        if self.get_property_calls >= self._after_calls:
            self.state.update(self._updates)
        return value


def _element(state: dict[object, object]) -> Element:
    return Element(StateUia(state), {"fake": True})  # ty: ignore[invalid-argument-type]


# -- Construction -------------------------------------------------------------


def test_expect_returns_element_expectation_without_reading_com() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    uia = StateUia(state)
    element = Element(uia, {"fake": True})  # ty: ignore[invalid-argument-type]

    expectation = expect(element)

    assert isinstance(expectation, ElementExpectation)
    assert uia.get_property_calls == 0


def test_expect_rejects_non_elements() -> None:
    with pytest.raises(TypeError, match="requires an Element"):
        expect(object())  # ty: ignore[invalid-argument-type]


# -- Passing assertions -------------------------------------------------------


def test_positive_property_expectations_pass() -> None:
    state: dict[object, object] = {
        PropertyId.IS_ENABLED: True,
        PropertyId.HAS_KEYBOARD_FOCUS: True,
        PropertyId.NAME: "Search",
        PropertyId.AUTOMATION_ID: "searchBox",
    }
    element = _element(state)

    expect(element).to_be_enabled(wait=WaitConfig(0.0))
    expect(element).to_have_keyboard_focus(wait=WaitConfig(0.0))
    expect(element).to_have_name("Search", wait=WaitConfig(0.0))
    expect(element).to_have_automation_id("searchBox", wait=WaitConfig(0.0))


def test_negated_property_expectations_pass() -> None:
    state: dict[object, object] = {
        PropertyId.IS_ENABLED: False,
        PropertyId.HAS_KEYBOARD_FOCUS: False,
        PropertyId.NAME: "Cancel",
        PropertyId.AUTOMATION_ID: "cancelButton",
    }
    element = _element(state)

    expect(element).not_to_be_enabled(wait=WaitConfig(0.0))
    expect(element).not_to_have_keyboard_focus(wait=WaitConfig(0.0))
    expect(element).not_to_have_name("Search", wait=WaitConfig(0.0))
    expect(element).not_to_have_automation_id("searchBox", wait=WaitConfig(0.0))


def test_expectation_polls_until_property_changes() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Loading"}
    uia = ChangingUia(
        state,
        after_calls=1,
        updates={PropertyId.NAME: "Done"},
    )
    element = Element(uia, {"fake": True})  # ty: ignore[invalid-argument-type]

    expect(element).to_have_name("Done", wait=WaitConfig(1.0, 0.001))

    assert uia.get_property_calls >= 2
    assert state[PropertyId.NAME] == "Done"


def test_negated_expectation_polls_until_property_changes() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    uia = ChangingUia(
        state,
        after_calls=1,
        updates={PropertyId.IS_ENABLED: False},
    )
    element = Element(uia, {"fake": True})  # ty: ignore[invalid-argument-type]

    expect(element).not_to_be_enabled(wait=WaitConfig(1.0, 0.001))

    assert uia.get_property_calls >= 2
    assert state[PropertyId.IS_ENABLED] is False


def test_expectation_waits_for_settle_before_passing() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    element = _element(state)

    expect(element).to_be_enabled(wait=WaitConfig(1.0, 0.01, 0.02))

    assert element._uia.get_property_calls >= 2  # ty: ignore[missing-attribute]


# -- Failures -----------------------------------------------------------------


def test_failed_expectation_raises_assertion_error_with_last_value() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Cancel"}
    element = _element(state)

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_have_name("Save", wait=WaitConfig(0.0))

    error = exc_info.value
    assert isinstance(error, AssertionError)
    message = str(error)
    assert "to have name 'Save'" in message
    assert "within 0.0s" in message
    assert "last name='Cancel'" in message


def test_failed_negated_expectation_reports_negation_and_last_value() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    element = _element(state)

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).not_to_be_enabled(wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert "not to be enabled" in message
    assert "last is_enabled=True" in message


def test_failed_settle_expectation_mentions_stability_and_last_value() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    element = _element(state)

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_be_enabled(wait=WaitConfig(0.0, 0.01, settle=0.05))

    message = str(exc_info.value)
    assert "(stable for 0.05s)" in message
    assert "last is_enabled=True" in message


# -- WaitConfig integration ---------------------------------------------------


def test_expectation_uses_global_default_wait_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(0.0, 0.1))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)

    with pytest.raises(ExpectationError, match=r"within 0\.0s"):
        expect(element).to_be_enabled()

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute]


def test_expectation_per_call_wait_overrides_global_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(60.0, 0.1))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)

    with pytest.raises(ExpectationError, match=r"within 0\.0s"):
        expect(element).to_be_enabled(wait=WaitConfig(0.0))

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute]


def test_expectation_propagates_property_read_exceptions() -> None:
    state: dict[object, object] = {}
    element = _element(state)

    with pytest.raises(PropertyNotSupportedError):
        expect(element).to_be_enabled(wait=WaitConfig(1.0, 0.01))

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute]
