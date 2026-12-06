"""Unit tests for the lazy Locator specification (with a fake Uia).

These verify the spec-vs-live split: building locators does no COM work, and
resolution happens only on ``find`` / ``find_all``.
"""

import pytest

from juia import Button, Element, Locator
from juia.conditions import Criteria, Matches
from juia.enums import ControlType, PropertyId, TreeScope
from juia.exceptions import (
    ElementAmbiguousError,
    ElementNotAvailableError,
    ElementNotFoundError,
)
from juia.timing import NoWait, Poll
from tests._fakes import FakeUia


def _locator(
    uia: FakeUia, element_cls: type[Element] = Element, **criteria_kwargs: object
) -> Locator[Element]:
    """Build a *searching* locator anchored beneath a pinned root element.

    A pinned locator resolves to its element itself; to exercise the search path we
    build a child-style locator (``_ParentRoot`` beneath a parent pinned to a fake
    root element), which is exactly what ``Locator.child`` produces.
    """
    from juia.locator import _ParentRoot, _PinnedRoot

    # A stand-in root element; we do not go through uia.root_element() so tests can
    # assert that merely *building* a locator does no COM (incl. no root lookup).
    root_element = Element(uia, {"root": True})
    root_locator: Locator[Element] = Locator(
        uia,
        Element,
        root=_PinnedRoot(root_element),
        criteria=Criteria(),
        scope=TreeScope.DESCENDANTS,
    )
    locator: Locator[Element] = Locator(
        uia,
        element_cls,
        root=_ParentRoot(root_locator),
        criteria=Criteria(**criteria_kwargs),  # ty: ignore[invalid-argument-type]
        scope=TreeScope.DESCENDANTS,
    )
    return locator


def test_building_child_locator_does_no_com() -> None:
    # We cannot construct a real Desktop without COM, so exercise Locator.child
    # directly on a fake-backed root locator.
    uia = FakeUia(results=[])
    root = _locator(uia)
    spec = root.child(ControlType.BUTTON, name="OK")
    assert isinstance(spec, Locator)
    # No searches happened just from building the spec.
    assert uia.find_all_calls == 0
    assert uia.root_calls == 0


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
    elements = _locator(uia, name=Matches("foo")).find_all()
    assert [e.name for e in elements] == ["foobar"]


# -- found_index -------------------------------------------------------------


def test_found_index_selects_nth_match() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}, {PropertyId.NAME: "c"}])
    element = _locator(uia, found_index=1).find(wait=NoWait())
    assert element.name == "b"


def test_found_index_zero_selects_first() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}])
    element = _locator(uia, found_index=0).find(wait=NoWait())
    assert element.name == "a"


def test_found_index_out_of_range_raises() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, found_index=5).find(wait=NoWait())


def test_found_index_out_of_range_find_all_returns_empty() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    elements = _locator(uia, found_index=5).find_all()
    assert elements == []


def test_found_index_applies_after_post_filter() -> None:
    """found_index selects from the post-filtered results."""
    uia = FakeUia(
        results=[
            {PropertyId.NAME: "foo1"},
            {PropertyId.NAME: "bar"},
            {PropertyId.NAME: "foo2"},
        ],
    )
    # Post-filter keeps only "foo*" matches, then found_index=1 picks the 2nd.
    element = _locator(uia, name=Matches(r"foo\d"), found_index=1).find(wait=NoWait())
    assert element.name == "foo2"


# -- as_locator -------------------------------------------------------------


def test_as_locator_resolves_back_to_same_element_without_search() -> None:
    uia = FakeUia(results=[])
    native_element = {PropertyId.NAME: "anchor"}
    element = Element(uia, native_element)

    resolved = element.as_locator().find(wait=NoWait())

    assert resolved == element
    # No search or root lookup was needed to resolve an anchored locator.
    assert uia.find_all_calls == 0
    assert uia.root_calls == 0


def test_as_locator_preserves_typed_control_class() -> None:
    uia = FakeUia(results=[])
    native_element = {PropertyId.NAME: "OK"}
    button = Button(uia, native_element)

    resolved = button.as_locator().find(wait=NoWait())

    assert isinstance(resolved, Button)


def test_as_locator_child_builds_spec_without_com() -> None:
    uia = FakeUia(results=[])
    element = Element(uia, {PropertyId.NAME: "anchor"})

    spec = element.as_locator().child(ControlType.BUTTON, name="OK")

    assert isinstance(spec, Locator)
    assert uia.find_all_calls == 0
    assert uia.root_calls == 0


def test_as_locator_child_searches_beneath_the_element() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "OK"}])
    element = Element(uia, {PropertyId.NAME: "anchor"})

    button = element.as_locator().child(ControlType.BUTTON).find(wait=NoWait())

    assert isinstance(button, Button)
    assert button.name == "OK"
    # The search ran (under the anchor); the desktop root was never consulted.
    assert uia.find_all_calls == 1
    assert uia.root_calls == 0


# -- Desktop entry point -----------------------------------------------------


# -- exists ------------------------------------------------------------------


def test_exists_is_true_when_one_matches() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    assert _locator(uia, name="a").exists(wait=NoWait()) is True


def test_exists_is_false_when_none_match() -> None:
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").exists(wait=NoWait()) is False


def test_exists_default_is_true_for_multiple_matches() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    assert _locator(uia, name="a").exists(wait=NoWait()) is True


def test_exists_unique_raises_when_ambiguous() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError):
        _locator(uia, name="a").exists(wait=NoWait(), unique=True)


def test_exists_unique_is_false_when_none_match() -> None:
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").exists(wait=NoWait(), unique=True) is False


def test_exists_propagates_stale_elements() -> None:
    class StaleUia(FakeUia):
        def find_all(
            self, element: object, scope: TreeScope, condition: object
        ) -> list[dict[object, object]]:
            del element, scope, condition
            raise ElementNotAvailableError("element went stale")

    uia = StaleUia(results=[])
    with pytest.raises(ElementNotAvailableError):
        _locator(uia, name="a").exists(wait=NoWait())


def test_negative_found_index_is_rejected() -> None:
    with pytest.raises(ValueError, match="found_index must be >= 0"):
        Locator.desktop().child(ControlType.BUTTON, found_index=-1)


def test_find_error_includes_parent_and_wait() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError) as info:
        _locator(uia, name="nope").find(wait=Poll(timeout=0.0))
    assert "under Locator" in str(info.value)
    assert "Locator[Element](name='nope')" in str(info.value)
    assert "within 0.0s" in str(info.value)


def test_ambiguous_error_suggests_find_all() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError, match="find_all"):
        _locator(uia, name="a").find(wait=NoWait())


def test_desktop_child_spec_builds_without_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """The desktop entry point and its children are pure specs until resolved."""
    import juia._com.uia as uia_mod

    called: list[bool] = []

    def make_uia() -> FakeUia:
        called.append(True)
        return FakeUia()

    monkeypatch.setattr(uia_mod, "get_uia", make_uia)

    locator = Locator.desktop().child(ControlType.BUTTON, name="OK")

    assert isinstance(locator, Locator)
    assert called == []
