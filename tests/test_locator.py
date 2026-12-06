"""Unit tests for the lazy Locator specification (with a fake Uia).

These verify the spec-vs-live split: building locators does no COM work, and
resolution happens only on ``find`` / ``find_all``.
"""

import pytest

from simple_uia import Button, Element, Locator, NameContains
from simple_uia.conditions import Criteria
from simple_uia.enums import ControlType, PropertyId, TreeScope
from simple_uia.exceptions import ElementAmbiguousError, ElementNotFoundError
from simple_uia.timing import NoWait


class FakeUia:
    """A fake Uia that records find calls and returns canned native elements.

    Native "elements" are simple dicts of ``{PropertyId: value}``.
    """

    def __init__(self, results: list[dict[object, object]]) -> None:
        self._results = results
        self.find_all_calls = 0
        self.root_calls = 0

    def root_element(self) -> dict[object, object]:
        self.root_calls += 1
        return {"root": True}

    # Criteria.to_native needs these:
    def property_condition(self, property_id: PropertyId, value: object) -> object:
        return (property_id, value)

    def and_conditions(self, conditions: list[object]) -> object:
        return ("and", conditions)

    def find_all(
        self, _parent: object, _scope: object, _condition: object
    ) -> list[dict[object, object]]:
        self.find_all_calls += 1
        return self._results

    def get_property(self, native: dict[object, object], property_id: PropertyId) -> object:
        return native.get(property_id)


def _locator(
    uia: FakeUia, element_cls: type[Element] = Element, **criteria_kwargs: object
) -> Locator[Element]:
    locator: Locator[Element] = Locator(  # ty: ignore[invalid-assignment]
        uia,  # ty: ignore[invalid-argument-type]
        element_cls,
        parent=None,
        criteria=Criteria(**criteria_kwargs),  # ty: ignore[invalid-argument-type]
        scope=TreeScope.RECURSIVE,
    )
    return locator


def test_building_child_locator_does_no_com() -> None:
    from simple_uia import Desktop

    # We cannot construct a real Desktop without COM, so exercise Locator.child
    # directly on a fake-backed root locator.
    uia = FakeUia(results=[])
    root = _locator(uia)
    spec = root.child(ControlType.BUTTON, name="OK")
    assert isinstance(spec, Locator)
    # No searches happened just from building the spec.
    assert uia.find_all_calls == 0
    assert uia.root_calls == 0
    # And the desktop symbol is importable (sanity, unrelated to COM here).
    assert Desktop is not None


def test_child_locator_selects_typed_control_class() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "OK"}])
    root = _locator(uia)
    button = root.child(ControlType.BUTTON, name="OK").find(wait=NoWait())
    assert isinstance(button, Button)


def test_find_resolves_and_returns_element() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "hello"}])
    element = _locator(uia, name="hello").find(wait=NoWait())
    assert isinstance(element, Element)
    assert element.name == "hello"
    assert uia.find_all_calls == 1


def test_find_raises_when_none() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, name="nope").find(wait=NoWait())


def test_find_raises_when_ambiguous() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError):
        _locator(uia, name="a").find(wait=NoWait())


def test_find_all_returns_list() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}])
    elements = _locator(uia).find_all()
    assert [e.name for e in elements] == ["a", "b"]


def test_find_all_applies_post_filter() -> None:
    uia = FakeUia(
        results=[{PropertyId.NAME: "foobar"}, {PropertyId.NAME: "baz"}],
    )
    elements = _locator(uia, by=NameContains("foo")).find_all()
    assert [e.name for e in elements] == ["foobar"]
