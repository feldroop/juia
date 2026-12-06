"""Unit tests for COM HRESULT translation and compact error messages."""

from typing import TYPE_CHECKING

import comtypes
import pytest

from juia._com.errors import com_call
from juia.exceptions import (
    ComCallError,
    ElementNotAvailableError,
    ElementNotEnabledError,
    NoClickablePointError,
    NotSupportedError,
    UiaTimeoutError,
)

if TYPE_CHECKING:
    from collections.abc import Callable


def _raise_com_error(hresult: int, text: str = "provider message") -> Callable[[], None]:
    def _call() -> None:
        raise comtypes.COMError(hresult, text, ("", "", "", 0, 0))

    return _call


@pytest.mark.parametrize(
    ("hresult", "expected_type"),
    [
        (0x80040200, ElementNotEnabledError),
        (0x80040201, ElementNotAvailableError),
        (0x80040202, NoClickablePointError),
        (0x80040203, ComCallError),
        (0x80040204, NotSupportedError),
        (0x80131505, UiaTimeoutError),
        (0x80131509, ComCallError),
        (0x80070057, ComCallError),
    ],
)
def test_known_hresults_are_translated(hresult: int, expected_type: type[Exception]) -> None:
    with pytest.raises(expected_type):
        com_call(_raise_com_error(hresult))


def test_message_is_compact_and_includes_hresult() -> None:
    with pytest.raises(ElementNotAvailableError) as info:
        com_call(_raise_com_error(0x80040201))

    message = str(info.value)
    assert "HRESULT 0x80040201" in message
    assert "no longer available" in message
    # The raw COMError tuple is not repeated in the message.
    assert "provider message" not in message


def test_context_is_prefixed_to_the_message() -> None:
    with pytest.raises(ElementNotEnabledError, match=r"^while invoking Button\(name='OK'\):"):
        com_call(_raise_com_error(0x80040200), context="while invoking Button(name='OK')")


def test_unknown_hresult_uses_the_provider_text() -> None:
    with pytest.raises(ComCallError, match="something odd"):
        com_call(_raise_com_error(0x80070005, "something odd"))


def test_null_pointer_value_error_becomes_element_not_available() -> None:
    def _null_pointer() -> None:
        raise ValueError("NULL COM pointer access")

    with pytest.raises(ElementNotAvailableError, match="null COM pointer"):
        com_call(_null_pointer)


def test_other_value_errors_are_not_swallowed() -> None:
    def _bug() -> None:
        raise ValueError("a real programming error")

    with pytest.raises(ValueError, match="real programming error"):
        com_call(_bug)


def test_successful_call_returns_the_result() -> None:
    assert com_call(lambda: 42) == 42
