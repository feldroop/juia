"""Unit tests for auto-retrying element expectations."""

import warnings
from unittest.mock import patch

import pytest
from PIL import Image

from juia import (
    Contains,
    ElementExpectation,
    ExpectationError,
    IgnoreCase,
    Locator,
    Matches,
    Point,
    ScreenshotExpectationError,
    StringMatch,
    WaitConfig,
    config,
    expect,
)
from juia.conditions import _Criteria
from juia.element import Element
from juia.enums import PropertyId, TreeScope
from juia.exceptions import (
    ElementAmbiguousError,
    ElementNotAvailableError,
    ElementNotFoundError,
    PropertyNotSupportedError,
)
from tests._fakes import FakeUia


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


class TogglingUia(StateUia):
    """Fake Uia that flips `IS_ENABLED` after every property read."""

    def __init__(self) -> None:
        super().__init__({PropertyId.IS_ENABLED: True})

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        value = super().get_property(_element, property_id)
        self.state[PropertyId.IS_ENABLED] = not value
        return value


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
    return Element._from_native(StateUia(state), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double


_STRING_MATCH_CASES: list[tuple[StringMatch, str, str]] = [
    ("Saved", "Saved", "Cancel"),
    (IgnoreCase("saved"), "SAVED", "Cancel"),
    (Contains("ave"), "Saved", "Cancel"),
    (Contains("AVE", ignore_case=True), "Saved", "Cancel"),
    (Matches(r"^Sav"), "Saved", "Cancel"),
]


# -- Construction -------------------------------------------------------------


def test_expect_returns_element_expectation_without_reading_com() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    uia = StateUia(state)
    element = Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double

    expectation = expect(element)

    assert isinstance(expectation, ElementExpectation)
    assert uia.get_property_calls == 0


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


@pytest.mark.parametrize(("matcher", "matching", "nonmatching"), _STRING_MATCH_CASES)
def test_name_and_automation_id_expectations_accept_matchers(
    matcher: StringMatch, matching: str, nonmatching: str
) -> None:
    matching_element = _element(
        {
            PropertyId.NAME: matching,
            PropertyId.AUTOMATION_ID: matching,
        }
    )
    expect(matching_element).to_have_name(matcher, wait=WaitConfig(0.0))
    expect(matching_element).to_have_automation_id(matcher, wait=WaitConfig(0.0))

    nonmatching_element = _element(
        {
            PropertyId.NAME: nonmatching,
            PropertyId.AUTOMATION_ID: nonmatching,
        }
    )
    expect(nonmatching_element).not_to_have_name(matcher, wait=WaitConfig(0.0))
    expect(nonmatching_element).not_to_have_automation_id(matcher, wait=WaitConfig(0.0))


def test_expectation_polls_until_property_changes() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Loading"}
    uia = ChangingUia(
        state,
        after_calls=1,
        updates={PropertyId.NAME: "Done"},
    )
    element = Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double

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
    element = Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double

    expect(element).not_to_be_enabled(wait=WaitConfig(1.0, 0.001))

    assert uia.get_property_calls >= 2
    assert state[PropertyId.IS_ENABLED] is False


def test_expectation_waits_for_settle_before_passing() -> None:
    state: dict[object, object] = {PropertyId.IS_ENABLED: True}
    element = _element(state)

    expect(element).to_be_enabled(wait=WaitConfig(1.0, 0.01, 0.02))

    assert element._uia.get_property_calls >= 2  # ty: ignore[missing-attribute] - attribute on test fake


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


def test_custom_message_prefixes_expectation_failure() -> None:
    element = _element({PropertyId.IS_ENABLED: False})

    with pytest.raises(ExpectationError) as exc_info:
        expect(element, "save should unlock").to_be_enabled(wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert message.startswith("save should unlock: Expected ")
    assert "to be enabled" in message
    assert "last is_enabled=False" in message


def test_failed_settle_expectation_mentions_stability_and_last_value() -> None:
    element = Element._from_native(TogglingUia(), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_be_enabled(wait=WaitConfig(0.05, 0.005, settle=0.02))

    message = str(exc_info.value)
    assert "(stable for 0.02s)" in message
    assert "last is_enabled=" in message


class _ValuePattern:
    def __init__(self, patterns: _FakePatterns) -> None:
        self._patterns = patterns

    @property
    def value(self) -> str:
        self._patterns.reads += 1
        if self._patterns.reads >= self._patterns._updates_after:
            return self._patterns.updated
        return self._patterns.current


class _FakePatterns:
    def __init__(
        self,
        *,
        current: str,
        updated: str | None = None,
        updates_after: int = 1,
    ) -> None:
        self.current = current
        self.updated = current if updated is None else updated
        self._updates_after = updates_after
        self.reads = 0
        self.value = _ValuePattern(self)


def _value_element(current: str, *, updated: str | None = None, updates_after: int = 1) -> Element:
    element = _element({})
    element._patterns = _FakePatterns(  # ty: ignore[invalid-assignment] - partial Patterns test double
        current=current,
        updated=updated,
        updates_after=updates_after,
    )
    return element


def test_value_expectations_pass() -> None:
    element = _value_element("Hello")

    expect(element).to_have_value("Hello", wait=WaitConfig(0.0))
    expect(element).not_to_have_value("Bye", wait=WaitConfig(0.0))


def test_value_expectation_polls_until_value_changes() -> None:
    element = _value_element("Working", updated="Done", updates_after=2)

    expect(element).to_have_value("Done", wait=WaitConfig(1.0, 0.001))

    assert element._patterns.reads >= 2  # ty: ignore[missing-attribute] - attribute on test fake


def test_failed_value_expectation_reports_last_value() -> None:
    element = _value_element("Cancel")

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_have_value("Save", wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert "to have value 'Save'" in message
    assert "last value='Cancel'" in message


def test_failed_negated_value_expectation_reports_negation() -> None:
    element = _value_element("Save")

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).not_to_have_value("Save", wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert "not to have value 'Save'" in message
    assert "last value='Save'" in message


@pytest.mark.parametrize(("matcher", "matching", "nonmatching"), _STRING_MATCH_CASES)
def test_value_expectations_accept_matchers(
    matcher: StringMatch, matching: str, nonmatching: str
) -> None:
    expect(_value_element(matching)).to_have_value(matcher, wait=WaitConfig(0.0))
    expect(_value_element(nonmatching)).not_to_have_value(matcher, wait=WaitConfig(0.0))


def test_matcher_value_expectation_polls_until_value_matches() -> None:
    element = _value_element("Working", updated="Saved", updates_after=2)

    expect(element).to_have_value(Matches(r"^Saved$"), wait=WaitConfig(1.0, 0.001))

    assert element._patterns.reads >= 2  # ty: ignore[missing-attribute] - attribute on test fake


def test_failed_matcher_expectation_reports_matcher_and_last_value() -> None:
    element = _value_element("Cancel")

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_have_value(Contains("Save"), wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert "to have value Contains(value='Save', ignore_case=False)" in message
    assert "last value='Cancel'" in message


# -- to_match_screenshot ------------------------------------------------------


class _ScreenshotElement(Element):
    """Element whose screenshots come from a fixed sequence of images."""

    def __init__(self, images: list[Image.Image]) -> None:
        source = Element._from_native(StateUia({}), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
        self._uia = source._uia
        self._native_element = source._native_element
        self._criteria = source._criteria
        self._patterns = source._patterns
        self._images = images
        self.screenshot_calls = 0

    def _take_screenshot(
        self, *, include_layered_windows: bool = True, warn_cursor: bool = True
    ) -> Image.Image:
        del include_layered_windows, warn_cursor
        self.screenshot_calls += 1
        index = min(self.screenshot_calls - 1, len(self._images) - 1)
        return self._images[index]


def test_screenshot_expectation_passes_for_identical_image() -> None:
    reference = Image.new("RGB", (4, 4), "red")
    element = _ScreenshotElement([reference.copy()])

    expect(element).to_match_screenshot(reference, wait=WaitConfig(0.0))

    assert element.screenshot_calls == 1


def test_screenshot_expectation_polls_until_pixels_match() -> None:
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (2, 2), "blue")
    element = _ScreenshotElement([wrong, wrong, reference.copy()])

    expect(element).to_match_screenshot(reference, wait=WaitConfig(1.0, 0.001))

    assert element.screenshot_calls == 3


def test_screenshot_expectation_failure_attaches_reference_and_actual() -> None:
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (2, 2), "blue")
    element = _ScreenshotElement([wrong])

    with pytest.raises(ScreenshotExpectationError) as exc_info:
        expect(element, "button should look saved").to_match_screenshot(
            reference, wait=WaitConfig(0.0)
        )

    error = exc_info.value
    assert isinstance(error, ExpectationError)
    assert error.reference is reference
    assert error.actual is wrong
    message = str(error)
    assert message.startswith("button should look saved: Expected ")
    assert "to match the reference screenshot" in message
    assert "last screenshot differs from reference" in message
    assert "within 0.0s" in message


def test_screenshot_expectation_failure_reports_size_mismatch() -> None:
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (3, 3), "red")
    element = _ScreenshotElement([wrong])

    with pytest.raises(ScreenshotExpectationError) as exc_info:
        expect(element).to_match_screenshot(reference, wait=WaitConfig(0.0))

    assert "last screenshot size=(3, 3), reference size=(2, 2)" in str(exc_info.value)


def test_negated_screenshot_expectation_polls_until_screenshot_differs() -> None:
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (2, 2), "blue")
    element = _ScreenshotElement([reference.copy(), wrong])

    expect(element).not_to_match_screenshot(reference, wait=WaitConfig(1.0, 0.001))

    assert element.screenshot_calls == 2


def test_negated_screenshot_expectation_failure_attaches_images() -> None:
    reference = Image.new("RGB", (2, 2), "red")
    element = _ScreenshotElement([reference.copy()])

    with pytest.raises(ScreenshotExpectationError) as exc_info:
        expect(element).not_to_match_screenshot(reference, wait=WaitConfig(0.0))

    error = exc_info.value
    assert error.reference is reference
    assert error.actual.getpixel((0, 0)) == (255, 0, 0)
    message = str(error)
    assert "not to match the reference screenshot" in message
    assert "last screenshot matches reference" in message


def test_screenshot_expectation_warns_once_when_polling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state: dict[object, object] = {PropertyId.BOUNDING_RECTANGLE: (0, 0, 10, 10)}
    element = _element(state)
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (2, 2), "blue")
    monkeypatch.setattr("juia.element.mouse.get_position", lambda: Point(5, 5))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with patch("juia.element.ImageGrab") as mock_grab:
            mock_grab.grab.return_value = wrong
            with pytest.raises(ScreenshotExpectationError):
                expect(element).to_match_screenshot(reference, wait=WaitConfig(0.03, 0.005))

    assert len(caught) == 1
    assert "Mouse cursor" in str(caught[0].message)
    assert mock_grab.grab.call_count > 1


# -- WaitConfig integration ---------------------------------------------------


def test_screenshot_expectation_uses_defaults_screenshot_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "expect", WaitConfig(0.05, 0.005))
    monkeypatch.setattr(config.waits, "expect_screenshot", WaitConfig(0.0, 0.1))
    reference = Image.new("RGB", (2, 2), "red")
    wrong = Image.new("RGB", (2, 2), "blue")
    element = _ScreenshotElement([wrong])

    with pytest.raises(ScreenshotExpectationError, match=r"within 0\.0s"):
        expect(element).to_match_screenshot(reference)

    assert element.screenshot_calls == 1


def test_screenshot_expectation_per_call_wait_overrides_defaults_screenshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "expect_screenshot", WaitConfig(0.05, 0.005))
    reference = Image.new("RGB", (2, 2), "red")
    element = _ScreenshotElement([reference.copy()])

    with pytest.raises(ScreenshotExpectationError, match=r"within 0\.0s"):
        expect(element).not_to_match_screenshot(reference, wait=WaitConfig(0.0))

    assert element.screenshot_calls == 1


def test_expectation_uses_defaults_expect_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "find", WaitConfig(60.0, 0.1))
    monkeypatch.setattr(config.waits, "expect", WaitConfig(0.0, 0.1))
    monkeypatch.setattr(config.waits, "expect_screenshot", WaitConfig(0.05, 0.005))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)

    with pytest.raises(ExpectationError, match=r"within 0\.0s"):
        expect(element).to_be_enabled()

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute] - attribute on test fake


def test_expectation_per_call_wait_overrides_defaults_expect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "expect", WaitConfig(60.0, 0.1))
    state: dict[object, object] = {PropertyId.IS_ENABLED: False}
    element = _element(state)

    with pytest.raises(ExpectationError, match=r"within 0\.0s"):
        expect(element).to_be_enabled(wait=WaitConfig(0.0))

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute] - attribute on test fake


def test_expectation_propagates_property_read_exceptions() -> None:
    state: dict[object, object] = {}
    element = _element(state)

    with pytest.raises(PropertyNotSupportedError):
        expect(element).to_be_enabled(wait=WaitConfig(1.0, 0.01))

    assert element._uia.get_property_calls == 1  # ty: ignore[missing-attribute] - attribute on test fake


# -- Locator input ------------------------------------------------------------


def _searching_locator(uia: FakeUia) -> Locator[Element]:
    """Build a locator that searches beneath a pinned fake root element."""
    from juia.locator import _ParentRoot, _PinnedRoot

    root_element = Element._from_native(uia, {"root": True})
    root_locator: Locator[Element] = Locator._create(
        uia,
        Element,
        root=_PinnedRoot(root_element),
        criteria=_Criteria(),
        scope=TreeScope.DESCENDANTS,
    )
    return Locator._create(
        uia,
        Element,
        root=_ParentRoot(root_locator),
        criteria=_Criteria(),
        scope=TreeScope.DESCENDANTS,
    )


def test_expect_locator_is_lazy_and_resolves_only_once() -> None:
    uia = FakeUia(
        results=[
            {
                PropertyId.NAME: "Save",
                PropertyId.AUTOMATION_ID: "saveButton",
                PropertyId.IS_ENABLED: True,
            }
        ]
    )
    expectation = expect(_searching_locator(uia))

    assert isinstance(expectation, ElementExpectation)
    assert uia.find_all_calls == 0

    expectation.to_have_name("Save", wait=WaitConfig(0.0))
    expectation.to_be_enabled(wait=WaitConfig(0.0))
    expectation.to_satisfy(
        lambda element: element.automation_id == "saveButton",
        wait=WaitConfig(0.0),
    )

    assert uia.find_all_calls == 1


def test_expect_locator_resolution_uses_defaults_find(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "find", WaitConfig(0.0, 0.1))
    uia = FakeUia(results=[])

    with pytest.raises(ElementNotFoundError):
        expect(_searching_locator(uia)).to_be_enabled()

    assert uia.find_all_calls == 1


def test_expect_locator_propagates_ambiguous_resolution() -> None:
    uia = FakeUia(results=[{PropertyId.IS_ENABLED: True}, {PropertyId.IS_ENABLED: True}])

    with pytest.raises(ElementAmbiguousError):
        expect(_searching_locator(uia)).to_be_enabled(wait=WaitConfig(0.0))

    assert uia.find_all_calls == 1


class _StaleAfterReadUia(FakeUia):
    """Raises ElementNotAvailableError from the Nth live property read."""

    def __init__(self, results: list[dict[object, object]], *, stale_after: int) -> None:
        super().__init__(results=results)
        self._stale_after = stale_after
        self.property_read_calls = 0

    def get_property_or_none(
        self, element: dict[object, object], property_id: PropertyId | int
    ) -> object | None:
        self.property_read_calls += 1
        if self.property_read_calls >= self._stale_after:
            raise ElementNotAvailableError("element went stale")
        return super().get_property_or_none(element, property_id)


def test_expect_locator_does_not_reresolve_after_element_becomes_stale() -> None:
    uia = _StaleAfterReadUia([{PropertyId.IS_ENABLED: True}], stale_after=2)
    expectation = expect(_searching_locator(uia))
    expectation.to_be_enabled(wait=WaitConfig(0.0))

    with pytest.raises(ElementNotAvailableError):
        expectation.to_be_enabled(wait=WaitConfig(1.0, 0.01))

    assert uia.find_all_calls == 1


# -- to_be_gone ---------------------------------------------------------------


class _RuntimeIdUia:
    """Fake Uia for handle-staleness probes."""

    def __init__(self, *, stale_after: int | None = None) -> None:
        self._stale_after = stale_after
        self.get_property_calls = 0

    def get_property(self, _element: object, property_id: PropertyId) -> object:
        self.get_property_calls += 1
        if self._stale_after is not None and self.get_property_calls >= self._stale_after:
            raise ElementNotAvailableError("element went stale")
        assert property_id is PropertyId.RUNTIME_ID
        return [1, 2, 3]


def _runtime_element(uia: _RuntimeIdUia) -> Element:
    return Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double


def test_to_be_gone_succeeds_when_element_becomes_stale() -> None:
    uia = _RuntimeIdUia(stale_after=2)
    expect(_runtime_element(uia)).to_be_gone(wait=WaitConfig(2.0, 0.01))
    assert uia.get_property_calls == 2


def test_to_be_gone_fails_on_timeout_when_still_alive() -> None:
    uia = _RuntimeIdUia()
    with pytest.raises(ExpectationError) as exc_info:
        expect(_runtime_element(uia)).to_be_gone(wait=WaitConfig(0.0, 0.01))

    message = str(exc_info.value)
    assert "to be gone" in message
    assert "last gone=False" in message
    assert uia.get_property_calls == 1


def test_to_be_gone_propagates_unexpected_errors() -> None:
    class ExplodingUia:
        def get_property(self, _element: object, _property_id: PropertyId) -> object:
            raise RuntimeError("unexpected COM failure")

    element = Element._from_native(ExplodingUia(), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    with pytest.raises(RuntimeError, match="unexpected COM failure"):
        expect(element).to_be_gone(wait=WaitConfig(1.0, 0.01))


def test_to_be_gone_with_locator_resolves_once_then_waits_for_staleness() -> None:
    class GoneAfterLocatorUia(FakeUia):
        def __init__(self, results: list[dict[object, object]], *, stale_after: int) -> None:
            super().__init__(results=results)
            self._stale_after = stale_after
            self.gone_probe_calls = 0

        def get_property(
            self, element: dict[object, object], property_id: PropertyId | int
        ) -> object:
            self.gone_probe_calls += 1
            if self.gone_probe_calls >= self._stale_after:
                raise ElementNotAvailableError("element went stale")
            return super().get_property(element, property_id)

    uia = GoneAfterLocatorUia([{PropertyId.RUNTIME_ID: [1, 2, 3]}], stale_after=2)
    expect(_searching_locator(uia)).to_be_gone(wait=WaitConfig(2.0, 0.01))

    assert uia.find_all_calls == 1
    assert uia.gone_probe_calls == 2


def test_to_be_gone_with_locator_fails_if_already_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.waits, "find", WaitConfig(0.0, 0.1))
    uia = FakeUia(results=[])

    with pytest.raises(ElementNotFoundError):
        expect(_searching_locator(uia)).to_be_gone(wait=WaitConfig(0.0))


# -- to_satisfy ---------------------------------------------------------------


def test_to_satisfy_passes_and_polls_until_true() -> None:
    state: dict[object, object] = {PropertyId.NAME: "Loading"}
    uia = ChangingUia(
        state,
        after_calls=1,
        updates={PropertyId.NAME: "Done"},
    )
    element = Element._from_native(uia, {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double
    calls = 0

    def is_done(target: Element) -> bool:
        nonlocal calls
        calls += 1
        return target.name == "Done"

    expect(element).to_satisfy(is_done, wait=WaitConfig(1.0, 0.001))

    assert calls >= 2
    assert state[PropertyId.NAME] == "Done"


def test_to_satisfy_failure_without_description_has_default_wording() -> None:
    element = _element({PropertyId.IS_ENABLED: False})

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_satisfy(lambda _element: False, wait=WaitConfig(0.0))

    message = str(exc_info.value)
    assert "to satisfy predicate" in message
    assert "last result=False" in message


def test_to_satisfy_failure_with_description_uses_it() -> None:
    element = _element({PropertyId.IS_ENABLED: False})

    with pytest.raises(ExpectationError) as exc_info:
        expect(element).to_satisfy(
            lambda target: target.is_enabled,
            description="to be enabled and on screen",
            wait=WaitConfig(0.0),
        )

    message = str(exc_info.value)
    assert "to be enabled and on screen" in message
    assert "last result=False" in message


def test_to_satisfy_receives_resolved_element_from_locator() -> None:
    uia = FakeUia(results=[{PropertyId.NAME: "Ready"}])

    expect(_searching_locator(uia)).to_satisfy(
        lambda element: element.name == "Ready",
        wait=WaitConfig(0.0),
    )

    assert uia.find_all_calls == 1


def test_to_satisfy_propagates_predicate_exceptions() -> None:
    element = _element({PropertyId.IS_ENABLED: True})

    def explode(_element: Element) -> bool:
        raise RuntimeError("predicate failed")

    with pytest.raises(RuntimeError, match="predicate failed"):
        expect(element).to_satisfy(explode, wait=WaitConfig(1.0, 0.01))
