"""Unit tests for Element.wait_until / Element.wait_until_gone.

Uses a fake Uia so no real COM is involved; asserts the polling, satisfaction,
and timeout behaviour of the element-level wait methods.
"""

import pytest

import juia.timing as timing
from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import ElementNotAvailableError, WaitTimeoutError
from juia.timing import WaitConfig


class FakeUia:
    """Fake Uia whose ``get_property`` reads from a mutable state dict.

    The dict maps ``PropertyId`` -> value; a special ``"_stale"`` key, when set,
    makes ``get_property`` raise ``ElementNotAvailableError`` (simulating the
    element going stale).
    """

    def __init__(self, state: dict[object, object]) -> None:
        self._state = state
        self.get_property_calls = 0

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        self.get_property_calls += 1
        if self._state.get("_stale"):
            raise ElementNotAvailableError("element is stale")
        return self._state.get(property_id)

    def get_property_or_none(self, element: object, property_id: PropertyId) -> object:
        return self.get_property(element, property_id)


class StaleAfterUia(FakeUia):
    """Fake Uia that turns stale after ``threshold`` get_property calls."""

    def __init__(self, state: dict[object, object], threshold: int) -> None:
        super().__init__(state)
        self._threshold = threshold

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        self.get_property_calls += 1
        if self.get_property_calls >= self._threshold:
            raise ElementNotAvailableError("element went stale")
        return self._state.get(property_id)


def _element(state: dict[object, object]) -> Element:
    return Element(FakeUia(state), {"fake": True})  # ty: ignore[invalid-argument-type]


# -- wait_until ---------------------------------------------------------------


def test_wait_until_satisfied_immediately() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    element = _element(state)
    element.wait_until(lambda: element.is_enabled, wait=WaitConfig(1.0, 0.01))
    assert element._uia.get_property_calls >= 1  # ty: ignore[missing-attribute]


def test_wait_until_satisfied_after_a_few_polls() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)

    def flip() -> bool:
        if element._uia.get_property_calls >= 3:  # ty: ignore[missing-attribute]
            state[PropertyId.IS_ENABLED] = True
        return element.is_enabled

    element.wait_until(flip, wait=WaitConfig(2.0, 0.01))
    assert state[PropertyId.IS_ENABLED] is True


def test_wait_until_times_out_and_raises() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)
    with pytest.raises(WaitTimeoutError, match="not satisfied"):
        element.wait_until(lambda: element.is_enabled, wait=WaitConfig(0.1, 0.01))


def test_wait_until_accepts_plain_lambda() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Ready"}
    element = _element(state)
    element.wait_until(lambda: element.name == "Ready", wait=WaitConfig(1.0, 0.01))


def test_wait_until_accepts_lambda_over_name() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Done"}
    element = _element(state)
    element.wait_until(lambda: element.name == "Done", wait=WaitConfig(1.0, 0.01))


def test_wait_until_lambda_sees_live_property_changes() -> None:
    """A lambda should see updates to the underlying state between polls."""
    state: dict[object, object] = {PropertyId.NAME: "Loading"}
    element = _element(state)

    def set_name() -> bool:
        if element._uia.get_property_calls >= 2:  # ty: ignore[missing-attribute]
            state[PropertyId.NAME] = "Done"
        return element.name == "Done"

    element.wait_until(set_name, wait=WaitConfig(2.0, 0.01))
    assert state[PropertyId.NAME] == "Done"


# -- wait_until_gone ----------------------------------------------------------


def test_wait_until_gone_succeeds_when_element_becomes_stale() -> None:
    """wait_until_gone catches ElementNotAvailableError as success."""
    state: dict[object, object] = {PropertyId.RUNTIME_ID: [1, 2, 3]}
    # StaleAfterUia raises ElementNotAvailableError on the 2nd get_property call.
    element = Element(StaleAfterUia(state, threshold=2), {"fake": True})  # ty: ignore[invalid-argument-type]
    element.wait_until_gone(wait=WaitConfig(2.0, 0.01))


def test_wait_until_gone_raises_on_timeout_when_still_alive() -> None:
    state: dict[object, object] = {PropertyId.RUNTIME_ID: [1, 2, 3]}
    element = _element(state)
    with pytest.raises(WaitTimeoutError, match="still available"):
        element.wait_until_gone(wait=WaitConfig(0.1, 0.01))


def test_wait_until_gone_propagates_unexpected_errors() -> None:
    """Non-staleness errors during the probe should propagate, not be caught."""

    class ExplodingUia(FakeUia):
        def get_property(self, _element: object, property_id: PropertyId) -> object:  # noqa: ARG002
            raise RuntimeError("unexpected COM failure")

    element = Element(ExplodingUia({}), {"fake": True})  # ty: ignore[invalid-argument-type]
    with pytest.raises(RuntimeError, match="unexpected COM failure"):
        element.wait_until_gone(wait=WaitConfig(1.0, 0.01))


# -- WaitConfig integration ---------------------------------------------------


def test_wait_until_uses_global_default_wait_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(0.0, 0.1))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)
    calls = 0

    def condition() -> bool:
        nonlocal calls
        calls += 1
        return False

    with pytest.raises(WaitTimeoutError, match=r"within 0\.0s"):
        element.wait_until(condition)
    assert calls == 1


def test_wait_until_per_call_config_overrides_global_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(60.0, 0.1))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)
    calls = 0

    def condition() -> bool:
        nonlocal calls
        calls += 1
        return False

    with pytest.raises(WaitTimeoutError):
        element.wait_until(condition, wait=WaitConfig(0.0, 0.1))
    assert calls == 1


def test_wait_until_timeout_zero_tries_once() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)
    calls = 0

    def condition() -> bool:
        nonlocal calls
        calls += 1
        return False

    with pytest.raises(WaitTimeoutError):
        element.wait_until(condition, wait=WaitConfig(0.0, 0.1))
    assert calls == 1


def test_wait_until_propagates_condition_exceptions() -> None:
    state: dict[object, object] = {}
    element = _element(state)

    def condition() -> bool:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        element.wait_until(condition, wait=WaitConfig(1.0, 0.01))


def test_wait_until_gone_uses_global_default_wait_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing, "default_wait_config", WaitConfig(0.0, 0.1))
    state: dict[object, object] = {PropertyId.RUNTIME_ID: [1, 2, 3]}
    element = _element(state)
    with pytest.raises(WaitTimeoutError, match=r"after 0\.0s"):
        element.wait_until_gone()
    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute]
