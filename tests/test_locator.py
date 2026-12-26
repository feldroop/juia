"""Unit tests for the lazy Locator specification (with a fake Uia).

These verify the spec-vs-live split: building locators does no COM work, and
resolution happens only on ``find`` / ``find_all``.
"""

import pytest

import juia.timing as timing
from juia import Button, Element, Locator
from juia.conditions import Criteria, Matches
from juia.enums import ControlType, PropertyId, TreeScope
from juia.exceptions import (
    ElementAmbiguousError,
    ElementCountError,
    ElementNotAvailableError,
    ElementNotFoundError,
    WaitTimeoutError,
)
from juia.timing import WaitConfig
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
    button = root.child(ControlType.BUTTON, name="OK").find(wait=WaitConfig(0.0))
    assert isinstance(button, Button)


def test_find_resolves_and_returns_element() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "hello"}])
    element = _locator(uia, name="hello").find(wait=WaitConfig(0.0))
    assert isinstance(element, Element)
    assert element.name == "hello"
    assert uia.find_all_calls == 1


def test_find_raises_when_none() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, name="nope").find(wait=WaitConfig(0.0))


def test_find_raises_when_ambiguous() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError):
        _locator(uia, name="a").find(wait=WaitConfig(0.0))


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


def test_find_all_applies_automation_id_post_filter() -> None:
    uia = FakeUia(
        results=[
            {PropertyId.AUTOMATION_ID: "saveBtn"},
            {PropertyId.AUTOMATION_ID: "cancelBtn"},
        ],
    )
    elements = _locator(uia, automation_id=Matches(r"^save")).find_all()
    assert [e.automation_id for e in elements] == ["saveBtn"]


def test_find_all_applies_class_name_and_aria_role_post_filters() -> None:
    uia = FakeUia(
        results=[
            {PropertyId.CLASS_NAME: "WindowsForms10.BUTTON.app", PropertyId.ARIA_ROLE: "button"},
            {PropertyId.CLASS_NAME: "WindowsForms10.BUTTON.app", PropertyId.ARIA_ROLE: "link"},
            {PropertyId.CLASS_NAME: "Button", PropertyId.ARIA_ROLE: "button"},
        ],
    )
    elements = _locator(
        uia,
        class_name=Matches(r"^WindowsForms10\."),
        aria_role=Matches(r"^button$"),
    ).find_all()
    assert len(elements) == 1
    assert elements[0].class_name == "WindowsForms10.BUTTON.app"
    assert elements[0].aria_role == "button"


# -- found_index -------------------------------------------------------------


def test_found_index_selects_nth_match() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}, {PropertyId.NAME: "c"}])
    element = _locator(uia, found_index=1).find(wait=WaitConfig(0.0))
    assert element.name == "b"


def test_found_index_zero_selects_first() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}])
    element = _locator(uia, found_index=0).find(wait=WaitConfig(0.0))
    assert element.name == "a"


def test_found_index_out_of_range_raises() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, found_index=5).find(wait=WaitConfig(0.0))


def test_found_index_out_of_range_find_all_returns_empty() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    elements = _locator(uia, found_index=5).find_all(wait=WaitConfig(0.0))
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
    element = _locator(uia, name=Matches(r"foo\d"), found_index=1).find(wait=WaitConfig(0.0))
    assert element.name == "foo2"


def test_negative_found_index_selects_from_the_end() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}, {PropertyId.NAME: "c"}])
    element = _locator(uia, found_index=-1).find(wait=WaitConfig(0.0))
    assert element.name == "c"
    element = _locator(uia, found_index=-3).find(wait=WaitConfig(0.0))
    assert element.name == "a"


def test_negative_found_index_out_of_range_raises() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, found_index=-2).find(wait=WaitConfig(0.0))
    assert _locator(uia, found_index=-2).find_all(wait=WaitConfig(0.0)) == []


def test_negative_found_index_applies_after_post_filter() -> None:
    uia = FakeUia(
        results=[
            {PropertyId.NAME: "foo1"},
            {PropertyId.NAME: "bar"},
            {PropertyId.NAME: "foo2"},
        ],
    )
    # Post-filter keeps only "foo*" matches, then found_index=-1 picks the last.
    element = _locator(uia, name=Matches(r"foo\d"), found_index=-1).find(wait=WaitConfig(0.0))
    assert element.name == "foo2"


# -- as_locator -------------------------------------------------------------


def test_as_locator_resolves_back_to_same_element_without_search() -> None:
    uia = FakeUia(results=[])
    native_element = {PropertyId.NAME: "anchor"}
    element = Element(uia, native_element)

    resolved = element.as_locator().find(wait=WaitConfig(0.0))

    assert resolved == element
    # No search or root lookup was needed to resolve an anchored locator.
    assert uia.find_all_calls == 0
    assert uia.root_calls == 0


def test_as_locator_preserves_typed_control_class() -> None:
    uia = FakeUia(results=[])
    native_element = {PropertyId.NAME: "OK"}
    button = Button(uia, native_element)

    resolved = button.as_locator().find(wait=WaitConfig(0.0))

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

    button = element.as_locator().child(ControlType.BUTTON).find(wait=WaitConfig(0.0))

    assert isinstance(button, Button)
    assert button.name == "OK"
    # The search ran (under the anchor); the desktop root was never consulted.
    assert uia.find_all_calls == 1
    assert uia.root_calls == 0


# -- Desktop entry point -----------------------------------------------------


# -- exists ------------------------------------------------------------------


def test_exists_is_true_when_one_matches() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}])
    assert _locator(uia, name="a").exists(wait=WaitConfig(0.0)) is True


def test_exists_is_false_when_none_match() -> None:
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").exists(wait=WaitConfig(0.0)) is False


def test_exists_default_is_true_for_multiple_matches() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    assert _locator(uia, name="a").exists(wait=WaitConfig(0.0)) is True


def test_exists_unique_raises_when_ambiguous() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError):
        _locator(uia, name="a").exists(wait=WaitConfig(0.0), unique=True)


def test_exists_unique_is_false_when_none_match() -> None:
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").exists(wait=WaitConfig(0.0), unique=True) is False


def test_exists_propagates_stale_elements() -> None:
    class StaleUia(FakeUia):
        def find_all(
            self, element: object, scope: TreeScope, condition: object
        ) -> list[dict[object, object]]:
            del element, scope, condition
            raise ElementNotAvailableError("element went stale")

    uia = StaleUia(results=[])
    with pytest.raises(ElementNotAvailableError):
        _locator(uia, name="a").exists(wait=WaitConfig(0.0))


def test_find_error_includes_parent_and_wait() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError) as info:
        _locator(uia, name="nope").find(wait=WaitConfig(0.01, 0.01))
    assert "under Locator" in str(info.value)
    assert "Locator[Element](name='nope')" in str(info.value)
    assert "within 0.01s" in str(info.value)


def test_ambiguous_error_suggests_find_all() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "a"}, {PropertyId.NAME: "a"}])
    with pytest.raises(ElementAmbiguousError, match="find_all"):
        _locator(uia, name="a").find(wait=WaitConfig(0.0))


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


# -- wait configuration ------------------------------------------------------


class _AppearingUia(FakeUia):
    """Returns no results until ``appear_after`` find_all calls have happened."""

    def __init__(
        self,
        results: list[dict[object, object]],
        *,
        appear_after: int,
    ) -> None:
        super().__init__(results=[])
        self._appearing_results = results
        self._appear_after = appear_after

    def find_all(
        self, element: object, scope: TreeScope, condition: object
    ) -> list[dict[object, object]]:
        super().find_all(element, scope, condition)
        if self.find_all_calls >= self._appear_after:
            return self._appearing_results
        return []


def test_find_polls_until_match_appears() -> None:
    uia = _AppearingUia([{PropertyId.NAME: "late"}], appear_after=3)
    element = _locator(uia, name="late").find(wait=WaitConfig(1.0, 0.001))
    assert element.name == "late"
    assert uia.find_all_calls == 3


def test_find_timeout_zero_tries_once_without_wait_suffix() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError) as info:
        _locator(uia, name="nope").find(wait=WaitConfig(0.0))
    assert uia.find_all_calls == 1
    assert "within" not in str(info.value)


def test_find_uses_defaults_find_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timing.defaults, "find", WaitConfig(0.0, 0.1))
    uia = FakeUia(results=[])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, name="nope").find()
    assert uia.find_all_calls == 1


def test_find_all_default_uses_defaults_find_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing.defaults, "find", WaitConfig(0.0, 0.1))
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").find_all() == []
    assert uia.find_all_calls == 1


def test_find_all_default_is_immediate_snapshot_despite_default_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing.defaults, "find", WaitConfig(1.0, 0.001))
    uia = _AppearingUia([{PropertyId.NAME: "late"}], appear_after=3)
    assert _locator(uia, name="late").find_all() == []
    assert uia.find_all_calls == 1


def test_find_all_min_count_uses_defaults_find_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing.defaults, "find", WaitConfig(1.0, 0.001))
    uia = _AppearingUia([{PropertyId.NAME: "late"}], appear_after=3)
    elements = _locator(uia, name="late").find_all(min_count=1)
    assert [element.name for element in elements] == ["late"]
    assert uia.find_all_calls == 3


def test_find_all_min_count_polls_until_match_appears() -> None:
    uia = _AppearingUia([{PropertyId.NAME: "late"}], appear_after=3)
    elements = _locator(uia, name="late").find_all(wait=WaitConfig(1.0, 0.001), min_count=1)
    assert [element.name for element in elements] == ["late"]
    assert uia.find_all_calls == 3


def test_find_all_min_count_raises_too_few_after_timeout() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ElementCountError) as exc_info:
        _locator(uia, name="nope").find_all(wait=WaitConfig(0.02, 0.005), min_count=1)
    assert uia.find_all_calls > 1
    error = exc_info.value
    assert isinstance(error, ElementNotFoundError)
    assert (error.min_count, error.max_count, error.found) == (1, None, 0)
    assert error.matches == []
    assert "Element count out of bounds" in str(error)
    assert "expected at least 1" in str(error)
    assert "within 0.02s" in str(error)
    assert "found 0" in str(error)


class _GrowingUia(FakeUia):
    """Returns a different snapshot of results on each find_all call."""

    def __init__(self, snapshots: list[list[dict[object, object]]]) -> None:
        super().__init__(results=[])
        self._snapshots = snapshots

    def find_all(
        self, element: object, scope: TreeScope, condition: object
    ) -> list[dict[object, object]]:
        super().find_all(element, scope, condition)
        index = min(self.find_all_calls - 1, len(self._snapshots) - 1)
        return self._snapshots[index]


def test_find_all_polls_until_min_count_is_reached() -> None:
    items: list[dict[object, object]] = [
        {PropertyId.NAME: "a"},
        {PropertyId.NAME: "b"},
        {PropertyId.NAME: "c"},
    ]
    uia = _GrowingUia([items[:1], items[:2], items[:3]])
    elements = _locator(uia).find_all(wait=WaitConfig(1.0, 0.001), min_count=3)
    assert [element.name for element in elements] == ["a", "b", "c"]
    assert uia.find_all_calls == 3


def test_find_all_min_count_zero_returns_initial_snapshot() -> None:
    uia = FakeUia(results=[])
    assert _locator(uia, name="nope").find_all(wait=WaitConfig(0.05, 0.005), min_count=0) == []
    assert uia.find_all_calls == 1


def test_find_all_raises_too_few_with_partial_matches_on_timeout() -> None:
    items: list[dict[object, object]] = [{PropertyId.NAME: "a"}, {PropertyId.NAME: "b"}]
    uia = FakeUia(results=items)
    with pytest.raises(ElementCountError) as exc_info:
        _locator(uia).find_all(wait=WaitConfig(0.02, 0.005), min_count=3)
    assert uia.find_all_calls > 1
    error = exc_info.value
    assert (error.min_count, error.max_count, error.found) == (3, None, 2)
    assert [match.name for match in error.matches] == ["a", "b"]
    assert "expected at least 3" in str(error)
    assert "found 2" in str(error)


def test_find_all_min_count_zero_honors_settle() -> None:
    uia = FakeUia(results=[])
    assert (
        _locator(uia, name="nope").find_all(wait=WaitConfig(0.1, 0.01, settle=0.03), min_count=0)
        == []
    )
    assert uia.find_all_calls >= 2


def test_find_all_polls_until_max_count_is_reached() -> None:
    items: list[dict[object, object]] = [
        {PropertyId.NAME: "a"},
        {PropertyId.NAME: "b"},
        {PropertyId.NAME: "c"},
    ]
    uia = _GrowingUia([items[:3], items[:2]])
    elements = _locator(uia).find_all(wait=WaitConfig(1.0, 0.001), max_count=2)
    assert [element.name for element in elements] == ["a", "b"]
    assert uia.find_all_calls == 2


def test_find_all_polls_until_count_lies_within_range() -> None:
    items: list[dict[object, object]] = [
        {PropertyId.NAME: "a"},
        {PropertyId.NAME: "b"},
        {PropertyId.NAME: "c"},
        {PropertyId.NAME: "d"},
    ]
    uia = _GrowingUia([items[:4], items[:3], items[:2]])
    elements = _locator(uia).find_all(wait=WaitConfig(1.0, 0.001), min_count=2, max_count=3)
    assert [element.name for element in elements] == ["a", "b", "c"]
    assert uia.find_all_calls == 2


def test_find_all_max_count_zero_waits_for_no_matches() -> None:
    uia = _GrowingUia([[{PropertyId.NAME: "a"}], []])
    assert _locator(uia).find_all(wait=WaitConfig(1.0, 0.001), min_count=0, max_count=0) == []
    assert uia.find_all_calls == 2


def test_find_all_raises_too_many_after_timeout() -> None:
    items: list[dict[object, object]] = [
        {PropertyId.NAME: "a"},
        {PropertyId.NAME: "b"},
        {PropertyId.NAME: "c"},
    ]
    uia = FakeUia(results=items)
    with pytest.raises(ElementCountError) as exc_info:
        _locator(uia).find_all(wait=WaitConfig(0.02, 0.005), max_count=2)
    assert uia.find_all_calls > 1
    error = exc_info.value
    assert isinstance(error, ElementNotFoundError)
    assert (error.min_count, error.max_count, error.found) == (0, 2, 3)
    assert [match.name for match in error.matches] == ["a", "b", "c"]
    assert "Element count out of bounds" in str(error)
    assert "expected between 0 and 2" in str(error)
    assert "within 0.02s" in str(error)
    assert "found 3" in str(error)


def test_find_all_raises_wait_timeout_when_count_does_not_settle() -> None:
    items: list[dict[object, object]] = [
        {PropertyId.NAME: "a"},
        {PropertyId.NAME: "b"},
        {PropertyId.NAME: "c"},
    ]
    uia = _AppearingUia(items, appear_after=2)
    with pytest.raises(WaitTimeoutError) as exc_info:
        _locator(uia).find_all(wait=WaitConfig(0.1, 0.01, settle=0.095), min_count=3)
    message = str(exc_info.value)
    assert "settle window" in message
    assert "last snapshot: 3" in message


@pytest.mark.parametrize("min_count", [-1, 1.5, True])
def test_find_all_rejects_invalid_min_count(min_count: int) -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ValueError, match="non-negative integer"):
        _locator(uia).find_all(wait=WaitConfig(0.0), min_count=min_count)


@pytest.mark.parametrize("max_count", [-1, 1.5, True])
def test_find_all_rejects_invalid_max_count(max_count: int) -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ValueError, match="max_count"):
        _locator(uia).find_all(wait=WaitConfig(0.0), max_count=max_count)


def test_find_all_rejects_max_count_below_min_count() -> None:
    uia = FakeUia(results=[])
    with pytest.raises(ValueError, match="max_count"):
        _locator(uia).find_all(wait=WaitConfig(0.0), min_count=3, max_count=2)


class _TogglingUia(FakeUia):
    """Returns ``results`` on odd ``find_all`` calls and nothing on even calls."""

    def __init__(self, results: list[dict[object, object]]) -> None:
        super().__init__(results=results)

    def find_all(
        self, element: object, scope: TreeScope, condition: object
    ) -> list[dict[object, object]]:
        found = super().find_all(element, scope, condition)
        return found if self.find_all_calls % 2 == 1 else []


def test_find_does_not_succeed_when_match_cannot_settle() -> None:
    uia = _TogglingUia([{PropertyId.NAME: "a"}])
    with pytest.raises(ElementNotFoundError):
        _locator(uia, name="a").find(wait=WaitConfig(0.05, 0.005, settle=0.02))
    assert uia.find_all_calls > 1


def test_exists_does_not_succeed_when_match_cannot_settle() -> None:
    uia = _TogglingUia([{PropertyId.NAME: "a"}])
    assert _locator(uia, name="a").exists(wait=WaitConfig(0.05, 0.005, settle=0.02)) is False
    assert uia.find_all_calls > 1
