"""Unit tests for Element.wait_until_responsive.

Uses a fake Uia (so no real COM) and monkeypatches `send_message_timeout` (so
no real Win32 call). Asserts the HWND-walk logic, the SendMessageTimeout
argument forwarding, and the raise/return contract.
"""

import pytest

from juia.element import Element
from juia.enums import PropertyId
from juia.exceptions import WaitTimeoutError


class _NativeElement:
    """A fake native element with an HWND and an optional parent."""

    def __init__(self, hwnd: int = 0, parent: _NativeElement | None = None) -> None:
        self.hwnd = hwnd
        self.parent = parent


class FakeUia:
    """Fake Uia: reads HWND via get_property, walks parents via get_parent.

    Records each `send_message_timeout` call (patched in via `_patch_smt`)
    on `smt_calls` so tests can assert on the forwarded arguments.
    """

    def __init__(self) -> None:
        self.smt_calls: list[tuple[int, int, int, int, int, int]] = []

    def get_property(self, element: _NativeElement, property_id: PropertyId) -> object:
        if property_id == PropertyId.NATIVE_WINDOW_HANDLE:
            return element.hwnd
        return None

    def get_property_or_none(self, element: _NativeElement, property_id: PropertyId) -> object:
        return self.get_property(element, property_id)

    def get_parent(self, element: _NativeElement) -> _NativeElement | None:
        return element.parent


def _patch_smt(
    monkeypatch: pytest.MonkeyPatch,
    uia: FakeUia,
    return_value: int,
) -> None:
    """Replace juia.element.send_message_timeout with a recording stub."""

    def fake_smt(
        hwnd: int,
        msg: int,
        wparam: int,
        lparam: int,
        flags: int,
        timeout_ms: int,
    ) -> int:
        uia.smt_calls.append((hwnd, msg, wparam, lparam, flags, timeout_ms))
        return return_value

    import juia.element as element_mod

    monkeypatch.setattr(element_mod, "send_message_timeout", fake_smt)


# -- element has its own HWND -------------------------------------------------


def test_uses_own_hwnd_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    element = Element._from_native(uia, _NativeElement(hwnd=12345))  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=1)

    element.wait_until_responsive(timeout=2.0)

    assert len(uia.smt_calls) == 1
    hwnd, msg, wparam, lparam, flags, timeout_ms = uia.smt_calls[0]
    assert hwnd == 12345
    assert msg == 0x0000  # WM_NULL
    assert wparam == 0
    assert lparam == 0
    assert flags == 0x0000  # SMTO_NORMAL
    assert timeout_ms == 2000


def test_default_timeout_is_one_second(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    element = Element._from_native(uia, _NativeElement(hwnd=1))  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=1)

    element.wait_until_responsive()

    _, _, _, _, _, timeout_ms = uia.smt_calls[0]
    assert timeout_ms == 1000


# -- element has no HWND; walks up to an ancestor ----------------------------


def test_walks_up_to_ancestor_with_hwnd(monkeypatch: pytest.MonkeyPatch) -> None:
    # button (no hwnd) -> pane (no hwnd) -> window (hwnd=999)
    window = _NativeElement(hwnd=999)
    pane = _NativeElement(parent=window)
    button = _NativeElement(parent=pane)
    uia = FakeUia()
    element = Element._from_native(uia, button)  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=1)

    element.wait_until_responsive()

    assert uia.smt_calls[0][0] == 999


# -- no HWND anywhere --------------------------------------------------------


def test_raises_value_error_when_no_ancestor_has_hwnd(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A chain with no HWNDs: desktop-like root whose parent is None.
    root = _NativeElement()
    child = _NativeElement(parent=root)
    uia = FakeUia()
    element = Element._from_native(uia, child)  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=1)

    with pytest.raises(ValueError, match="no native window handle"):
        element.wait_until_responsive()

    assert uia.smt_calls == []


# -- timeout / hung ----------------------------------------------------------


def test_raises_wait_timeout_error_on_zero_return(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uia = FakeUia()
    element = Element._from_native(uia, _NativeElement(hwnd=42))  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=0)

    with pytest.raises(WaitTimeoutError, match="not responsive"):
        element.wait_until_responsive(timeout=0.5)

    assert uia.smt_calls[0][5] == 500


def test_returns_normally_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    uia = FakeUia()
    element = Element._from_native(uia, _NativeElement(hwnd=7))  # ty: ignore[invalid-argument-type] - fake native element
    _patch_smt(monkeypatch, uia, return_value=1)

    result = element.wait_until_responsive()
    assert result is None
