"""Unit tests for Element.parent().

Uses a fake Uia (so no real COM). Asserts the delegation to
`Uia.get_parent`, the raise-at-desktop-root contract, and that the returned
element is wrapped in its typed control class (dynamic) / generic `Element`
(unknown control type) via `Element._wrap`.
"""

import pytest

from juia.controls.button import Button
from juia.element import Element
from juia.enums import ControlType, PropertyId
from juia.exceptions import ElementNotAvailableError, ElementNotFoundError


class _ChainUia:
    """Fake Uia: parent links are given as (child, parent) pairs of native elements.

    Fake natives are plain dicts, which are unhashable — so links are matched
    by identity, not by a dict lookup.
    """

    def __init__(self, *links: tuple[object, object]) -> None:
        self._links = links
        self.parent_calls: list[object] = []

    def get_property(self, element: object, property_id: PropertyId) -> object:
        if isinstance(element, dict):
            return element.get(property_id)
        return None

    def get_property_or_none(self, element: object, property_id: PropertyId) -> object | None:
        return self.get_property(element, property_id)

    def get_parent(self, element: object) -> object | None:
        self.parent_calls.append(element)
        for child, parent in self._links:
            if child is element:
                return parent
        return None

    def elements_equal(self, left: object, right: object) -> bool:
        return left is right


# -- returns the wrapped parent ------------------------------------------------


def test_parent_delegates_to_uia_get_parent() -> None:
    parent = {"parent": True}
    child = {"child": True}
    uia = _ChainUia((child, parent))
    element = Element._from_native(uia, child)  # ty: ignore[invalid-argument-type] - fake native element

    result = element.parent()

    assert uia.parent_calls == [child]
    assert result._native_element == parent


def test_parent_chain_walks_up_two_levels() -> None:
    root = {"root": True}
    middle = {"middle": True}
    leaf = {"leaf": True}
    uia = _ChainUia((leaf, middle), (middle, root))
    element = Element._from_native(uia, leaf)  # ty: ignore[invalid-argument-type] - fake native element

    assert element.parent().parent()._native_element == root


def test_parent_wraps_typed_control_class() -> None:
    parent = {PropertyId.CONTROL_TYPE: int(ControlType.BUTTON)}
    child = {"child": True}
    uia = _ChainUia((child, parent))
    element = Element._from_native(uia, child)  # ty: ignore[invalid-argument-type] - fake native element

    assert isinstance(element.parent(), Button)


def test_parent_with_unmapped_control_type_falls_back_to_generic() -> None:
    parent = {PropertyId.CONTROL_TYPE: int(ControlType.CALENDAR)}
    child = {"child": True}
    uia = _ChainUia((child, parent))
    element = Element._from_native(uia, child)  # ty: ignore[invalid-argument-type] - fake native element

    assert type(element.parent()) is Element


# -- edge behaviour --------------------------------------------------------------


def test_parent_at_desktop_root_raises() -> None:
    root = {"root": True}
    uia = _ChainUia()  # no parent links anywhere
    element = Element._from_native(uia, root)  # ty: ignore[invalid-argument-type] - fake native element

    with pytest.raises(ElementNotFoundError, match="desktop root"):
        element.parent()


def test_stale_element_propagates_element_not_available() -> None:
    class _StaleUia(_ChainUia):
        def get_parent(self, element: object) -> object | None:  # noqa: ARG002 - required by Uia Protocol
            raise ElementNotAvailableError("stale")

    uia = _StaleUia()
    element = Element._from_native(uia, {"child": True})  # ty: ignore[invalid-argument-type] - fake native element

    with pytest.raises(ElementNotAvailableError):
        element.parent()
