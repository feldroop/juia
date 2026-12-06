"""Unit tests for enums and value types (no COM required)."""

from __future__ import annotations

from simple_uia.enums import ControlType, PropertyId, ToggleState, TreeScope
from simple_uia.geometry import Rectangle


def test_control_type_values_match_uia() -> None:
    assert ControlType.BUTTON == 50000
    assert ControlType.EDIT == 50004
    assert ControlType.CHECK_BOX == 50002
    assert ControlType.WINDOW == 50032


def test_tree_scope_aliases() -> None:
    assert TreeScope.DIRECT is TreeScope.CHILDREN
    assert TreeScope.RECURSIVE is TreeScope.DESCENDANTS


def test_property_ids() -> None:
    assert PropertyId.NAME == 30005
    assert PropertyId.CONTROL_TYPE == 30003


def test_toggle_state_roundtrip() -> None:
    assert ToggleState(1) is ToggleState.ON
    assert ToggleState(0) is ToggleState.OFF


def test_rectangle_geometry() -> None:
    rect = Rectangle(10.0, 20.0, 110.0, 220.0)
    assert rect.width == 100.0
    assert rect.height == 200.0
    assert rect.center == (60.0, 120.0)
