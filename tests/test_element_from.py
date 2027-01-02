"""Unit tests for the Element-from-X classmethods.

`Element.from_point` / `from_handle` / `focused` resolve a live element
from an external source (screen point, HWND, current focus) and wrap it in the
appropriate typed control class. These tests use a fake `_Uia` (monkeypatched
in for the real one) so no COM is involved; they assert:

* the underlying `Uia` method is called with the right args;
* the returned `Element` wraps the native handle the fake returned;
* the typed control class is selected from the element's ControlType;
* `Locator.desktop()` is now the entry-point classmethod (no module function).
"""

import pytest

from juia import Button, ControlType, Element, Locator
from juia.enums import PropertyId
from juia.exceptions import ElementNotAvailableError, ElementNotFoundError
from tests._fakes import FakeUia


def test_construction_is_internal() -> None:
    with pytest.raises(TypeError):
        Element()
    with pytest.raises(TypeError):
        Locator()


def _patch_uia(monkeypatch: pytest.MonkeyPatch, uia: FakeUia) -> None:
    """Replace `juia._com.uia.get_uia` with a callable returning `uia`."""
    import juia._com.uia as uia_mod

    monkeypatch.setattr(uia_mod, "get_uia", lambda: uia)


# -- from_point --------------------------------------------------------------


def test_from_point_calls_uia_with_coords(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    element = Element.from_point(42, 99)

    assert uia.from_point_calls == [(42, 99)]
    assert isinstance(element, Element)
    # The native element is whatever the fake returned.
    assert element._native_element == {"from_point": (42, 99)}


def test_from_point_wraps_typed_control_class(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    monkeypatch.setattr(
        uia,
        "element_from_point",
        lambda _x, _y: {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)},
    )

    element = Element.from_point(0, 0)

    assert isinstance(element, Button)


# -- from_handle -------------------------------------------------------------


def test_from_handle_calls_uia_with_hwnd(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    element = Element.from_handle(12345)

    assert uia.from_handle_calls == [12345]
    assert element._native_element == {"from_handle": 12345}


def test_from_handle_wraps_typed_control_class(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    monkeypatch.setattr(
        uia,
        "element_from_handle",
        lambda _hwnd: {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)},
    )

    element = Element.from_handle(1)

    assert isinstance(element, Button)


# -- focused -----------------------------------------------------------------


def test_focused_calls_uia_get_focused(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    element = Element.focused()

    assert uia.focused_calls == 1
    assert element._native_element == {"focused": True}


def test_focused_wraps_typed_control_class(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    monkeypatch.setattr(
        uia,
        "focused_element",
        lambda: {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)},
    )

    element = Element.focused()

    assert isinstance(element, Button)


# -- unknown control type falls back to Element ------------------------------


def test_unknown_control_type_falls_back_to_generic_element(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    # An unmapped control type (Calendar has no typed wrapper).
    monkeypatch.setattr(
        uia,
        "focused_element",
        lambda: {PropertyId.CONTROL_TYPE: int(ControlType.CALENDAR)},
    )

    element = Element.focused()

    assert type(element) is Element


def test_no_control_type_falls_back_to_generic_element(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    # No CONTROL_TYPE in the dict -> control_type_of returns None.
    element = Element.focused()

    assert type(element) is Element


# -- null / unavailable sources ----------------------------------------------


def test_from_point_null_element_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    monkeypatch.setattr(uia, "element_from_point", lambda _x, _y: None)
    _patch_uia(monkeypatch, uia)

    with pytest.raises(ElementNotFoundError, match=r"screen point \(1, 2\)"):
        Element.from_point(1, 2)


def test_from_handle_null_element_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    monkeypatch.setattr(uia, "element_from_handle", lambda _hwnd: None)
    _patch_uia(monkeypatch, uia)

    with pytest.raises(ElementNotFoundError, match="HWND 0x123"):
        Element.from_handle(0x123)


def test_from_handle_unavailable_error_mentions_the_handle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uia = FakeUia()

    def _unavailable(_hwnd: int) -> object:
        raise ElementNotAvailableError("element is no longer available")

    monkeypatch.setattr(uia, "element_from_handle", _unavailable)
    _patch_uia(monkeypatch, uia)

    with pytest.raises(ElementNotAvailableError, match="HWND 0x123"):
        Element.from_handle(0x123)


def test_focused_null_element_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    monkeypatch.setattr(uia, "focused_element", lambda: None)
    _patch_uia(monkeypatch, uia)

    with pytest.raises(ElementNotFoundError, match="keyboard focus"):
        Element.focused()


# -- Locator.desktop() -------------------------------------------------------


def test_desktop_is_a_classmethod_returning_locator(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    _patch_uia(monkeypatch, uia)

    desktop = Locator.desktop()

    assert isinstance(desktop, Locator)
    # Building the spec performs no COM work: the desktop root is fetched lazily.
    assert uia.root_calls == 0
    # A bare desktop locator resolves to the desktop root element (identity, no search).
    desktop._resolve_one()
    assert uia.root_calls == 1
    assert uia.find_all_calls == 0


def test_desktop_has_no_module_function() -> None:
    """The old `juia.desktop` module-level function must be gone."""
    import juia

    assert not hasattr(juia, "desktop"), "juia.desktop should be removed; use Locator.desktop()"
