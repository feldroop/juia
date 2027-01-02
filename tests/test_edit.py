"""Unit tests for the Edit control and the Value pattern wiring."""

from juia.controls.edit import Edit
from juia.enums import PatternId


class FakeValueNative:
    """Duck-typed stand-in for `IUIAutomationValuePattern`."""

    CurrentValue = "initial"
    CurrentIsReadOnly = False

    def __init__(self) -> None:
        self.set_value_calls: list[str] = []

    def SetValue(self, value: str) -> None:  # noqa: N802 - mirrors the COM method name
        self.set_value_calls.append(value)
        self.CurrentValue = value


class FakeUia:
    """Minimal fake exposing what the pattern path needs."""

    def __init__(self, native_pattern: FakeValueNative) -> None:
        self._native_pattern = native_pattern

    def get_pattern(self, _element: object, pattern_id: PatternId) -> object:
        return self._native_pattern if pattern_id is PatternId.VALUE else None

    def query_pattern_interface(self, native_pattern: object, _interface_name: str) -> object:
        return native_pattern


def _edit(native_pattern: FakeValueNative) -> Edit:
    return Edit._from_native(FakeUia(native_pattern), {"fake": True})  # ty: ignore[invalid-argument-type] - partial Uia test double


def test_edit_value_reads_value_pattern() -> None:
    edit = _edit(FakeValueNative())

    assert edit.value == "initial"
    assert edit.is_read_only is False


def test_edit_set_value_writes_value_pattern() -> None:
    native_pattern = FakeValueNative()
    edit = _edit(native_pattern)

    edit.set_value("alice")

    assert native_pattern.set_value_calls == ["alice"]
    assert edit.value == "alice"


def test_edit_value_is_read_only() -> None:
    value_property = Edit.value
    assert isinstance(value_property, property)
    assert value_property.fset is None
