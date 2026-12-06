"""Unit tests for Element.wait_until / Element.wait_until_gone.

Uses a fake Uia so no real COM is involved; asserts the polling, satisfaction,
and timeout behaviour of the element-level wait methods.
"""

import pytest

from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import ElementNotAvailableError, WaitTimeoutError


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
    element.wait_until(lambda elem: elem.is_enabled, timeout=1.0, interval=0.01)
    assert element._uia.get_property_calls >= 1  # ty: ignore[unresolved-attribute]


def test_wait_until_satisfied_after_a_few_polls() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}

    def flip(_element: Element) -> bool:
        if element._uia.get_property_calls >= 3:  # ty: ignore[unresolved-attribute]
            state[PropertyId.IS_ENABLED] = True
        return element.is_enabled

    element = _element(state)
    element.wait_until(flip, timeout=2.0, interval=0.01)
    assert state[PropertyId.IS_ENABLED] is True


def test_wait_until_times_out_and_raises() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)
    with pytest.raises(WaitTimeoutError, match="not satisfied"):
        element.wait_until(lambda elem: elem.is_enabled, timeout=0.1, interval=0.01)


def test_wait_until_accepts_plain_lambda() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Ready"}
    element = _element(state)
    element.wait_until(lambda e: e.name == "Ready", timeout=1.0, interval=0.01)


def test_wait_until_accepts_has_name_condition() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Done"}
    element = _element(state)
    element.wait_until(lambda elem: elem.name == "Done", timeout=1.0, interval=0.01)


def test_wait_until_lambda_sees_live_property_changes() -> None:
    """A lambda should see updates to the underlying state between polls."""
    state: dict[object, object] = {PropertyId.NAME: "Loading"}

    def set_name(_element: Element) -> bool:
        if element._uia.get_property_calls >= 2:  # ty: ignore[unresolved-attribute]
            state[PropertyId.NAME] = "Done"
        return element.name == "Done"

    element = _element(state)
    element.wait_until(set_name, timeout=2.0, interval=0.01)
    assert state[PropertyId.NAME] == "Done"


# -- wait_until_gone ----------------------------------------------------------


def test_wait_until_gone_succeeds_when_element_becomes_stale() -> None:
    """wait_until_gone catches ElementNotAvailableError as success."""
    state: dict[object, object] = {PropertyId.RUNTIME_ID: [1, 2, 3]}
    # StaleAfterUia raises ElementNotAvailableError on the 2nd get_property call.
    element = Element(StaleAfterUia(state, threshold=2), {"fake": True})  # ty: ignore[invalid-argument-type]
    element.wait_until_gone(timeout=2.0, interval=0.01)


def test_wait_until_gone_raises_on_timeout_when_still_alive() -> None:
    state: dict[object, object] = {PropertyId.RUNTIME_ID: [1, 2, 3]}
    element = _element(state)
    with pytest.raises(WaitTimeoutError, match="still available"):
        element.wait_until_gone(timeout=0.1, interval=0.01)


def test_wait_until_gone_propagates_unexpected_errors() -> None:
    """Non-staleness errors during the probe should propagate, not be caught."""

    class ExplodingUia(FakeUia):
        def get_property(self, _element: object, property_id: PropertyId) -> object:  # noqa: ARG002
            raise RuntimeError("unexpected COM failure")

    element = Element(ExplodingUia({}), {"fake": True})  # ty: ignore[invalid-argument-type]
    with pytest.raises(RuntimeError, match="unexpected COM failure"):
        element.wait_until_gone(timeout=1.0, interval=0.01)
